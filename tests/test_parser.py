"""Tests de la saisie rapide (parser)."""

from datetime import time

import pytest

from bujo import ParseError, Signifier
from bujo.parser import parse_line


@pytest.mark.parametrize("line, kind, name", [
    ("• Réviser pytest", "task", "Réviser pytest"),
    (". Réviser", "task", "Réviser"),
    ("Acheter du pain", "task", "Acheter du pain"),
    ("○ Réunion", "event", "Réunion"),
    ("o Réunion", "event", "Réunion"),
    ("– Il pleut", "note", "Il pleut"),
    ("- Il pleut", "note", "Il pleut"),
    ("oignons et carottes", "task", "oignons et carottes"),
    ("   • espaces autour   ", "task", "espaces autour"),
])
def test_kinds(line, kind, name):
    """Le symbole détermine le type ; sans symbole, c'est une tâche."""
    parsed = parse_line(line)
    assert (parsed.kind, parsed.name, parsed.signifier) == (kind, name, None)


@pytest.mark.parametrize("line, signifier", [
    ("* • Rendre le projet", Signifier.PRIORITY),
    ("! – Idée d'appli", Signifier.IDEA),
    ("* Sans symbole", Signifier.PRIORITY),
])
def test_signifiers(line, signifier):
    """Le signifiant facultatif est reconnu."""
    assert parse_line(line).signifier is signifier


@pytest.mark.parametrize("line, start, end, name", [
    ("○ 14:00 Réunion", time(14), None, "Réunion"),
    ("○ 9h30 Cours", time(9, 30), None, "Cours"),
    ("○ 14:00-15:30 Réunion", time(14), time(15, 30), "Réunion"),
    ("○ 14:00 - 15:30 Réunion", time(14), time(15, 30), "Réunion"),
    ("○ Réunion à 14:00", None, None, "Réunion à 14:00"),
])
def test_event_times(line, start, end, name):
    """Les heures en tête d'un événement sont extraites."""
    parsed = parse_line(line)
    assert (parsed.start, parsed.end, parsed.name) == (start, end, name)


def test_time_is_not_parsed_for_tasks():
    """Pour une tâche, l'heure fait partie du nom."""
    assert parse_line("• 14:00 appeler").name == "14:00 appeler"


@pytest.mark.parametrize("line", ["", "   ", "•", "* ", "!", 42])
def test_empty_lines_are_rejected(line):
    """Une ligne vide ou réduite à un symbole est refusée."""
    with pytest.raises(ParseError):
        parse_line(line)


def test_invalid_hour():
    """Une heure impossible est refusée."""
    with pytest.raises(ParseError):
        parse_line("○ 25:00 Fête")
