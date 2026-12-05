"""Recherche d'entrées selon des critères combinables.

Tous les critères sont facultatifs et se combinent par un ET logique ::

    search(journal, kind="task", state=TaskState.TODO,
           signifier=Signifier.PRIORITY, keyword="projet",
           start=date(2026, 12, 1), end=date(2026, 12, 31))
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from datetime import date
from enum import Enum
from typing import Any, Optional, TypeVar, Union

from bujo.entries import Entry, Signifier, Task, TaskState
from bujo.exceptions import InvalidDateError
from bujo.journal import Journal

#: Types d'entrées acceptés par le critère ``kind``.
KINDS = ("task", "event", "note")

E = TypeVar("E", bound=Enum)


def normalize(text: str) -> str:
    """Met un texte en minuscules et retire les accents.

    Ainsi, chercher « evenement » trouve « Événement ».
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _as_enum(value: Any, enum_cls: type[E]) -> Optional[E]:
    """Accepte un membre d'Enum ou sa valeur texte (``"todo"``, ``"*"``)."""
    if value is None or isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError:
        # On accepte aussi le nom du membre : "PRIORITY", "done"...
        try:
            return enum_cls[str(value).upper()]
        except KeyError:
            raise ValueError(f"Valeur inconnue : {value!r}") from None


def search(
    journal: Journal,
    kind: Optional[str] = None,
    state: Optional[Union[TaskState, str]] = None,
    signifier: Optional[Union[Signifier, str]] = None,
    start: Optional[date] = None,
    end: Optional[date] = None,
    keyword: Optional[str] = None,
    collection: Optional[str] = None,
) -> list[Entry]:
    """Recherche des entrées dans tout le journal.

    :param kind: ``"task"``, ``"event"`` ou ``"note"``
    :param state: état des tâches (implique ``kind="task"``)
    :param signifier: signifiant (priorité ``*`` ou idée ``!``)
    :param start: date de log minimale (incluse)
    :param end: date de log maximale (incluse)
    :param keyword: texte à chercher dans le nom ou la description,
        sans tenir compte de la casse ni des accents
    :param collection: limiter la recherche à une collection
    :return: les entrées trouvées, triées par date de log puis de création
    :raises ValueError: si un critère a une valeur inconnue
    :raises InvalidDateError: si ``start`` est après ``end``
    """
    if kind is not None and kind not in KINDS:
        raise ValueError(f"Type inconnu : {kind!r} (attendu : {KINDS})")
    state = _as_enum(state, TaskState)
    signifier = _as_enum(signifier, Signifier)
    if start and end and start > end:
        raise InvalidDateError("La date de début est après la date de fin.")
    wanted = normalize(keyword) if keyword else None

    entries: Iterable[Entry] = (journal.collection(collection)
                                if collection is not None
                                else journal.entries())
    results = []
    for entry in entries:
        if kind is not None and entry.kind != kind:
            continue
        if state is not None and not (isinstance(entry, Task)
                                      and entry.state is state):
            continue
        if signifier is not None and entry.signifier is not signifier:
            continue
        if start is not None and entry.log_date < start:
            continue
        if end is not None and entry.log_date > end:
            continue
        if wanted is not None and wanted not in normalize(
                f"{entry.name} {entry.description}"):
            continue
        results.append(entry)
    return sorted(results, key=lambda e: (e.log_date, e.created_at))


def overdue_tasks(journal: Journal,
                  today: Optional[date] = None) -> list[Task]:
    """Retourne les tâches à faire dont la date limite est dépassée."""
    return [e for e in journal.entries()
            if isinstance(e, Task) and e.is_overdue(today)]
