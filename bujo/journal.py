"""Classe Journal : point d'entrée principal de la bibliothèque."""

from __future__ import annotations

import logging
from datetime import date, time
from typing import Optional

from bujo.entries import Entry, Event, Note, Signifier, Task
from bujo.exceptions import (EntryNotFoundError, InvalidDateError,
                             InvalidTransitionError)
from bujo.logs import BaseLog, DailyLog, MonthlyLog

logger = logging.getLogger(__name__)


class Journal:
    """Bullet Journal complet.

    Exemple ::

        journal = Journal()
        t = journal.add_task("Réviser pytest", "chapitre fixtures")
        journal.complete_task(t.id)
        print(journal.daily_log().render())
    """

    def __init__(self) -> None:
        """Crée un journal vide."""
        self._daily_logs: dict[date, DailyLog] = {}
        self._monthly_logs: dict[tuple[int, int], MonthlyLog] = {}
        # Index id -> log contenant l'entrée : retrouver une entrée par son
        # id sans parcourir tous les logs.
        self._index: dict[str, BaseLog] = {}

    # --- Accès aux logs ---------------------------------------------------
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

    # --- Ajout d'entrées --------------------------------------------------
    def _register(self, entry: Entry, log: BaseLog) -> None:
        """Ajoute l'entrée au log et met à jour l'index."""
        log.add(entry)
        self._index[entry.id] = log
        logger.info("Ajout %r dans %s", entry, log.title)

    def add_task(
        self,
        name: str,
        description: str = "",
        day: Optional[date] = None,
        signifier: Optional[Signifier] = None,
    ) -> Task:
        """Ajoute une tâche au Daily Log de ``day`` (défaut : aujourd'hui)."""
        task = Task(name, description, day, signifier)
        self._register(task, self.daily_log(task.log_date))
        return task

    def add_event(
        self,
        name: str,
        event_date: date,
        event_time: Optional[time] = None,
        description: str = "",
        signifier: Optional[Signifier] = None,
    ) -> Event:
        """Ajoute un événement au Daily Log de sa date."""
        event = Event(name, event_date, event_time, description, signifier)
        self._register(event, self.daily_log(event_date))
        return event

    def add_note(
        self, name: str, description: str = "", day: Optional[date] = None
    ) -> Note:
        """Ajoute une note au Daily Log de ``day``."""
        note = Note(name, description, day)
        self._register(note, self.daily_log(note.log_date))
        return note

    # --- Recherche et actions ---------------------------------------------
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

    def complete_task(self, entry_id: str) -> None:
        """Marque la tâche ``entry_id`` comme terminée."""
        self.get_task(entry_id).complete()
        logger.info("Tâche terminée : %s", entry_id)

    def delete_entry(self, entry_id: str) -> Entry:
        """Supprime définitivement une entrée et la retourne."""
        if entry_id not in self._index:
            logger.error("Suppression impossible, introuvable : %s", entry_id)
            raise EntryNotFoundError(entry_id)
        entry = self._index.pop(entry_id).remove(entry_id)
        logger.info("Suppression %r", entry)
        return entry

    def pending_tasks(self) -> list[Task]:
        """Retourne toutes les tâches à faire, tous logs confondus.

        Les Daily Logs et les Monthly Logs (qui reçoivent les tâches
        migrées en fin de mois) sont parcourus.
        """
        logs: list[BaseLog] = [*self._daily_logs.values(),
                               *self._monthly_logs.values()]
        return [t for log in logs for t in log.pending_tasks()]

    # --- Niveau 2 : migration ---------------------------------------------
    def _migrate(self, task: Task, target_log: BaseLog,
                 target_date: date) -> Task:
        """Migre ``task`` vers ``target_log`` et retourne la nouvelle tâche.

        Décision de conception (cf. CONCEPT.md) : comme dans un vrai BuJo,
        l'ancienne ligne est conservée et marquée ``>`` (MIGRATED) ; une
        nouvelle tâche TODO, avec un nouvel id, est réécrite dans le log
        cible. Nom, description et signifiant sont recopiés, et
        ``origin_id`` garde le lien vers l'ancienne tâche.
        """
        # Changer d'état en premier : si la tâche n'est pas TODO,
        # InvalidTransitionError est levée avant toute création.
        task.mark_migrated()
        new_task = Task(task.name, task.description, target_date,
                        task.signifier, origin_id=task.id)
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
        next_year, next_month = (year + 1, 1) if month == 12 \
            else (year, month + 1)
        target_log = self.monthly_log(next_year, next_month)
        target_date = date(next_year, next_month, 1)

        pending: list[Task] = []
        for day, log in sorted(self._daily_logs.items()):
            if (day.year, day.month) == (year, month):
                pending.extend(log.pending_tasks())
        pending.extend(source_month.pending_tasks())

        logger.info("Migration du mois %02d/%d : %d tâche(s)",
                    month, year, len(pending))
        return [self._migrate(t, target_log, target_date) for t in pending]

    # TODO (niveau 3) : schedule_task, collections, save/load (storage.py)
