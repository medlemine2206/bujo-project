"""Modèle des entrées du journal : tâches, événements et notes.

La classe abstraite :class:`Entry` regroupe ce qui est commun à toutes les
entrées. Chaque sous-classe définit son propre symbole de rapid logging
(polymorphisme) et ses propres règles.

Les entrées savent se convertir en dictionnaire (:meth:`Entry.to_dict`) et
se reconstruire depuis un dictionnaire (:meth:`Entry.from_dict`), ce qui
sert à la sauvegarde JSON.
"""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime, time
from enum import Enum
from typing import Any, ClassVar, Optional

from bujo.exceptions import (EmptyNameError, InvalidDateError,
                             InvalidTransitionError, StorageError)

logger = logging.getLogger(__name__)


class TaskState(Enum):
    """États possibles d'une tâche."""

    TODO = "todo"
    DONE = "done"
    MIGRATED = "migrated"
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"

    @property
    def label(self) -> str:
        """Libellé en français (« à faire », « terminée »...)."""
        return {"todo": "à faire", "done": "terminée", "migrated": "migrée",
                "scheduled": "planifiée",
                "cancelled": "abandonnée"}[self.value]


class Signifier(Enum):
    """Signifiants ajoutés devant une entrée pour la mettre en valeur."""

    PRIORITY = "*"
    IDEA = "!"


def _optional_date(value: Optional[str]) -> Optional[date]:
    """Convertit une chaîne ISO en date (ou None)."""
    return date.fromisoformat(value) if value else None


def _optional_time(value: Optional[str]) -> Optional[time]:
    """Convertit une chaîne ISO en heure (ou None)."""
    return time.fromisoformat(value) if value else None


