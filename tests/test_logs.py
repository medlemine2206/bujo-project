"""Tests des logs (DailyLog, MonthlyLog)."""

from datetime import date

import pytest

from bujo import EntryNotFoundError, InvalidDateError, Note, Task
from bujo.logs import DailyLog, MonthlyLog


@pytest.fixture
def log():
    """Daily Log du 23/11/2026 avec une tâche et une note."""
    daily = DailyLog(date(2026, 11, 23))
    daily.add(Task("Lire"))
    daily.add(Note("Il pleut"))
    return daily


def test_daily_title():
    """Le titre d'un Daily Log est la date au format jj/mm/aaaa."""
    assert DailyLog(date(2026, 11, 3)).title == "03/11/2026"


def test_monthly_title():
    """Le titre d'un Monthly Log est mm/aaaa."""
    assert MonthlyLog(2026, 1).title == "01/2026"


@pytest.mark.parametrize("month", [0, 13, -1])
def test_monthly_invalid_month(month):
    """Un mois hors 1..12 est refusé."""
    with pytest.raises(InvalidDateError):
        MonthlyLog(2026, month)


def test_len_iter_contains(log):
    """Le log se comporte comme un conteneur."""
    entries = list(log)
    assert len(log) == 2
    assert entries[0].id in log
    assert "inexistant" not in log


def test_get_and_remove(log):
    """get retrouve une entrée, remove la retire."""
    task = next(iter(log))
    assert log.get(task.id) is task
    assert log.remove(task.id) is task
    assert task.id not in log


def test_get_unknown_raises(log):
    """get sur un id inconnu lève EntryNotFoundError."""
    with pytest.raises(EntryNotFoundError):
        log.get("inexistant")


def test_remove_unknown_raises(log):
    """remove sur un id inconnu lève EntryNotFoundError."""
    with pytest.raises(EntryNotFoundError):
        log.remove("inexistant")


def test_pending_tasks_ignores_notes_and_done(log):
    """Seules les tâches TODO sont en cours."""
    done = Task("Fini")
    done.complete()
    log.add(done)
    assert [t.name for t in log.pending_tasks()] == ["Lire"]


def test_render(log):
    """render affiche un titre puis une ligne par entrée."""
    assert log.render() == "# 23/11/2026\n• Lire\n– Il pleut"
