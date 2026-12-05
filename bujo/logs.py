"""Organisation des entrées en logs.

* :class:`DailyLog` : le journal d'une journée ;
* :class:`MonthlyLog` : la vue d'un mois (calendrier + tâches du mois) ;
* :class:`FutureLog` : les mois à venir ;
* :class:`Collection` : une page thématique libre (lectures, courses...).

Toutes ces pages héritent de :class:`BaseLog`, qui gère le stockage des
entrées et leur affichage en rapid logging.
"""

from __future__ import annotations

import calendar
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import date
from typing import Optional

from bujo.entries import Entry, Event, Task, TaskState
from bujo.exceptions import (EmptyNameError, EntryNotFoundError,
                             FutureLogFullError, InvalidDateError)

#: Noms des mois en français (index 1 à 12).
MONTH_NAMES: tuple[str, ...] = (
    "", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet",
    "Août", "Septembre", "Octobre", "Novembre", "Décembre",
)

#: Initiales des jours de la semaine (lundi = 0, comme ``date.weekday()``).
WEEKDAY_LETTERS: str = "LMMJVSD"


def check_month(year: int, month: int) -> None:
    """Vérifie qu'un couple (année, mois) est valide.

    :raises InvalidDateError: si le mois n'est pas entre 1 et 12 ou si
        l'année est hors de l'intervalle géré par ``datetime``
    """
    if not 1 <= month <= 12 or not 1 <= year <= 9999:
        raise InvalidDateError(f"Mois invalide : {month:02d}/{year}")


def next_month(year: int, month: int) -> tuple[int, int]:
    """Retourne le mois qui suit ``month`` (décembre -> janvier)."""
    return (year + 1, 1) if month == 12 else (year, month + 1)


def month_label(year: int, month: int) -> str:
    """Retourne un libellé lisible, par exemple ``Décembre 2026``."""
    return f"{MONTH_NAMES[month]} {year}"


class BaseLog(ABC):
    """Page du journal contenant des entrées.

    Les entrées sont stockées dans un dictionnaire ``id -> Entry`` :
    accès, ajout et suppression en O(1), et l'ordre d'insertion est
    conservé (dict ordonné depuis Python 3.7) pour l'affichage. C'est
    l'ordre du rapid logging : on écrit au fil de l'eau.
    """

    def __init__(self) -> None:
        """Initialise un log vide."""
        self._entries: dict[str, Entry] = {}

    @property
    @abstractmethod
    def title(self) -> str:
        """Titre affiché en en-tête du log."""

    @property
    @abstractmethod
    def kind(self) -> str:
        """Type de page : daily, monthly, future ou collection."""

    def add(self, entry: Entry) -> None:
        """Ajoute une entrée au log."""
        self._entries[entry.id] = entry

    def remove(self, entry_id: str) -> Entry:
        """Retire et retourne l'entrée d'identifiant ``entry_id``."""
        try:
            return self._entries.pop(entry_id)
        except KeyError:
            raise EntryNotFoundError(entry_id) from None

    def get(self, entry_id: str) -> Entry:
        """Retourne l'entrée d'identifiant ``entry_id``."""
        try:
            return self._entries[entry_id]
        except KeyError:
            raise EntryNotFoundError(entry_id) from None

    def __contains__(self, entry_id: object) -> bool:
        """Permet d'écrire ``entry_id in log``."""
        return entry_id in self._entries

    def __iter__(self) -> Iterator[Entry]:
        """Permet d'écrire ``for entry in log``."""
        return iter(self._entries.values())

    def __len__(self) -> int:
        """Nombre d'entrées du log."""
        return len(self._entries)

    def pending_tasks(self) -> list[Task]:
        """Retourne les tâches encore à faire (état TODO)."""
        return [e for e in self if isinstance(e, Task)
                and e.state is TaskState.TODO]

    @staticmethod
    def render_lines(
        entries: Iterable[Entry],
        show_ids: bool = False,
        show_descriptions: bool = False,
        hide_closed: bool = False,
    ) -> list[str]:
        """Transforme des entrées en lignes de rapid logging.

        :param show_ids: préfixe chaque ligne par les 8 premiers caractères
            de l'identifiant (pratique en ligne de commande)
        :param show_descriptions: ajoute la description, indentée, sous
            l'entrée
        :param hide_closed: masque les tâches qui ne sont plus à faire
            (terminées, migrées, planifiées, abandonnées)
        """
        lines: list[str] = []
        for entry in entries:
            if (hide_closed and isinstance(entry, Task)
                    and entry.state is not TaskState.TODO):
                continue
            line = entry.render()
            if show_ids:
                line = f"[{entry.id[:8]}] {line}"
            lines.append(line)
            if show_descriptions and entry.description:
                indent = " " * 11 if show_ids else "  "
                lines.append(f"{indent}{entry.description}")
        return lines

    def render(
        self,
        show_ids: bool = False,
        show_descriptions: bool = False,
        hide_closed: bool = False,
    ) -> str:
        """Affiche le log en rapid logging (titre + une ligne par entrée).

        Les options sont celles de :meth:`render_lines`.
        """
        lines = [f"# {self.title}"]
        lines += self.render_lines(self, show_ids, show_descriptions,
                                   hide_closed)
        return "\n".join(lines)


