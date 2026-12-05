"""Classe Journal : point d'entrée principal de la bibliothèque.

Le Journal est une *façade* : l'utilisateur de la bibliothèque passe par
lui pour tout (ajouter, terminer, migrer, chercher, sauvegarder), et il
s'occupe de ranger les entrées dans les bonnes pages et de tenir l'index
à jour.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping
from datetime import date, time
from os import PathLike
from types import MappingProxyType
from typing import Any, NamedTuple, Optional, Union

from bujo.entries import Entry, Event, Note, Signifier, Task, TaskState
from bujo.exceptions import (AmbiguousIdError, CollectionError,
                             EntryNotFoundError, FutureLogFullError,
                             InvalidDateError, InvalidTransitionError,
                             StorageError)
from bujo.logs import (BaseLog, Collection, DailyLog, FutureLog, MonthlyLog,
                       check_month, month_label, next_month)
from bujo.parser import parse_line

logger = logging.getLogger(__name__)

#: Identifiant et version du format de sauvegarde JSON. La version permet
#: de faire évoluer le format plus tard sans casser les anciens fichiers.
FORMAT_NAME = "bujo-journal"
FORMAT_VERSION = 1


class IndexEntry(NamedTuple):
    """Ligne de l'index : où trouver une page et combien elle contient."""

    kind: str
    title: str
    count: int


