"""Tests de la classe Journal."""

from datetime import date

import pytest

from bujo import (EntryNotFoundError, InvalidDateError,
                  InvalidTransitionError, Journal, Signifier, TaskState)


@pytest.fixture
def journal():
    """Journal vide réutilisé par les tests."""
    return Journal()


def test_add_task_goes_to_today(journal):
    """Une tâche sans date va dans le log du jour."""
    task = journal.add_task("Courses")
    assert task.id in journal.daily_log()


def test_complete_task(journal):
    """complete_task termine la tâche et la retire des tâches en cours."""
    task = journal.add_task("Courses")
    journal.complete_task(task.id)
    assert task.state is TaskState.DONE
    assert journal.pending_tasks() == []


def test_delete_entry(journal):
    """Une entrée supprimée n'est plus trouvable."""
    task = journal.add_task("Courses")
    journal.delete_entry(task.id)
    with pytest.raises(EntryNotFoundError):
        journal.get_entry(task.id)


def test_delete_unknown_raises(journal):
    """Supprimer un id inconnu lève EntryNotFoundError."""
    with pytest.raises(EntryNotFoundError):
        journal.delete_entry("inexistant")


def test_cannot_complete_a_note(journal):
    """On ne peut pas terminer une note."""
    note = journal.add_note("Il pleut")
    with pytest.raises(InvalidTransitionError):
        journal.complete_task(note.id)


def test_event_goes_to_its_day(journal):
    """Un événement est rangé dans le log de sa date."""
    day = date(2026, 12, 16)
    ev = journal.add_event("Rendu projet", day)
    assert ev.id in journal.daily_log(day)


def test_event_with_signifier(journal):
    """Un événement peut porter un signifiant."""
    ev = journal.add_event("Partiel", date(2026, 12, 10),
                           signifier=Signifier.PRIORITY)
    assert ev.render() == "* ○ Partiel"


def test_monthly_log_is_cached(journal):
    """monthly_log renvoie toujours le même objet pour un mois donné."""
    assert journal.monthly_log(2026, 12) is journal.monthly_log(2026, 12)


# --- Migration (niveau 2) -------------------------------------------------
def test_migrate_task(journal):
    """La migration crée une nouvelle tâche liée à l'ancienne."""
    old = journal.add_task("Lire", day=date(2026, 11, 23))
    new = journal.migrate_task(old.id, date(2026, 11, 24))
    assert old.state is TaskState.MIGRATED
    assert new.state is TaskState.TODO
    assert new.origin_id == old.id
    assert new.id != old.id


def test_migrate_task_moves_to_target_log(journal):
    """La nouvelle tâche est dans le log cible, l'ancienne reste barrée >."""
    old = journal.add_task("Lire", "chap. 3", day=date(2026, 11, 23),
                           signifier=Signifier.PRIORITY)
    new = journal.migrate_task(old.id, date(2026, 11, 24))
    assert new.id in journal.daily_log(date(2026, 11, 24))
    assert old.id in journal.daily_log(date(2026, 11, 23))
    assert old.render() == "* > Lire"
    assert (new.name, new.description, new.signifier) == (
        "Lire", "chap. 3", Signifier.PRIORITY)
    assert new.log_date == date(2026, 11, 24)
    assert journal.get_entry(new.id) is new


def test_migrated_task_is_no_longer_pending(journal):
    """Seule la nouvelle copie reste dans les tâches en cours."""
    old = journal.add_task("Lire", day=date(2026, 11, 23))
    new = journal.migrate_task(old.id, date(2026, 11, 24))
    assert journal.pending_tasks() == [new]


@pytest.mark.parametrize("target", [date(2026, 11, 23), date(2026, 11, 1)])
def test_migrate_task_to_past_or_same_day_raises(journal, target):
    """On ne migre que vers une date future ; la tâche reste TODO."""
    task = journal.add_task("Lire", day=date(2026, 11, 23))
    with pytest.raises(InvalidDateError):
        journal.migrate_task(task.id, target)
    assert task.state is TaskState.TODO


@pytest.mark.parametrize("action", ["complete", "cancel", "schedule",
                                    "mark_migrated"])