class Entry(ABC):
    """Classe de base abstraite de toutes les entrées du journal.

    :param name: nom court de l'entrée (obligatoire, non vide)
    :param description: texte libre facultatif
    :param log_date: date du log auquel l'entrée appartient
        (par défaut aujourd'hui)
    :param signifier: signifiant facultatif (priorité, idée)
    :raises EmptyNameError: si le nom est vide
    """

    #: Registre ``nom de classe -> classe`` rempli automatiquement par
    #: :meth:`__init_subclass__`. Il permet à :meth:`from_dict` de savoir
    #: quelle classe instancier à partir du champ ``"type"`` du JSON, sans
    #: une longue suite de ``if``.
    _registry: ClassVar[dict[str, type[Entry]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Enregistre chaque sous-classe dans le registre."""
        super().__init_subclass__(**kwargs)
        Entry._registry[cls.__name__] = cls

    def __init__(
        self,
        name: str,
        description: str = "",
        log_date: Optional[date] = None,
        signifier: Optional[Signifier] = None,
    ) -> None:
        """Initialise les attributs communs à toutes les entrées."""
        # L'identifiant est unique et ne change jamais : deux entrées peuvent
        # porter le même nom (cf. migration), on ne doit donc pas s'y fier.
        self._id: str = uuid.uuid4().hex
        self._created_at: datetime = datetime.now()
        self.name = name  # passe par le setter -> validation
        self.description: str = description
        self.log_date: date = log_date or date.today()
        self.signifier: Optional[Signifier] = signifier

    # --- Encapsulation ---------------------------------------------------
    @property
    def id(self) -> str:
        """Identifiant unique (lecture seule)."""
        return self._id

    @property
    def created_at(self) -> datetime:
        """Date et heure de création (lecture seule)."""
        return self._created_at

    @property
    def name(self) -> str:
        """Nom de l'entrée."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Modifie le nom après validation."""
        if not isinstance(value, str) or not value.strip():
            raise EmptyNameError("Le nom d'une entrée ne peut pas être vide.")
        self._name = value.strip()

    @property
    def kind(self) -> str:
        """Type d'entrée en minuscules : ``task``, ``event`` ou ``note``."""
        return type(self).__name__.lower()

    # --- Polymorphisme ----------------------------------------------------
    @property
    @abstractmethod
    def symbol(self) -> str:
        """Symbole de rapid logging propre au type d'entrée."""

    def _prefix(self) -> str:
        """Retourne le signifiant suivi d'un espace (ou une chaîne vide)."""
        return f"{self.signifier.value} " if self.signifier else ""

    def render(self) -> str:
        """Retourne la ligne affichée dans un log (ex. ``* • Réviser``)."""
        return f"{self._prefix()}{self.symbol} {self.name}"

    # --- Sérialisation ----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Sérialise l'entrée en dictionnaire (utile pour le JSON).

        Les sous-classes complètent ce dictionnaire avec leurs attributs.
        """
        return {
            "type": type(self).__name__,
            "id": self._id,
            "name": self._name,
            "description": self.description,
            "created_at": self._created_at.isoformat(),
            "log_date": self.log_date.isoformat(),
            "signifier": self.signifier.value if self.signifier else None,
        }

    @classmethod
    def _build(cls, data: dict[str, Any]) -> Entry:
        """Construit l'objet à partir des champs propres à la classe.

        Redéfinie par les sous-classes qui ont des attributs en plus.
        """
        return cls(data["name"], data.get("description", ""),
                   _optional_date(data["log_date"]),
                   Signifier(data["signifier"]) if data.get("signifier")
                   else None)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Entry:
        """Reconstruit une entrée à partir de :meth:`to_dict`.

        L'identifiant et la date de création d'origine sont restaurés :
        une tâche rechargée reste la même tâche (indispensable pour
        ``origin_id``).

        :raises StorageError: si le dictionnaire est incomplet ou invalide
        """
        if not isinstance(data, dict):
            raise StorageError("Une entrée doit être un objet JSON.")
        entry_cls = Entry._registry.get(data.get("type", ""))
        if entry_cls is None:
            raise StorageError(f"Type d'entrée inconnu : {data.get('type')!r}")
        try:
            entry = entry_cls._build(data)
            entry_id = data["id"]
            if not isinstance(entry_id, str) or not entry_id:
                raise ValueError("identifiant invalide")
            entry._id = entry_id
            entry._created_at = datetime.fromisoformat(data["created_at"])
        except (KeyError, ValueError, TypeError) as exc:
            # EmptyNameError et InvalidDateError sont des ValueError :
            # elles sont aussi converties en StorageError ici.
            raise StorageError(f"Entrée invalide ({exc}) : {data!r}") from exc
        return entry

    def __repr__(self) -> str:
        """Représentation utile pour le débogage."""
        return f"{type(self).__name__}(id={self._id[:8]}, name={self._name!r})"


class Task(Entry):
    """Tâche : seule entrée qui possède un cycle de vie.

    Règle métier : seule une tâche à l'état ``TODO`` peut changer d'état.

    :param origin_id: id de la tâche dont celle-ci est issue par
        migration ou planification (None si c'est une tâche originale)
    :param deadline: date limite facultative
    """

    _SYMBOLS: ClassVar[dict[TaskState, str]] = {
        TaskState.TODO: "•",
        TaskState.DONE: "×",
        TaskState.MIGRATED: ">",
        TaskState.SCHEDULED: "<",
    }

    def __init__(
        self,
        name: str,
        description: str = "",
        log_date: Optional[date] = None,
        signifier: Optional[Signifier] = None,
        origin_id: Optional[str] = None,
        deadline: Optional[date] = None,
    ) -> None:
        """Crée une tâche à l'état TODO."""
        super().__init__(name, description, log_date, signifier)
        self._state: TaskState = TaskState.TODO
        self.origin_id: Optional[str] = origin_id
        self.deadline: Optional[date] = deadline

    @property
    def state(self) -> TaskState:
        """État courant (modifiable uniquement via les méthodes)."""
        return self._state

    @property
    def symbol(self) -> str:
        """Symbole selon l'état de la tâche."""
        return self._SYMBOLS.get(self._state, "•")

    def render(self) -> str:
        """Affiche la tâche ; une tâche abandonnée est barrée."""
        if self._state is TaskState.CANCELLED:
            line = f"{self._prefix()}~~{self.name}~~"
        else:
            line = super().render()
        if self.deadline is not None:
            line += f" (avant le {self.deadline:%d/%m/%Y})"
        return line

    def is_overdue(self, today: Optional[date] = None) -> bool:
        """Indique si la tâche est encore à faire après sa date limite."""
        today = today or date.today()
        return (self._state is TaskState.TODO
                and self.deadline is not None and self.deadline < today)

    # --- Cycle de vie -----------------------------------------------------
    def _transition(self, new_state: TaskState) -> None:
        """Applique un changement d'état en vérifiant la règle métier."""
        if self._state is not TaskState.TODO:
            logger.error(
                "Transition interdite %s -> %s pour %r",
                self._state.value, new_state.value, self,
            )
            raise InvalidTransitionError(
                f"« {self.name} » est déjà {self._state.label} : seule une "
                f"tâche à faire peut devenir {new_state.label}."
            )
        logger.debug("%r : %s -> %s", self, self._state.value,
                     new_state.value)
        self._state = new_state

    def complete(self) -> None:
        """Marque la tâche comme terminée."""
        self._transition(TaskState.DONE)

    def cancel(self) -> None:
        """Abandonne la tâche (devenue sans objet)."""
        self._transition(TaskState.CANCELLED)

    def schedule(self) -> None:
        """Marque la tâche comme planifiée dans le Future Log.

        Comme pour la migration, la copie dans le Future Log est créée par
        le Journal (voir ``Journal.schedule_task``).
        """
        self._transition(TaskState.SCHEDULED)

    def mark_migrated(self) -> None:
        """Marque la tâche comme migrée.

        Ne crée pas la nouvelle tâche : c'est le rôle du Journal, qui
        connaît le log cible (voir ``Journal.migrate_task``).
        """
        self._transition(TaskState.MIGRATED)

    # --- Sérialisation ----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Ajoute l'état, l'origine et la date limite."""
        data = super().to_dict()
        data["state"] = self._state.value
        data["origin_id"] = self.origin_id
        data["deadline"] = self.deadline.isoformat() if self.deadline else None
        return data

    @classmethod
    def _build(cls, data: dict[str, Any]) -> Task:
        """Reconstruit une tâche, état compris."""
        task = cls(data["name"], data.get("description", ""),
                   _optional_date(data["log_date"]),
                   Signifier(data["signifier"]) if data.get("signifier")
                   else None,
                   origin_id=data.get("origin_id"),
                   deadline=_optional_date(data.get("deadline")))
        # On restaure l'état directement : rejouer les transitions n'aurait
        # pas de sens pour une tâche qui est déjà dans cet état.
        task._state = TaskState(data.get("state", "todo"))
        return task


class Event(Entry):
    """Événement : se produit à une date (et éventuellement une heure).

    :param event_time: heure de début facultative
    :param end_time: heure de fin facultative (exige une heure de début
        et doit être après elle)
    :raises InvalidDateError: si les heures sont incohérentes
    """

    def __init__(
        self,
        name: str,
        event_date: date,
        event_time: Optional[time] = None,
        description: str = "",
        signifier: Optional[Signifier] = None,
        end_time: Optional[time] = None,
    ) -> None:
        """Crée un événement rattaché au log de sa date."""
        if not isinstance(event_date, date):
            raise InvalidDateError("Un événement doit avoir une date.")
        if end_time is not None and (event_time is None
                                     or end_time <= event_time):
            raise InvalidDateError(
                "L'heure de fin doit suivre une heure de début.")
        super().__init__(name, description, event_date, signifier)
        self.event_time: Optional[time] = event_time
        self.end_time: Optional[time] = end_time

    @property
    def symbol(self) -> str:
        """Symbole d'un événement."""
        return "○"

    def render(self) -> str:
        """Ajoute l'heure (ou le créneau) devant le nom si elle est connue."""
        if self.event_time is None:
            return super().render()
        slot = f"{self.event_time:%H:%M}"
        if self.end_time is not None:
            slot += f"-{self.end_time:%H:%M}"
        return f"{self._prefix()}{self.symbol} {slot} {self.name}"

    def to_dict(self) -> dict[str, Any]:
        """Ajoute les heures au dictionnaire de base."""
        data = super().to_dict()
        data["event_time"] = (self.event_time.isoformat()
                              if self.event_time else None)
        data["end_time"] = self.end_time.isoformat() if self.end_time else None
        return data

    @classmethod
    def _build(cls, data: dict[str, Any]) -> Event:
        """Reconstruit un événement avec ses heures."""
        return cls(data["name"], date.fromisoformat(data["log_date"]),
                   _optional_time(data.get("event_time")),
                   data.get("description", ""),
                   Signifier(data["signifier"]) if data.get("signifier")
                   else None,
                   end_time=_optional_time(data.get("end_time")))


class Note(Entry):
    """Note : information, observation. Pas de cycle de vie."""

    @property
    def symbol(self) -> str:
        """Symbole d'une note."""
        return "–"