class Journal:
    """Bullet Journal complet.

    Exemple ::

        journal = Journal()
        t = journal.add_task("Réviser pytest", "chapitre fixtures")
        journal.complete_task(t.id)
        print(journal.daily_log().render())

    :param future_capacity: nombre maximum d'entrées par mois dans le
        Future Log (None = pas de limite)
    """

    def __init__(self, future_capacity: Optional[int] = None) -> None:
        """Crée un journal vide."""
        self._daily_logs: dict[date, DailyLog] = {}
        self._monthly_logs: dict[tuple[int, int], MonthlyLog] = {}
        self._future_log: FutureLog = FutureLog(future_capacity)
        self._collections: dict[str, Collection] = {}
        # Index id -> page contenant l'entrée : retrouver une entrée par son
        # id sans parcourir toutes les pages.
        self._index: dict[str, BaseLog] = {}

    # --- Accès aux pages (lecture seule) ------------------------------------
    @property
    def daily_logs(self) -> Mapping[date, DailyLog]:
        """Daily Logs existants, par date (vue en lecture seule)."""
        return MappingProxyType(self._daily_logs)

    @property
    def monthly_logs(self) -> Mapping[tuple[int, int], MonthlyLog]:
        """Monthly Logs existants, par (année, mois) (lecture seule)."""
        return MappingProxyType(self._monthly_logs)

    @property
    def future_log(self) -> FutureLog:
        """Le Future Log du journal."""
        return self._future_log

    @property
    def collections(self) -> Mapping[str, Collection]:
        """Collections, par nom (vue en lecture seule)."""
        return MappingProxyType(self._collections)

    def daily_log(self, day: Optional[date] = None) -> DailyLog:
        """Retourne le Daily Log du jour (le crée s'il n'existe pas)."""
        day = day or date.today()
        if day not in self._daily_logs:
            self._daily_logs[day] = DailyLog(day)
            logger.debug("Création du Daily Log %s", day)
        return self._daily_logs[day]

    def monthly_log(self, year: int, month: int) -> MonthlyLog:
        """Retourne le Monthly Log du mois (le crée s'il n'existe pas)."""
        key = (year, month)
        if key not in self._monthly_logs:
            self._monthly_logs[key] = MonthlyLog(year, month)
        return self._monthly_logs[key]

    def pages(self) -> Iterator[BaseLog]:
        """Parcourt toutes les pages : futur, mois, jours, collections."""
        yield self._future_log
        yield from (self._monthly_logs[k] for k in sorted(self._monthly_logs))
        yield from (self._daily_logs[k] for k in sorted(self._daily_logs))
        yield from (self._collections[k] for k in sorted(self._collections))

    def entries(self) -> Iterator[Entry]:
        """Parcourt toutes les entrées du journal."""
        for page in self.pages():
            yield from page

    def __len__(self) -> int:
        """Nombre total d'entrées du journal."""
        return len(self._index)

    # --- Ajout d'entrées --------------------------------------------------
    def _attach(self, entry: Entry, log: BaseLog) -> None:
        """Range l'entrée dans la page et met à jour l'index (sans log)."""
        log.add(entry)
        self._index[entry.id] = log

    def _register(self, entry: Entry, log: BaseLog) -> None:
        """Ajoute l'entrée à la page, met à jour l'index et journalise."""
        self._attach(entry, log)
        logger.info("Ajout %r dans %s", entry, log.title)

    def _target(self, day: Optional[date],
                collection: Optional[str]) -> BaseLog:
        """Choisit la page cible : une collection ou le Daily Log du jour."""
        if collection is not None:
            return self.collection(collection)
        return self.daily_log(day)

    def add_task(
        self,
        name: str,
        description: str = "",
        day: Optional[date] = None,
        signifier: Optional[Signifier] = None,
        deadline: Optional[date] = None,
        collection: Optional[str] = None,
    ) -> Task:
        """Ajoute une tâche au Daily Log de ``day`` (défaut : aujourd'hui).

        :param deadline: date limite facultative
        :param collection: nom d'une collection où ranger la tâche à la
            place du Daily Log
        :raises CollectionError: si la collection n'existe pas
        """
        task = Task(name, description, day, signifier, deadline=deadline)
        self._register(task, self._target(task.log_date, collection))
        return task

    def add_event(
        self,
        name: str,
        event_date: date,
        event_time: Optional[time] = None,
        description: str = "",
        signifier: Optional[Signifier] = None,
        end_time: Optional[time] = None,
    ) -> Event:
        """Ajoute un événement au Daily Log de sa date.

        :raises InvalidDateError: si les heures sont incohérentes
        """
        event = Event(name, event_date, event_time, description, signifier,
                      end_time=end_time)
        self._register(event, self.daily_log(event_date))
        return event

    def add_note(
        self,
        name: str,
        description: str = "",
        day: Optional[date] = None,
        signifier: Optional[Signifier] = None,
        collection: Optional[str] = None,
    ) -> Note:
        """Ajoute une note au Daily Log de ``day`` (ou à une collection)."""
        note = Note(name, description, day, signifier)
        self._register(note, self._target(note.log_date, collection))
        return note

    def quick_add(
        self,
        line: str,
        day: Optional[date] = None,
        description: str = "",
        collection: Optional[str] = None,
    ) -> Entry:
        """Ajoute une entrée écrite en rapid logging.

        Exemple : ``journal.quick_add("* • Rendre le projet")`` crée une
        tâche prioritaire. Voir :mod:`bujo.parser` pour la syntaxe.

        :raises ParseError: si la ligne ne peut pas être analysée
        :raises CollectionError: si on range un événement dans une
            collection (un événement appartient toujours à un jour)
        """
        parsed = parse_line(line)
        if parsed.kind == "event":
            if collection is not None:
                raise CollectionError(
                    "Un événement se range dans un Daily Log, "
                    "pas dans une collection.")
            return self.add_event(parsed.name, day or date.today(),
                                  parsed.start, description,
                                  parsed.signifier, parsed.end)
        if parsed.kind == "note":
            return self.add_note(parsed.name, description, day,
                                 parsed.signifier, collection)
        return self.add_task(parsed.name, description, day,
                             parsed.signifier, collection=collection)

    # --- Recherche d'entrées ----------------------------------------------
    def get_entry(self, entry_id: str) -> Entry:
        """Retourne l'entrée d'identifiant ``entry_id``."""
        try:
            return self._index[entry_id].get(entry_id)
        except KeyError:
            logger.error("Entrée introuvable : %s", entry_id)
            raise EntryNotFoundError(entry_id) from None

    def get_task(self, entry_id: str) -> Task:
        """Comme get_entry, mais vérifie qu'il s'agit d'une tâche."""
        entry = self.get_entry(entry_id)
        if not isinstance(entry, Task):
            raise InvalidTransitionError(
                f"{entry!r} n'est pas une tâche."
            )
        return entry

    def find(self, id_prefix: str) -> Entry:
        """Retrouve une entrée à partir du début de son identifiant.

        Pratique en ligne de commande, où l'on n'affiche que 8 caractères.

        :raises EntryNotFoundError: si aucun identifiant ne correspond
        :raises AmbiguousIdError: si plusieurs identifiants correspondent
        """
        prefix = id_prefix.strip().lower()
        matches = [i for i in self._index if prefix and i.startswith(prefix)]
        if not matches:
            logger.error("Aucune entrée pour le préfixe %r", id_prefix)
            raise EntryNotFoundError(
                f"Aucune entrée ne correspond à {id_prefix!r}.")
        if len(matches) > 1:
            raise AmbiguousIdError(
                f"{len(matches)} entrées commencent par {id_prefix!r}.")
        return self.get_entry(matches[0])

    def find_by_name(self, name: str) -> list[Entry]:
        """Retourne les entrées portant ce nom (sans tenir compte de la casse).

        Facilité secondaire : plusieurs entrées peuvent avoir le même nom,
        seul l'identifiant est unique.
        """
        wanted = name.strip().casefold()
        return [e for e in self.entries() if e.name.casefold() == wanted]

    def page_of(self, entry_id: str) -> BaseLog:
        """Retourne la page qui contient l'entrée ``entry_id``."""
        self.get_entry(entry_id)  # lève EntryNotFoundError si inconnue
        return self._index[entry_id]

    # --- Actions sur les tâches -------------------------------------------
    def complete_task(self, entry_id: str) -> None:
        """Marque la tâche ``entry_id`` comme terminée."""
        self.get_task(entry_id).complete()
        logger.info("Tâche terminée : %s", entry_id)

    def cancel_task(self, entry_id: str) -> None:
        """Abandonne la tâche ``entry_id`` (elle devient sans objet)."""
        self.get_task(entry_id).cancel()
        logger.info("Tâche abandonnée : %s", entry_id)

    def delete_entry(self, entry_id: str) -> Entry:
        """Supprime définitivement une entrée et la retourne."""
        if entry_id not in self._index:
            logger.error("Suppression impossible, introuvable : %s", entry_id)
            raise EntryNotFoundError(entry_id)
        entry = self._index.pop(entry_id).remove(entry_id)
        logger.info("Suppression %r", entry)
        return entry

    def pending_tasks(self, include_collections: bool = False) -> list[Task]:
        """Retourne toutes les tâches à faire, tous logs confondus.

        Les Daily Logs et les Monthly Logs (qui reçoivent les tâches
        migrées en fin de mois) sont parcourus. Les tâches du Future Log
        ne sont pas encore « en cours ».

        :param include_collections: inclure aussi les tâches des
            collections
        """
        logs: list[BaseLog] = [*self._daily_logs.values(),
                               *self._monthly_logs.values()]
        if include_collections:
            logs += self._collections.values()
        return [t for log in logs for t in log.pending_tasks()]

    # --- Niveau 2 : migration ---------------------------------------------
    def _migrate(self, task: Task, target_log: BaseLog,
                 target_date: date) -> Task:
        """Migre ``task`` vers ``target_log`` et retourne la nouvelle tâche.

        Décision de conception (cf. CONCEPT.md) : comme dans un vrai BuJo,
        l'ancienne ligne est conservée et marquée ``>`` (MIGRATED) ; une
        nouvelle tâche TODO, avec un nouvel id, est réécrite dans le log
        cible. Nom, description, signifiant et date limite sont recopiés, et
        ``origin_id`` garde le lien vers l'ancienne tâche.
        """
        # Changer d'état en premier : si la tâche n'est pas TODO,
        # InvalidTransitionError est levée avant toute création.
        task.mark_migrated()
        new_task = Task(task.name, task.description, target_date,
                        task.signifier, origin_id=task.id,
                        deadline=task.deadline)
        self._register(new_task, target_log)
        logger.info("Migration %r -> %s", task, target_log.title)
        return new_task

    def migrate_task(self, entry_id: str, target_day: date) -> Task:
        """Migre une tâche vers le Daily Log de ``target_day``.

        :param entry_id: identifiant de la tâche à migrer
        :param target_day: jour cible, strictement après le jour de la tâche
        :return: la nouvelle tâche créée dans le log cible
        :raises EntryNotFoundError: si l'id est inconnu
        :raises InvalidTransitionError: si l'entrée n'est pas une tâche
            ou n'est pas à l'état TODO
        :raises InvalidDateError: si ``target_day`` n'est pas dans le futur
            par rapport au log de la tâche
        """
        task = self.get_task(entry_id)
        # Migrer, c'est reporter : vers le passé ou le même jour, cela
        # n'a pas de sens dans la méthode BuJo.
        if target_day <= task.log_date:
            logger.error("Migration de %r vers %s refusée (date non future)",
                         task, target_day)
            raise InvalidDateError(
                f"La date cible {target_day} doit être postérieure "
                f"au {task.log_date}."
            )
        return self._migrate(task, self.daily_log(target_day), target_day)

    def migrate_day(self, source: date, target: date) -> list[Task]:
        """Migre toutes les tâches TODO du jour ``source`` vers ``target``.

        :return: la liste des nouvelles tâches (vide s'il n'y a rien à
            migrer)
        :raises InvalidDateError: si ``target`` n'est pas après ``source``
        """
        if target <= source:
            raise InvalidDateError(
                f"La date cible {target} doit être postérieure à {source}."
            )
        # On copie la liste car migrer ajoute des entrées dans les logs.
        pending = list(self.daily_log(source).pending_tasks())
        return [self.migrate_task(t.id, target) for t in pending]

    def migrate_month(self, year: int, month: int) -> list[Task]:
        """Migre les tâches TODO du mois vers le Monthly Log suivant.

        Toutes les tâches à faire des Daily Logs du mois, ainsi que celles
        du Monthly Log du mois, sont réécrites dans le Monthly Log du mois
        suivant (décembre -> janvier de l'année suivante).

        :return: la liste des nouvelles tâches
        :raises InvalidDateError: si le mois est invalide
        """
        source_month = self.monthly_log(year, month)  # valide le mois
        next_year, next_month_ = next_month(year, month)
        target_log = self.monthly_log(next_year, next_month_)
        target_date = date(next_year, next_month_, 1)

        pending: list[Task] = []
        for day, log in sorted(self._daily_logs.items()):
            if (day.year, day.month) == (year, month):
                pending.extend(log.pending_tasks())
        pending.extend(source_month.pending_tasks())

        logger.info("Migration du mois %02d/%d : %d tâche(s)",
                    month, year, len(pending))
        return [self._migrate(t, target_log, target_date) for t in pending]

    # --- Niveau 3 : Future Log --------------------------------------------
    def schedule_task(self, entry_id: str, year: int, month: int) -> Task:
        """Planifie une tâche dans le Future Log, pour un mois à venir.

        L'ancienne tâche passe à l'état SCHEDULED (symbole ``<``) et une
        copie TODO est écrite dans le Future Log, au premier jour du mois
        visé, avec ``origin_id`` vers l'ancienne.

        :raises InvalidDateError: si le mois est invalide ou n'est pas
            après le mois de la tâche
        :raises FutureLogFullError: si le mois visé est plein
        :raises InvalidTransitionError: si la tâche n'est pas TODO
        """
        task = self.get_task(entry_id)
        check_month(year, month)
        if (year, month) <= (task.log_date.year, task.log_date.month):
            raise InvalidDateError(
                f"{month_label(year, month)} n'est pas après le mois "
                f"de la tâche ({task.log_date:%m/%Y}).")
        # Vérifier la place AVANT de changer l'état : si le mois est plein,
        # la tâche d'origine doit rester intacte.
        self._future_log.check_capacity(year, month)
        task.schedule()
        new_task = Task(task.name, task.description, date(year, month, 1),
                        task.signifier, origin_id=task.id,
                        deadline=task.deadline)
        self._register(new_task, self._future_log)
        logger.info("Planification %r -> %s", task, month_label(year, month))
        return new_task

    def add_future_task(
        self,
        name: str,
        year: int,
        month: int,
        description: str = "",
        signifier: Optional[Signifier] = None,
        today: Optional[date] = None,
    ) -> Task:
        """Écrit directement une tâche dans le Future Log.

        :param today: date du jour (paramètre utile pour les tests)
        :raises InvalidDateError: si le mois n'est pas dans le futur
        :raises FutureLogFullError: si le mois visé est plein
        """
        check_month(year, month)
        today = today or date.today()
        if (year, month) <= (today.year, today.month):
            raise InvalidDateError(
                f"{month_label(year, month)} n'est pas un mois à venir.")
        task = Task(name, description, date(year, month, 1), signifier)
        self._register(task, self._future_log)
        return task

    def open_month(self, year: int, month: int) -> list[Task]:
        """Prépare un nouveau mois à partir du Future Log.

        En début de mois, on recopie dans le Monthly Log les tâches prévues
        pour ce mois dans le Future Log (elles y sont marquées migrées).

        :return: les nouvelles tâches du Monthly Log
        """
        monthly = self.monthly_log(year, month)
        planned = [e for e in self._future_log.entries_for(year, month)
                   if isinstance(e, Task) and e.state is TaskState.TODO]
        return [self._migrate(t, monthly, date(year, month, 1))
                for t in planned]

    # --- Niveau 3 : collections et index ----------------------------------
    def create_collection(self, name: str,
                          description: str = "") -> Collection:
        """Crée une collection.

        :raises CollectionError: si une collection porte déjà ce nom
        :raises EmptyNameError: si le nom est vide
        """
        new = Collection(name, description)
        if new.name in self._collections:
            raise CollectionError(f"La collection {new.name!r} existe déjà.")
        self._collections[new.name] = new
        logger.info("Création de la collection %r", new.name)
        return new

    def collection(self, name: str) -> Collection:
        """Retourne la collection ``name``.

        :raises CollectionError: si elle n'existe pas
        """
        try:
            return self._collections[name.strip()]
        except KeyError:
            logger.error("Collection inconnue : %r", name)
            raise CollectionError(
                f"La collection {name!r} n'existe pas.") from None

    def delete_collection(self, name: str) -> Collection:
        """Supprime une collection et toutes ses entrées."""
        removed = self.collection(name)
        del self._collections[removed.name]
        for entry in removed:
            del self._index[entry.id]
        logger.info("Suppression de la collection %r", removed.name)
        return removed

    def index(self) -> list[IndexEntry]:
        """Table des matières : où trouver chaque log et chaque collection.

        Les pages vides (jours consultés sans rien écrire) sont ignorées,
        sauf les collections, qui existent même vides.
        """
        return [IndexEntry(page.kind, page.title, len(page))
                for page in self.pages()
                if len(page) or isinstance(page, Collection)]

    def render_index(self) -> str:
        """Affiche l'index sous forme de texte."""
        labels = {"future": "Futur", "monthly": "Mois", "daily": "Jour",
                  "collection": "Collection"}
        lines = ["# Index"]
        for item in self.index():
            left = f"{labels[item.kind]:<11}{item.title} "
            lines.append(f"{left:.<40} {item.count}")
        return "\n".join(lines)

    # --- Affichage d'un mois ----------------------------------------------
    def month_view(self, year: int, month: int,
                   show_ids: bool = False) -> str:
        """Affiche un mois : page calendrier puis page des tâches.

        Le calendrier liste, jour par jour, les événements des Daily Logs.
        La page des tâches contient le Monthly Log et les tâches à faire
        des Daily Logs du mois. Consulter un mois ne crée aucune page.
        """
        monthly = self._monthly_logs.get((year, month)) \
            or MonthlyLog(year, month)
        by_day: dict[int, list[Entry]] = {}
        tasks: list[Entry] = list(monthly)
        for day, log in sorted(self._daily_logs.items()):
            if (day.year, day.month) == (year, month):
                by_day[day.day] = list(log)
                tasks += log.pending_tasks()
        lines = [monthly.calendar_page(by_day), "",
                 f"# Tâches — {month_label(year, month)}"]
        lines += BaseLog.render_lines(tasks, show_ids=show_ids)
        return "\n".join(lines)

    # --- Niveau 3 : sauvegarde --------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Convertit tout le journal en structure JSON (sans pickle).

        Les pages vides ne sont pas sauvegardées.
        """
        def dump(page: BaseLog) -> list[dict[str, Any]]:
            return [e.to_dict() for e in page]

        return {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "future_capacity": self._future_log.max_per_month,
            "daily_logs": {d.isoformat(): dump(log)
                           for d, log in sorted(self._daily_logs.items())
                           if len(log)},
            "monthly_logs": {f"{y:04d}-{m:02d}": dump(log)
                             for (y, m), log
                             in sorted(self._monthly_logs.items())
                             if len(log)},
            "future_log": dump(self._future_log),
            "collections": [
                {"name": c.name, "description": c.description,
                 "entries": dump(c)}
                for c in self._collections.values()
            ],
        }

    @classmethod
    def from_dict(cls, data: Any) -> Journal:
        """Reconstruit un journal à partir de :meth:`to_dict`.

        Toutes les données sont validées : un fichier modifié à la main ou
        corrompu lève une erreur claire au lieu de produire un journal
        incohérent.

        :raises StorageError: si les données sont invalides
        """
        if not isinstance(data, dict) or data.get("format") != FORMAT_NAME:
            raise StorageError("Ce fichier n'est pas un journal bujo.")
        if data.get("version") != FORMAT_VERSION:
            raise StorageError(
                f"Version de format non gérée : {data.get('version')!r}")
        try:
            journal = cls(data.get("future_capacity"))
            for key, items in data.get("daily_logs", {}).items():
                day = date.fromisoformat(key)
                journal._load(items, journal.daily_log(day))
            for key, items in data.get("monthly_logs", {}).items():
                year, month = (int(part) for part in key.split("-"))
                journal._load(items, journal.monthly_log(year, month))
            journal._load(data.get("future_log", []), journal._future_log)
            for coll in data.get("collections", []):
                page = journal.create_collection(coll["name"],
                                                 coll.get("description", ""))
                journal._load(coll.get("entries", []), page)
        except StorageError:
            raise
        except (AttributeError, KeyError, TypeError, ValueError,
                CollectionError, FutureLogFullError) as exc:
            raise StorageError(f"Journal invalide : {exc}") from exc
        return journal

    def _load(self, items: Any, page: BaseLog) -> None:
        """Recharge une liste d'entrées dans une page."""
        if not isinstance(items, list):
            raise StorageError(f"La page {page.title} doit être une liste.")
        for item in items:
            entry = Entry.from_dict(item)
            if entry.id in self._index:
                raise StorageError(f"Identifiant en double : {entry.id}")
            self._attach(entry, page)

    def save(self, path: Union[str, PathLike[str]]) -> None:
        """Sauvegarde le journal en JSON (voir :mod:`bujo.storage`)."""
        from bujo.storage import save_journal  # import local : pas de cycle
        save_journal(self, path)

    @classmethod
    def load(cls, path: Union[str, PathLike[str]]) -> Journal:
        """Recharge un journal sauvegardé (voir :mod:`bujo.storage`)."""
        from bujo.storage import load_journal
        return load_journal(path)