class DailyLog(BaseLog):
    """Journal d'une journée."""

    def __init__(self, day: date) -> None:
        """Crée le log du jour ``day``."""
        super().__init__()
        self.day: date = day

    @property
    def title(self) -> str:
        """Titre du type ``23/11/2026``."""
        return self.day.strftime("%d/%m/%Y")

    @property
    def kind(self) -> str:
        """Type de page."""
        return "daily"


class MonthlyLog(BaseLog):
    """Vue d'un mois : la page des tâches du mois.

    La page calendrier est construite par :meth:`calendar_page`, à partir
    des événements des Daily Logs (que seul le Journal connaît).
    """

    def __init__(self, year: int, month: int) -> None:
        """Crée le log du mois ``month`` de l'année ``year``."""
        check_month(year, month)
        super().__init__()
        self.year: int = year
        self.month: int = month

    @property
    def title(self) -> str:
        """Titre du type ``11/2026``."""
        return f"{self.month:02d}/{self.year}"

    @property
    def kind(self) -> str:
        """Type de page."""
        return "monthly"

    def calendar_page(
        self, entries_by_day: Optional[Mapping[int, Sequence[Entry]]] = None
    ) -> str:
        """Construit la page calendrier, comme dans un vrai Bullet Journal.

        Une ligne par jour : numéro du jour, initiale du jour de la semaine,
        puis les événements du jour. Exemple ::

            01 L
            02 M  ○ 09:00 Partiel

        :param entries_by_day: entrées à afficher pour chaque jour du mois
            (seuls les événements sont affichés)
        """
        entries_by_day = entries_by_day or {}
        _, nb_days = calendar.monthrange(self.year, self.month)
        lines = [f"# {month_label(self.year, self.month)}"]
        for day in range(1, nb_days + 1):
            letter = WEEKDAY_LETTERS[date(self.year, self.month,
                                          day).weekday()]
            events = [e.render() for e in entries_by_day.get(day, [])
                      if isinstance(e, Event)]
            line = f"{day:02d} {letter}"
            if events:
                line += "  " + " | ".join(events)
            lines.append(line)
        return "\n".join(lines)


class FutureLog(BaseLog):
    """Vue sur les mois à venir.

    Chaque entrée est rangée dans le mois de sa ``log_date`` (le premier
    jour du mois visé). Inspiré du Future Log papier, on peut limiter le
    nombre d'entrées par mois pour garder la page lisible.

    :param max_per_month: nombre maximum d'entrées par mois (None = pas de
        limite)
    """

    def __init__(self, max_per_month: Optional[int] = None) -> None:
        """Crée un Future Log vide.

        :raises ValueError: si la capacité n'est pas un entier positif
        """
        if max_per_month is not None and (
                not isinstance(max_per_month, int) or max_per_month < 1):
            raise ValueError("La capacité doit être un entier positif.")
        super().__init__()
        self.max_per_month: Optional[int] = max_per_month

    @property
    def title(self) -> str:
        """Titre de la page."""
        return "Future Log"

    @property
    def kind(self) -> str:
        """Type de page."""
        return "future"

    def entries_for(self, year: int, month: int) -> list[Entry]:
        """Retourne les entrées prévues pour un mois donné."""
        return [e for e in self
                if (e.log_date.year, e.log_date.month) == (year, month)]

    def months(self) -> list[tuple[int, int]]:
        """Retourne la liste triée des mois qui contiennent des entrées."""
        return sorted({(e.log_date.year, e.log_date.month) for e in self})

    def check_capacity(self, year: int, month: int) -> None:
        """Vérifie qu'on peut encore ajouter une entrée dans ce mois.

        :raises FutureLogFullError: si le mois visé est plein
        """
        if (self.max_per_month is not None
                and len(self.entries_for(year, month)) >= self.max_per_month):
            raise FutureLogFullError(
                f"{month_label(year, month)} contient déjà "
                f"{self.max_per_month} entrées.")

    def add(self, entry: Entry) -> None:
        """Ajoute une entrée en respectant la capacité du mois.

        :raises FutureLogFullError: si le mois visé est plein
        """
        self.check_capacity(entry.log_date.year, entry.log_date.month)
        super().add(entry)

    def render(
        self,
        show_ids: bool = False,
        show_descriptions: bool = False,
        hide_closed: bool = False,
    ) -> str:
        """Affiche le Future Log mois par mois."""
        lines = [f"# {self.title}"]
        for year, month in self.months():
            lines.append(f"## {month_label(year, month)}")
            lines += self.render_lines(self.entries_for(year, month),
                                       show_ids, show_descriptions,
                                       hide_closed)
        return "\n".join(lines)


class Collection(BaseLog):
    """Page thématique libre : liste de lecture, projet, courses...

    :param name: nom unique de la collection (non vide)
    :param description: texte libre facultatif
    :raises EmptyNameError: si le nom est vide
    """

    def __init__(self, name: str, description: str = "") -> None:
        """Crée une collection vide."""
        if not isinstance(name, str) or not name.strip():
            raise EmptyNameError("Une collection doit avoir un nom.")
        super().__init__()
        self.name: str = name.strip()
        self.description: str = description

    @property
    def title(self) -> str:
        """Le titre d'une collection est son nom."""
        return self.name

    @property
    def kind(self) -> str:
        """Type de page."""
        return "collection"
