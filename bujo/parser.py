"""Saisie rapide : transformer une ligne de rapid logging en entrée.

On écrit comme sur papier, et la bibliothèque comprend ::

    "• Réviser pytest"          -> tâche
    "* • Rendre le projet"      -> tâche prioritaire
    "○ 14:00-15:30 Réunion"     -> événement avec créneau
    "– Il pleut"                -> note
    "! – Idée d'appli"          -> note marquée comme idée
    "Acheter du pain"           -> tâche (type par défaut)

Des équivalents ASCII sont acceptés pour pouvoir taper au clavier :
``.`` ou ``-`` pour une tâche ou une note (voir :data:`SYMBOLS`), ``o``
pour un événement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import time
from typing import Optional

from bujo.entries import Signifier
from bujo.exceptions import ParseError

#: Symbole -> type d'entrée. ``-`` (tiret ASCII) désigne une note, comme
#: le tiret demi-cadratin ``–`` du rapid logging.
SYMBOLS: dict[str, str] = {
    "•": "task", ".": "task",
    "○": "event", "o": "event",
    "–": "note", "-": "note",
}

# Signifiant facultatif, symbole facultatif, puis le texte. Le symbole
# doit être suivi d'un espace pour ne pas confondre « o » avec le début
# d'un mot (« oignons »).
_LINE_RE = re.compile(
    r"^\s*(?:(?P<sig>[*!])\s+)?(?:(?P<sym>[•.○o–-])\s+)?(?P<text>.*?)\s*$"
)
# Heure de début, et éventuellement de fin, au début du texte d'un
# événement : « 14:00 », « 9h30 », « 14:00-15:30 ».
_TIME_RE = re.compile(
    r"^(?P<start>\d{1,2}[:h]\d{2})(?:\s*-\s*(?P<end>\d{1,2}[:h]\d{2}))?\s+"
    r"(?P<rest>.+)$"
)


@dataclass(frozen=True)
class ParsedLine:
    """Résultat de l'analyse d'une ligne de saisie rapide."""

    kind: str
    name: str
    signifier: Optional[Signifier] = None
    start: Optional[time] = None
    end: Optional[time] = None


def _parse_time(value: str) -> time:
    """Convertit ``"14:00"`` ou ``"9h30"`` en objet ``time``."""
    hours, minutes = re.split("[:h]", value)
    try:
        return time(int(hours), int(minutes))
    except ValueError as exc:
        raise ParseError(f"Heure invalide : {value}") from exc


def parse_line(line: str) -> ParsedLine:
    """Analyse une ligne de rapid logging.

    :raises ParseError: si la ligne est vide ou si une heure est invalide
    """
    if not isinstance(line, str):
        raise ParseError("La saisie doit être une chaîne de caractères.")
    match = _LINE_RE.match(line)
    # L'expression accepte toute chaîne : match n'est jamais None.
    assert match is not None
    text = match["text"]
    # Une ligne vide, ou réduite à un symbole (« • », « * »), n'a pas de nom.
    if not text or text in SYMBOLS or text in ("*", "!"):
        raise ParseError("La ligne ne contient pas de texte.")
    signifier = Signifier(match["sig"]) if match["sig"] else None
    kind = SYMBOLS[match["sym"]] if match["sym"] else "task"

    start = end = None
    if kind == "event":
        time_match = _TIME_RE.match(text)
        if time_match:
            start = _parse_time(time_match["start"])
            if time_match["end"]:
                end = _parse_time(time_match["end"])
            text = time_match["rest"]
    return ParsedLine(kind, text, signifier, start, end)