def test_migrate_non_todo_task_raises(journal, action):
    """Une tâche qui n'est plus TODO ne peut pas être migrée."""
    task = journal.add_task("Lire", day=date(2026, 11, 23))
    getattr(task, action)()
    with pytest.raises(InvalidTransitionError):
        journal.migrate_task(task.id, date(2026, 11, 24))
    assert len(journal.daily_log(date(2026, 11, 24))) == 0


def test_migrate_note_raises(journal):
    """Migrer une note est une transition interdite."""
    note = journal.add_note("Il pleut", day=date(2026, 11, 23))
    with pytest.raises(InvalidTransitionError):
        journal.migrate_task(note.id, date(2026, 11, 24))


def test_migrate_event_raises(journal):
    """Migrer un événement est une transition interdite."""
    ev = journal.add_event("Partiel", date(2026, 11, 23))
    with pytest.raises(InvalidTransitionError):
        journal.migrate_task(ev.id, date(2026, 11, 24))


def test_migrate_unknown_raises(journal):
    """Migrer un id inconnu lève EntryNotFoundError."""
    with pytest.raises(EntryNotFoundError):
        journal.migrate_task("inexistant", date(2026, 11, 24))


def test_migrate_day(journal):
    """migrate_day ne migre que les tâches TODO du jour."""
    src, dst = date(2026, 11, 23), date(2026, 11, 24)
    a = journal.add_task("A", day=src)
    b = journal.add_task("B", day=src)
    done = journal.add_task("C", day=src)
    journal.complete_task(done.id)
    note = journal.add_note("Note", day=src)

    new = journal.migrate_day(src, dst)

    assert [t.name for t in new] == ["A", "B"]
    assert {t.origin_id for t in new} == {a.id, b.id}
    assert done.state is TaskState.DONE
    assert note.id in journal.daily_log(src)
    assert note.id not in journal.daily_log(dst)
    assert len(journal.daily_log(dst)) == 2


def test_migrate_day_with_nothing_to_migrate(journal):
    """Un jour sans tâche TODO renvoie une liste vide."""
    assert journal.migrate_day(date(2026, 11, 23),
                               date(2026, 11, 24)) == []


def test_migrate_day_to_past_raises(journal):
    """migrate_day refuse une date cible antérieure ou égale."""
    with pytest.raises(InvalidDateError):
        journal.migrate_day(date(2026, 11, 23), date(2026, 11, 23))


def test_migrate_month(journal):
    """Les tâches TODO du mois partent dans le Monthly Log suivant."""
    a = journal.add_task("A", day=date(2026, 11, 3))
    journal.add_task("B", day=date(2026, 11, 28))
    other_month = journal.add_task("C", day=date(2026, 10, 30))

    new = journal.migrate_month(2026, 11)

    assert {t.name for t in new} == {"A", "B"}
    assert all(t.id in journal.monthly_log(2026, 12) for t in new)
    assert all(t.log_date == date(2026, 12, 1) for t in new)
    assert a.state is TaskState.MIGRATED
    assert other_month.state is TaskState.TODO


def test_migrate_month_december_goes_to_january(journal):
    """Décembre migre vers janvier de l'année suivante."""
    journal.add_task("Bilan", day=date(2026, 12, 31))
    new = journal.migrate_month(2026, 12)
    assert new[0].id in journal.monthly_log(2027, 1)
    assert new[0].log_date == date(2027, 1, 1)


def test_migrate_month_twice_chains(journal):
    """Une tâche migrée dans un Monthly Log peut être re-migrée."""
    journal.add_task("Lire", day=date(2026, 11, 3))
    first = journal.migrate_month(2026, 11)
    second = journal.migrate_month(2026, 12)
    assert second[0].origin_id == first[0].id
    assert first[0].state is TaskState.MIGRATED
    assert journal.pending_tasks() == second


def test_migrate_month_invalid_month_raises(journal):
    """Un mois hors 1..12 lève InvalidDateError."""
    with pytest.raises(InvalidDateError):
        journal.migrate_month(2026, 13)
