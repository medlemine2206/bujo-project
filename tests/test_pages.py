"""Tests des pages du niveau 3 : Future Log, collections, calendrier."""

from datetime import date, time

import pytest

from bujo import (Collection, EmptyNameError, Event, FutureLog,
                  FutureLogFullError, InvalidDateError, MonthlyLog, Note,
                  Task)
from bujo.logs import BaseLog, check_month, month_label, next_month


def test_next_month_and_label():
    """next_month passe de décembre à janvier ; le libellé est en français."""
    assert next_month(2026, 11) == (2026, 12)
    assert next_month(2026, 12) == (2027, 1)
    assert month_label(2027, 2) == "Février 2027"


@pytest.mark.parametrize("year, month", [(2026, 0), (2026, 13), (0, 5)])
def test_check_month_rejects(year, month):
    """Un mois ou une année hors limites est refusé."""
    with pytest.raises(InvalidDateError):
        check_month(year, month)


def test_render_options():
    """Les identifiants, descriptions et filtres s'appliquent au rendu."""
    done = Task("Fini", "détail")
    done.complete()
    todo = Task("À faire", "à lire")
    lines = BaseLog.render_lines([done, todo], show_ids=True,
                                 show_descriptions=True, hide_closed=True)
    assert lines == [f"[{todo.id[:8]}] • À faire", " " * 11 + "à lire"]
    assert BaseLog.render_lines([todo], show_descriptions=True) == [
        "• À faire", "  à lire"]


def test_calendar_page_lists_days_and_events():
    """La page calendrier a une ligne par jour et affiche les événements."""
    page = MonthlyLog(2026, 12)
    ev = Event("Partiel", date(2026, 12, 2), time(9))
    text = page.calendar_page({2: [ev, Note("ignorée")]})
    lines = text.splitlines()
    assert lines[0] == "# Décembre 2026"
    assert len(lines) == 1 + 31
    assert lines[1] == "01 M"  # 1er décembre 2026 = mardi
    assert lines[2] == "02 M  ○ 09:00 Partiel"
    assert MonthlyLog(2027, 2).calendar_page().count("\n") == 28


def test_kinds_of_pages():
    """Chaque page connaît son type."""
    assert MonthlyLog(2026, 1).kind == "monthly"
    assert FutureLog().kind == "future"
    assert Collection("Lectures").kind == "collection"


def test_future_log_groups_by_month():
    """Le Future Log range les entrées par mois et les affiche ainsi."""
    future = FutureLog()
    future.add(Task("Impôts", log_date=date(2027, 5, 1)))
    future.add(Task("Vacances", log_date=date(2027, 2, 1)))
    future.add(Note("Anniversaire", log_date=date(2027, 2, 1)))
    assert future.months() == [(2027, 2), (2027, 5)]
    assert [e.name for e in future.entries_for(2027, 2)] == [
        "Vacances", "Anniversaire"]
    assert future.render() == (
        "# Future Log\n## Février 2027\n• Vacances\n– Anniversaire\n"
        "## Mai 2027\n• Impôts")


def test_future_log_capacity():
    """Avec une capacité, un mois plein refuse de nouvelles entrées."""
    future = FutureLog(max_per_month=1)
    future.add(Task("A", log_date=date(2027, 3, 1)))
    with pytest.raises(FutureLogFullError):
        future.add(Task("B", log_date=date(2027, 3, 1)))
    future.add(Task("C", log_date=date(2027, 4, 1)))  # autre mois : ok
    assert len(future) == 2


@pytest.mark.parametrize("capacity", [0, -1, "8"])
def test_future_log_invalid_capacity(capacity):
    """La capacité doit être un entier positif."""
    with pytest.raises(ValueError):
        FutureLog(capacity)


def test_collection_name_and_title():
    """Le nom d'une collection est nettoyé et sert de titre."""
    coll = Collection("  Lectures ", "livres à lire")
    assert coll.title == "Lectures"
    assert coll.description == "livres à lire"
    coll.add(Task("Clean Code"))
    assert coll.render() == "# Lectures\n• Clean Code"


@pytest.mark.parametrize("name", ["", "   ", None])
def test_collection_requires_name(name):
    """Une collection sans nom est refusée."""
    with pytest.raises(EmptyNameError):
        Collection(name)
