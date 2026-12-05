"""Tests de la sérialisation des entrées et des nouveaux attributs."""

from datetime import date, time

import pytest

from bujo import (Entry, Event, InvalidDateError, Note, Signifier,
                  StorageError, Task, TaskState)


def test_task_roundtrip_keeps_identity_and_state():
    """Une tâche rechargée garde son id, sa date de création et son état."""
    task = Task("Lire", "chapitre 3", date(2026, 12, 1), Signifier.PRIORITY,
                origin_id="abc", deadline=date(2026, 12, 15))
    task.complete()
    copy = Entry.from_dict(task.to_dict())
    assert isinstance(copy, Task)
    assert copy.id == task.id
    assert copy.created_at == task.created_at
    assert copy.state is TaskState.DONE
    assert copy.signifier is Signifier.PRIORITY
    assert copy.deadline == date(2026, 12, 15)
    assert copy.origin_id == "abc"
    assert copy.to_dict() == task.to_dict()


def test_event_roundtrip_with_slot():
    """Un événement rechargé garde ses heures de début et de fin."""
    ev = Event("Réunion", date(2026, 12, 5), time(14), "salle 2",
               end_time=time(15, 30))
    copy = Entry.from_dict(ev.to_dict())
    assert isinstance(copy, Event)
    assert (copy.event_time, copy.end_time) == (time(14), time(15, 30))
    assert copy.description == "salle 2"


def test_note_roundtrip():
    """Une note se recharge sans signifiant."""
    note = Note("Il pleut", log_date=date(2026, 12, 5))
    copy = Entry.from_dict(note.to_dict())
    assert isinstance(copy, Note)
    assert copy.signifier is None
    assert copy.name == "Il pleut"


@pytest.mark.parametrize("change", [
    {"type": "Inconnu"},
    {"type": None},
    {"name": ""},
    {"log_date": "pas-une-date"},
    {"signifier": "?"},
    {"state": "perdu"},
    {"id": ""},
    {"id": 42},
    {"created_at": "hier"},
])
def test_from_dict_rejects_invalid_data(change):
    """Toute donnée invalide lève StorageError (jamais un objet bancal)."""
    data = Task("A", log_date=date(2026, 12, 1)).to_dict()
    data.update(change)
    with pytest.raises(StorageError):
        Entry.from_dict(data)


def test_from_dict_missing_field():
    """Un champ obligatoire manquant lève StorageError."""
    data = Note("A").to_dict()
    del data["log_date"]
    with pytest.raises(StorageError):
        Entry.from_dict(data)


def test_from_dict_requires_a_dict():
    """Une valeur qui n'est pas un objet JSON est refusée."""
    with pytest.raises(StorageError):
        Entry.from_dict(["pas", "un", "dict"])


def test_registry_knows_the_three_types():
    """Le registre est rempli automatiquement par __init_subclass__."""
    assert {"Task", "Event", "Note"} <= set(Entry._registry)


def test_kind_property():
    """kind donne le type en minuscules."""
    assert Task("a").kind == "task"
    assert Event("b", date(2026, 1, 1)).kind == "event"
    assert Note("c").kind == "note"


def test_event_slot_render():
    """Un créneau s'affiche début-fin."""
    ev = Event("Cours", date(2026, 12, 7), time(8, 30), end_time=time(10))
    assert ev.render() == "○ 08:30-10:00 Cours"


@pytest.mark.parametrize("start, end", [
    (None, time(10)),
    (time(10), time(10)),
    (time(11), time(10)),
])
def test_event_invalid_slot(start, end):
    """Une fin sans début, ou avant le début, est refusée."""
    with pytest.raises(InvalidDateError):
        Event("Cours", date(2026, 12, 7), start, end_time=end)


def test_event_requires_a_date():
    """Un événement sans date est refusé."""
    with pytest.raises(InvalidDateError):
        Event("Cours", None)


def test_deadline_render_and_overdue():
    """La date limite s'affiche et sert à repérer les retards."""
    task = Task("Rendu", deadline=date(2026, 12, 15))
    assert task.render() == "• Rendu (avant le 15/12/2026)"
    assert not task.is_overdue(date(2026, 12, 15))
    assert task.is_overdue(date(2026, 12, 16))
    task.complete()
    assert not task.is_overdue(date(2026, 12, 16))


def test_overdue_without_deadline_and_default_today():
    """Sans date limite, une tâche n'est jamais en retard."""
    assert not Task("Libre").is_overdue()


def test_cancelled_task_with_deadline():
    """Une tâche abandonnée reste barrée, avec sa date limite."""
    task = Task("Rendu", deadline=date(2026, 12, 15))
    task.cancel()
    assert task.render() == "~~Rendu~~ (avant le 15/12/2026)"
