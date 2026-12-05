"""bujo : bibliothèque Python de Bullet Journal.

Point d'entrée principal : la classe :class:`~bujo.journal.Journal`.

Exemple ::

    from bujo import Journal
    journal = Journal()
    journal.quick_add("* • Rendre le projet")
    print(journal.daily_log().render())
"""

import logging

from bujo.entries import Entry, Event, Note, Signifier, Task, TaskState
from bujo.exceptions import (
    AmbiguousIdError,
    BujoError,
    CollectionError,
    EmptyNameError,
    EntryNotFoundError,
    FutureLogFullError,
    InvalidDateError,
    InvalidTransitionError,
    ParseError,
    StorageError,
)
from bujo.journal import IndexEntry, Journal
from bujo.logging_config import setup_logging
from bujo.logs import Collection, DailyLog, FutureLog, MonthlyLog

__version__ = "1.1.0"

# Bonne pratique pour une bibliothèque : ne rien afficher par défaut,
# c'est l'application qui décide (via setup_logging).
logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "Entry", "Event", "Note", "Signifier", "Task", "TaskState",
    "Journal", "IndexEntry",
    "DailyLog", "MonthlyLog", "FutureLog", "Collection",
    "BujoError", "AmbiguousIdError", "CollectionError", "EmptyNameError",
    "EntryNotFoundError", "FutureLogFullError", "InvalidDateError",
    "InvalidTransitionError", "ParseError", "StorageError",
    "setup_logging",
]
