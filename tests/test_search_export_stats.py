"""Tests de la recherche, de l'export Markdown et des statistiques."""

from datetime import date, time

import pytest

from bujo import InvalidDateError, Journal, Signifier, TaskState
from bujo.export import (journal_to_markdown, log_to_markdown,
                         month_to_markdown, write_markdown)
from bujo.search import normalize, overdue_tasks, search
from bujo.stats import (chronic_tasks, migration_chain, migration_count,
                        render_summary, summary)


@pytest.fixture
def journal():
    """Journal de démonstration sur décembre 2026."""
    j = Journal()
    j.add_task("Rendre le projet", "dépôt GitHub", date(2026, 12, 5),
               Signifier.PRIORITY, deadline=date(2026, 12, 15))
    done = j.add_task("Lire le cours", day=date(2026, 12, 6))
    j.complete_task(done.id)
    j.add_event("Réunion binôme", date(2026, 12, 6), time(14))
    j.add_note("Idée : statistiques", day=date(2026, 12, 7),
               signifier=Signifier.IDEA)
    j.create_collection("Lectures")
    j.add_task("Clean Code", collection="Lectures")
    return j


# --- Recherche -------------------------------------------------------------
def test_normalize_removes_accents_and_case():
    """normalize permet de chercher sans accents."""
    assert normalize("Événement Été") == "evenement ete"


def test_search_without_criteria_returns_everything_sorted(journal):
    """Sans critère, tout est retourné, trié par date de log."""
    results = search(journal)
    assert len(results) == 5
    assert results == sorted(results, key=lambda e: e.log_date)


@pytest.mark.parametrize("criteria, names", [
    ({"kind": "event"}, ["Réunion binôme"]),
    ({"kind": "note"}, ["Idée : statistiques"]),
    ({"state": "done"}, ["Lire le cours"]),
    ({"state": TaskState.DONE}, ["Lire le cours"]),
    ({"signifier": "*"}, ["Rendre le projet"]),
    ({"signifier": "IDEA"}, ["Idée : statistiques"]),
    ({"keyword": "REUNION"}, ["Réunion binôme"]),
    ({"keyword": "github"}, ["Rendre le projet"]),  # dans la description
    ({"start": date(2026, 12, 6), "end": date(2026, 12, 6)},
     ["Lire le cours", "Réunion binôme"]),
    ({"kind": "task", "state": "todo", "signifier": "*",
      "end": date(2026, 12, 31)}, ["Rendre le projet"]),
    ({"collection": "Lectures"}, ["Clean Code"]),
    ({"keyword": "introuvable"}, []),
])
def test_search_criteria(journal, criteria, names):
    """Chaque critère filtre, et ils se combinent."""
    found = [e.name for e in search(journal, **criteria)]
    assert sorted(found) == sorted(names)


@pytest.mark.parametrize("criteria", [
    {"kind": "rendez-vous"}, {"state": "fini"}, {"signifier": "?"},
])
def test_search_invalid_criteria(journal, criteria):
    """Une valeur de critère inconnue lève ValueError."""
    with pytest.raises(ValueError):
        search(journal, **criteria)


def test_search_invalid_period(journal):
    """Une période à l'envers est refusée."""
    with pytest.raises(InvalidDateError):
        search(journal, start=date(2026, 12, 31), end=date(2026, 12, 1))


def test_overdue_tasks(journal):
    """Seules les tâches à faire après leur date limite sont en retard."""
    assert overdue_tasks(journal, date(2026, 12, 15)) == []
    assert [t.name for t in overdue_tasks(journal, date(2026, 12, 16))] == [
        "Rendre le projet"]


# --- Export Markdown -------------------------------------------------------
def test_log_to_markdown(journal):
    """Un Daily Log devient une liste Markdown, signifiant échappé."""
    text = log_to_markdown(journal.daily_log(date(2026, 12, 5)))
    assert text == ("## 05/12/2026\n\n"
                    "- \\* • Rendre le projet (avant le 15/12/2026)\n"
                    "  - *dépôt GitHub*\n")


