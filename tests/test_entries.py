"""Tests des entrées et du cycle de vie des tâches."""

from datetime import date, time

import pytest

from bujo import (EmptyNameError, Event, InvalidTransitionError, Note,
                  Signifier, Task, TaskState)


def test_task_starts_todo():
    """Une tâche neuve est à l'état TODO avec le symbole •."""
    task = Task("Réviser")
    assert task.state is TaskState.TODO
    assert task.render() == "• Réviser"


def test_ids_are_unique_even_with_same_name():
    """Deux tâches de même nom ont des id différents."""
    assert Task("A").id != Task("A").id


@pytest.mark.parametrize("bad_name", ["", "   ", None])
def test_empty_name_raises(bad_name):
    """Un nom vide est refusé."""
    with pytest.raises(EmptyNameError):
        Task(bad_name)


def test_complete():
    """complete() passe la tâche en DONE."""
    task = Task("A")
    task.complete()
    assert task.state is TaskState.DONE
    assert task.render() == "× A"


def test_cannot_complete_cancelled_task():
    """Terminer une tâche abandonnée est interdit."""
    task = Task("A")
    task.cancel()
    with pytest.raises(InvalidTransitionError):
        task.complete()


def test_cancelled_is_struck_through():
    """Une tâche abandonnée s'affiche barrée."""
    task = Task("A")
    task.cancel()
    assert task.render() == "~~A~~"


def test_signifier_prefix():
    """Le signifiant apparaît devant le symbole."""
    assert Task("A", signifier=Signifier.PRIORITY).render() == "* • A"


def test_event_and_note_symbols():
    """Événement ○ (avec heure) et note –."""
    ev = Event("Partiel", date(2026, 12, 10), time(9, 0))
    assert ev.render() == "○ 09:00 Partiel"
    assert Note("Idée").render() == "– Idée"


@pytest.mark.parametrize("action, state, symbol", [
    ("complete", TaskState.DONE, "×"),
    ("schedule", TaskState.SCHEDULED, "<"),
    ("mark_migrated", TaskState.MIGRATED, ">"),
])
def test_transitions_from_todo(action, state, symbol):
    """Chaque transition autorisée depuis TODO met le bon état/symbole."""
    task = Task("A")
    getattr(task, action)()
    assert task.state is state
    assert task.symbol == symbol


ACTIONS = ["complete", "cancel", "schedule", "mark_migrated"]


@pytest.mark.parametrize("first", ACTIONS)
@pytest.mark.parametrize("second", ACTIONS)
def test_forbidden_transitions(first, second):
    """Une tâche qui a quitté TODO ne peut plus changer d'état."""
    task = Task("A")
    getattr(task, first)()
    state_before = task.state
    with pytest.raises(InvalidTransitionError):
        getattr(task, second)()
    assert task.state is state_before


def test_cancelled_with_signifier():
    """Le signifiant reste visible devant une tâche barrée."""
    task = Task("A", signifier=Signifier.IDEA)
    task.cancel()
    assert task.render() == "! ~~A~~"


def test_name_setter_strips_and_validates():
    """Le nom est nettoyé, et un renommage vide est refusé."""
    task = Task("  A  ")
    assert task.name == "A"
    task.name = "B"
    assert task.name == "B"
    with pytest.raises(EmptyNameError):
        task.name = " "


def test_default_log_date_is_today():
    """Sans date, une entrée appartient au log du jour."""
    assert Note("x").log_date == date.today()


def test_repr_contains_type_and_name():
    """repr() aide au débogage."""
    task = Task("A")
    assert repr(task) == f"Task(id={task.id[:8]}, name='A')"


def test_task_to_dict():
    """to_dict d'une tâche contient l'état et l'origine."""
    task = Task("A", "desc", date(2026, 12, 1), Signifier.PRIORITY,
                origin_id="abc")
    data = task.to_dict()
    assert data["type"] == "Task"
    assert data["id"] == task.id
    assert data["name"] == "A"
    assert data["description"] == "desc"
    assert data["log_date"] == "2026-12-01"
    assert data["signifier"] == "*"
    assert data["state"] == "todo"
    assert data["origin_id"] == "abc"
    assert data["created_at"] == task.created_at.isoformat()


def test_event_to_dict_and_render_without_time():
    """Événement sans heure : rendu simple et event_time à None."""
    ev = Event("Rendu", date(2026, 12, 15), signifier=Signifier.PRIORITY)
    assert ev.render() == "* ○ Rendu"
    assert ev.to_dict()["event_time"] is None
    ev_time = Event("Partiel", date(2026, 12, 10), time(9, 30),
                    signifier=Signifier.IDEA)
    assert ev_time.render() == "! ○ 09:30 Partiel"
    assert ev_time.to_dict()["event_time"] == "09:30:00"


def test_note_to_dict_has_no_state():
    """Une note n'a pas d'état."""
    data = Note("x").to_dict()
    assert data["type"] == "Note"
    assert "state" not in data
