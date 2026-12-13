"""Trackers : habitudes, humeur et sessions de concentration.

Dans la méthode Bullet Journal, les *trackers* sont des pages où l'on
coche chaque jour une habitude (sport, lecture...) ou où l'on note son
humeur. On y ajoute ici les sessions de concentration (méthode Pomodoro).

Ces données sont rangées à part du journal, dans ``trackers.json`` à côté
du fichier du journal ::

    trackers = Trackers()
    trackers.add_habit("Lire 20 minutes")
    trackers.toggle("Lire 20 minutes", date.today())
    trackers.set_mood(date.today(), 4, "bonne journée")
    trackers.add_focus(date.today(), 25, "Réviser les probas")
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from os import PathLike
from pathlib import Path
from typing import Any, Optional, Union

from bujo.exceptions import BujoError, EmptyNameError, StorageError
from bujo.storage import read_json, write_json_atomic

logger = logging.getLogger(__name__)

#: Libellé de chaque niveau d'humeur (1 à 5).
MOOD_LABELS: dict[int, str] = {1: "Difficile", 2: "Bof", 3: "Correct",
                               4: "Bien", 5: "Super"}


class TrackerError(BujoError):
    """Levée pour une habitude inconnue ou déjà existante."""


@dataclass(frozen=True)
class Mood:
    """Humeur d'un jour : une note de 1 à 5 et un commentaire facultatif."""

    score: int
    note: str = ""

    @property
    def label(self) -> str:
        """Libellé de la note (« Bien », « Super »...)."""
        return MOOD_LABELS[self.score]


@dataclass(frozen=True)
class FocusSession:
    """Une session de concentration terminée."""

    day: date
    minutes: int
    label: str = ""


def _days(start: date, end: date) -> list[date]:
    """Liste des jours de ``start`` à ``end`` inclus."""
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