def test_empty_log_to_markdown(journal):
    """Une page vide est signalée."""
    assert "*(page vide)*" in log_to_markdown(journal.daily_log(
        date(2026, 1, 1)))


def test_future_log_to_markdown(journal):
    """Le Future Log est exporté mois par mois."""
    journal.add_future_task("Vacances", 2027, 7, today=date(2026, 12, 5))
    text = log_to_markdown(journal.future_log)
    assert "### Juillet 2027" in text and "- • Vacances" in text


def test_month_to_markdown(journal):
    """L'export d'un mois contient le Monthly Log et les jours du mois."""
    journal.add_task("Ailleurs", day=date(2027, 1, 3))
    journal.migrate_month(2026, 12)
    text = month_to_markdown(journal, 2026, 12)
    assert text.startswith("# Décembre 2026")
    for title in ("## 05/12/2026", "## 06/12/2026", "## 07/12/2026"):
        assert title in text
    assert "Ailleurs" not in text
    assert "## 01/2027" not in text
    assert "## 01/2027" in month_to_markdown(journal, 2027, 1)


def test_journal_to_markdown_and_write(tmp_path, journal):
    """L'export complet contient l'index et s'écrit dans un fichier."""
    text = journal_to_markdown(journal)
    assert "# Index" in text and "## Lectures" in text
    path = write_markdown(text, tmp_path / "out" / "journal.md")
    assert path.read_text(encoding="utf-8") == text


# --- Statistiques -----------------------------------------------------------
def test_migration_chain_and_count(journal):
    """On remonte l'historique d'une tâche migrée plusieurs fois."""
    task = journal.find_by_name("Rendre le projet")[0]
    second = journal.migrate_task(task.id, date(2026, 12, 6))
    third = journal.migrate_task(second.id, date(2026, 12, 7))
    planned = journal.schedule_task(third.id, 2027, 1)
    chain = migration_chain(journal, planned.id)
    assert [t.id for t in chain] == [task.id, second.id, third.id,
                                     planned.id]
    assert migration_count(journal, planned.id) == 3
    assert migration_count(journal, task.id) == 0


def test_migration_chain_stops_on_deleted_task(journal):
    """Si un ancêtre a été supprimé, l'historique s'arrête là."""
    task = journal.find_by_name("Rendre le projet")[0]
    new = journal.migrate_task(task.id, date(2026, 12, 6))
    journal.delete_entry(task.id)
    assert migration_count(journal, new.id) == 0


def test_chronic_tasks(journal):
    """Une tâche reportée 3 fois est signalée."""
    task = journal.find_by_name("Rendre le projet")[0]
    for day in (6, 7, 8):
        task = journal.migrate_task(task.id, date(2026, 12, day))
    assert chronic_tasks(journal) == [task]
    assert chronic_tasks(journal, threshold=4) == []


def test_summary_and_render(journal):
    """Le bilan compte les entrées par type et par état."""
    stats = summary(journal)
    assert stats.tasks_by_state["todo"] == 1
    assert stats.tasks_by_state["done"] == 1
    assert (stats.events, stats.notes, stats.total_tasks) == (1, 1, 2)
    assert stats.completion_rate == 0.5
    text = render_summary(stats, "Décembre")
    assert text.startswith("# Décembre") and "Taux de réussite : 50%" in text


def test_summary_period_and_empty(journal):
    """Le bilan se restreint à une période ; sans tâche, pas de taux."""
    stats = summary(journal, date(2026, 12, 7), date(2026, 12, 7))
    assert stats.total_tasks == 0 and stats.notes == 1
    assert stats.completion_rate is None
    assert "Taux de réussite : —" in render_summary(stats)
    assert summary(journal, end=date(2026, 12, 5)).total_tasks == 1