@dataclass
class Trackers:
    """Habitudes cochées, humeurs et sessions de concentration."""

    habits: dict[str, set[date]] = field(default_factory=dict)
    moods: dict[date, Mood] = field(default_factory=dict)
    focus: list[FocusSession] = field(default_factory=list)

    # --- Habitudes ---
    def _habit(self, name: str) -> str:
        """Retrouve le nom exact d'une habitude (lève TrackerError)."""
        key = name.strip() if isinstance(name, str) else name
        if key not in self.habits:
            raise TrackerError(f"L'habitude {name!r} n'existe pas.")
        return key

    def add_habit(self, name: str) -> str:
        """Ajoute une habitude à suivre et retourne son nom nettoyé.

        :raises EmptyNameError: si le nom est vide
        :raises TrackerError: si l'habitude existe déjà
        """
        if not isinstance(name, str) or not name.strip():
            raise EmptyNameError("Une habitude doit avoir un nom.")
        name = name.strip()
        if name in self.habits:
            raise TrackerError(f"L'habitude {name!r} existe déjà.")
        self.habits[name] = set()
        logger.info("Nouvelle habitude : %s", name)
        return name

    def remove_habit(self, name: str) -> None:
        """Supprime une habitude et tout son historique."""
        del self.habits[self._habit(name)]
        logger.info("Habitude supprimée : %s", name)

    def toggle(self, name: str, day: date) -> bool:
        """Coche ou décoche une habitude pour un jour ; retourne l'état."""
        done = self.habits[self._habit(name)]
        if day in done:
            done.discard(day)
            return False
        done.add(day)
        return True

    def is_done(self, name: str, day: date) -> bool:
        """Indique si l'habitude a été cochée ce jour-là."""
        return day in self.habits[self._habit(name)]

    def streak(self, name: str, today: Optional[date] = None) -> int:
        """Nombre de jours consécutifs cochés jusqu'à aujourd'hui.

        Si aujourd'hui n'est pas encore coché, la série qui s'arrête hier
        compte quand même : la journée n'est pas finie.
        """
        done = self.habits[self._habit(name)]
        day = today or date.today()
        if day not in done:
            day -= timedelta(days=1)
        count = 0
        while day in done:
            count += 1
            day -= timedelta(days=1)
        return count

    def rate(self, name: str, start: date, end: date) -> float:
        """Part des jours de la période où l'habitude a été cochée (0 à 1)."""
        days = _days(start, end)
        if not days:
            return 0.0
        done = self.habits[self._habit(name)]
        return sum(d in done for d in days) / len(days)

    # --- Humeur ---
    def set_mood(self, day: date, score: int, note: str = "") -> Mood:
        """Enregistre l'humeur d'un jour (remplace la précédente).

        :raises ValueError: si la note n'est pas un entier de 1 à 5
        """
        if not isinstance(score, int) or isinstance(score, bool) \
                or score not in MOOD_LABELS:
            raise ValueError("L'humeur est une note de 1 à 5.")
        mood = Mood(score, str(note or "").strip())
        self.moods[day] = mood
        return mood

    def clear_mood(self, day: date) -> None:
        """Efface l'humeur d'un jour (sans erreur si elle n'existe pas)."""
        self.moods.pop(day, None)

    def mood_series(self, start: date, end: date) -> list[tuple[date, Mood]]:
        """Humeurs enregistrées entre deux dates, dans l'ordre."""
        return [(d, self.moods[d]) for d in sorted(self.moods)
                if start <= d <= end]

    # --- Concentration ---
    def add_focus(self, day: date, minutes: int,
                  label: str = "") -> FocusSession:
        """Enregistre une session de concentration terminée.

        :raises ValueError: si la durée n'est pas un entier positif
        """
        if not isinstance(minutes, int) or isinstance(minutes, bool) \
                or minutes <= 0:
            raise ValueError("La durée doit être un nombre de minutes > 0.")
        session = FocusSession(day, minutes, str(label or "").strip())
        self.focus.append(session)
        return session

    def focus_on(self, day: date) -> list[FocusSession]:
        """Sessions d'un jour."""
        return [s for s in self.focus if s.day == day]

    def focus_minutes(self, day: date) -> int:
        """Minutes de concentration d'un jour."""
        return sum(s.minutes for s in self.focus_on(day))

    # --- Sérialisation ---
    def to_dict(self) -> dict[str, Any]:
        """Convertit les trackers en dictionnaire JSON."""
        return {
            "format": "bujo-trackers", "version": 1,
            "habits": {name: sorted(d.isoformat() for d in days)
                       for name, days in self.habits.items()},
            "moods": {d.isoformat(): {"score": m.score, "note": m.note}
                      for d, m in sorted(self.moods.items())},
            "focus": [{"day": s.day.isoformat(), "minutes": s.minutes,
                       "label": s.label} for s in self.focus],
        }

    @classmethod
    def from_dict(cls, data: Any) -> Trackers:
        """Reconstruit les trackers ; lève StorageError si invalides."""
        if not isinstance(data, dict) or data.get("format") != "bujo-trackers":
            raise StorageError("Ce fichier ne contient pas de trackers bujo.")
        trackers = cls()
        try:
            for name, days in data.get("habits", {}).items():
                trackers.add_habit(name)
                trackers.habits[name.strip()] = {date.fromisoformat(d)
                                                 for d in days}
            for day, mood in data.get("moods", {}).items():
                trackers.set_mood(date.fromisoformat(day), mood["score"],
                                  mood.get("note", ""))
            for item in data.get("focus", []):
                trackers.add_focus(date.fromisoformat(item["day"]),
                                   item["minutes"], item.get("label", ""))
        except (AttributeError, KeyError, TypeError, ValueError,
                TrackerError) as exc:
            raise StorageError(f"Trackers invalides : {exc}") from exc
        return trackers


def trackers_path(journal_file: Union[str, PathLike[str]]) -> Path:
    """Fichier des trackers : ``trackers.json`` à côté du journal."""
    return Path(journal_file).with_name("trackers.json")


def save_trackers(trackers: Trackers,
                  path: Union[str, PathLike[str]]) -> Path:
    """Sauvegarde les trackers (écriture atomique, droits restreints)."""
    return write_json_atomic(trackers.to_dict(), path, backup=False)


def load_trackers(path: Union[str, PathLike[str]]) -> Trackers:
    """Recharge les trackers (vides si le fichier n'existe pas encore).

    :raises StorageError: si le fichier existe mais est invalide
    """
    if not Path(path).exists():
        return Trackers()
    return Trackers.from_dict(read_json(path))
