"""Tests du Journal pour le niveau 3 (futur, collections, index, saisie)."""

from datetime import date, time

import pytest

from bujo import (AmbiguousIdError, CollectionError, EmptyNameError,
                  EntryNotFoundError, Event, FutureLogFullError,
                  InvalidDateError, InvalidTransitionError, Journal, Note,
                  ParseError, Signifier, StorageError, Task, TaskState)


@pytest.fixture
def journal():
    """Journal vide réutilisé par les tests."""
    return Journal()


# --- Saisie rapide ---------------------------------------------------------
def test_quick_add_task_event_note(journal):
    """quick_add crée le bon type d'entrée dans le bon log."""
    day = date(2026, 12, 5)
    task = journal.quick_add("* • Rendre le projet", day, "avant minuit")
    event = journal.quick_add("○ 14:00-15:30 Réunion", day)
    note = journal.quick_add("! - Idée", day)
    assert isinstance(task, Task) and task.signifier is Signifier.PRIORITY
    assert task.description == "avant minuit"
    assert isinstance(event, Event) and event.end_time == time(15, 30)
    assert isinstance(note, Note) and note.signifier is Signifier.IDEA
    assert len(journal.daily_log(day)) == 3


def test_quick_add_event_defaults_to_today(journal):
    """Sans date, l'événement est rangé aujourd'hui."""
    event = journal.quick_add("○ Rendez-vous")
    assert event.log_date == date.today()


def test_quick_add_into_collection(journal):
    """On peut ranger une tâche ou une note dans une collection."""
    journal.create_collection("Lectures")
    task = journal.quick_add("• Clean Code", collection="Lectures")
    journal.quick_add("- recommandé par le prof", collection="Lectures")
    assert task.id in journal.collection("Lectures")
    assert len(journal.collection("Lectures")) == 2


def test_quick_add_event_into_collection_is_refused(journal):
    """Un événement appartient toujours à un jour."""
    journal.create_collection("Projet")
    with pytest.raises(CollectionError):
        journal.quick_add("○ Réunion", collection="Projet")


def test_quick_add_bad_line(journal):
    """Une ligne vide lève ParseError."""
    with pytest.raises(ParseError):
        journal.quick_add("  ")


def test_add_task_with_deadline_and_event_with_slot(journal):
    """Les nouveaux paramètres sont transmis aux entrées."""
    task = journal.add_task("Rendu", deadline=date(2026, 12, 15))
    event = journal.add_event("Cours", date(2026, 12, 7), time(8),
                              end_time=time(10))
    assert task.deadline == date(2026, 12, 15)
    assert event.render() == "○ 08:00-10:00 Cours"


# --- Recherche par identifiant ou par nom ----------------------------------
def test_find_by_prefix(journal):
    """Un début d'identifiant suffit s'il est unique."""
    task = journal.add_task("A")
    assert journal.find(task.id[:6]) is task
    assert journal.find(task.id.upper()) is task


def test_find_unknown_or_empty_prefix(journal):
    """Un préfixe inconnu ou vide lève EntryNotFoundError."""
    journal.add_task("A")
    with pytest.raises(EntryNotFoundError, match="Aucune entrée"):
        journal.find("zzzz")
    with pytest.raises(EntryNotFoundError):
        journal.find("")


def test_find_ambiguous_prefix(journal):
    """Un préfixe partagé par plusieurs entrées est ambigu."""
    for _ in range(40):  # 40 entrées : au moins deux partagent le 1er car.
        journal.add_note("x")
    first_chars = [e.id[0] for e in journal.entries()]
    shared = next(c for c in first_chars if first_chars.count(c) > 1)
    with pytest.raises(AmbiguousIdError):
        journal.find(shared)


def test_find_by_name_returns_all_homonyms(journal):
    """Deux entrées peuvent avoir le même nom : on les retourne toutes."""
    a = journal.add_task("Lire", day=date(2026, 12, 1))
    b = journal.add_task("lire", day=date(2026, 12, 2))
    journal.add_task("Écrire")
    assert {e.id for e in journal.find_by_name(" LIRE ")} == {a.id, b.id}


def test_page_of(journal):
    """page_of indique où se trouve une entrée."""
    task = journal.add_task("A", day=date(2026, 12, 1))
    assert journal.page_of(task.id).title == "01/12/2026"
    with pytest.raises(EntryNotFoundError):
        journal.page_of("inconnu")


def test_cancel_task(journal):
    """cancel_task abandonne la tâche."""
    task = journal.add_task("A")
    journal.cancel_task(task.id)
    assert task.state is TaskState.CANCELLED


def test_len_and_entries(journal):
    """len() compte toutes les entrées, toutes pages confondues."""
    journal.add_task("A")
    journal.create_collection("C")
    journal.add_note("B", collection="C")
    assert len(journal) == 2
    assert {e.name for e in journal.entries()} == {"A", "B"}


# --- Future Log ------------------------------------------------------------
def test_schedule_task(journal):
    """Planifier crée une copie dans le Future Log au mois visé."""
    task = journal.add_task("Impôts", day=date(2026, 12, 5),
                            signifier=Signifier.PRIORITY)
    planned = journal.schedule_task(task.id, 2027, 5)
    assert task.state is TaskState.SCHEDULED
    assert task.symbol == "<"
    assert planned.state is TaskState.TODO
    assert planned.origin_id == task.id
    assert planned.log_date == date(2027, 5, 1)
    assert planned.signifier is Signifier.PRIORITY
    assert planned.id in journal.future_log
    assert planned not in journal.pending_tasks()


@pytest.mark.parametrize("year, month", [(2026, 12), (2026, 11), (2026, 13)])
def test_schedule_task_needs_a_later_valid_month(journal, year, month):
    """On ne planifie que vers un mois valide, après celui de la tâche."""
    task = journal.add_task("A", day=date(2026, 12, 5))
    with pytest.raises(InvalidDateError):
        journal.schedule_task(task.id, year, month)
    assert task.state is TaskState.TODO


def test_schedule_done_task_is_refused(journal):
    """Une tâche terminée ne peut pas être planifiée."""
    task = journal.add_task("A", day=date(2026, 12, 5))
    journal.complete_task(task.id)
    with pytest.raises(InvalidTransitionError):
        journal.schedule_task(task.id, 2027, 1)
    assert len(journal.future_log) == 0


def test_schedule_into_full_month_keeps_task_intact():
    """Si le mois est plein, la tâche d'origine ne change pas d'état."""
    journal = Journal(future_capacity=1)
    first = journal.add_task("A", day=date(2026, 12, 5))
    second = journal.add_task("B", day=date(2026, 12, 5))
    journal.schedule_task(first.id, 2027, 1)
    with pytest.raises(FutureLogFullError):
        journal.schedule_task(second.id, 2027, 1)
    assert second.state is TaskState.TODO


def test_add_future_task(journal):
    """On peut écrire directement dans le Future Log, pour un mois à venir."""
    task = journal.add_future_task("Vacances", 2027, 7, "réserver",
                                   today=date(2026, 12, 5))
    assert task.id in journal.future_log
    assert task.log_date == date(2027, 7, 1)
    with pytest.raises(InvalidDateError):
        journal.add_future_task("Trop tard", 2026, 12,
                                today=date(2026, 12, 5))


def test_open_month_copies_future_tasks(journal):
    """En début de mois, les tâches prévues arrivent dans le Monthly Log."""
    journal.add_future_task("Vacances", 2027, 7, today=date(2026, 12, 5))
    journal.add_future_task("Autre mois", 2027, 8, today=date(2026, 12, 5))
    new = journal.open_month(2027, 7)
    assert [t.name for t in new] == ["Vacances"]
    assert new[0].id in journal.monthly_log(2027, 7)
    future_copy = journal.get_task(new[0].origin_id)
    assert future_copy.state is TaskState.MIGRATED
    assert journal.open_month(2027, 7) == []  # déjà fait : rien de plus


def test_migration_keeps_deadline(journal):
    """La date limite suit la tâche quand elle est migrée."""
    task = journal.add_task("Rendu", day=date(2026, 12, 5),
                            deadline=date(2026, 12, 15))
    new = journal.migrate_task(task.id, date(2026, 12, 6))
    assert new.deadline == date(2026, 12, 15)


# --- Collections et index --------------------------------------------------
def test_collections_lifecycle(journal):
    """Créer, lire, supprimer une collection (et ses entrées)."""
    coll = journal.create_collection("Courses", "pour samedi")
    task = journal.add_task("Pain", collection="Courses")
    assert journal.collections["Courses"] is coll
    assert journal.pending_tasks() == []
    assert journal.pending_tasks(include_collections=True) == [task]
    journal.delete_collection("Courses")
    assert "Courses" not in journal.collections
    with pytest.raises(EntryNotFoundError):
        journal.get_entry(task.id)


def test_collection_errors(journal):
    """Doublon, collection inconnue ou nom vide sont refusés."""
    journal.create_collection("Courses")
    with pytest.raises(CollectionError):
        journal.create_collection(" Courses ")
    with pytest.raises(CollectionError):
        journal.collection("Inconnue")
    with pytest.raises(CollectionError):
        journal.add_task("Pain", collection="Inconnue")
    with pytest.raises(EmptyNameError):
        journal.create_collection("")


def test_index_lists_non_empty_pages(journal):
    """L'index liste les pages utiles et ignore les jours vides."""
    journal.add_task("A", day=date(2026, 12, 5))
    journal.daily_log(date(2026, 12, 6))  # consulté mais vide
    journal.add_future_task("F", 2027, 1, today=date(2026, 12, 5))
    journal.create_collection("Vide")
    journal.migrate_month(2026, 12)
    kinds = [(i.kind, i.title, i.count) for i in journal.index()]
    assert kinds == [
        ("future", "Future Log", 1),
        ("monthly", "01/2027", 1),
        ("daily", "05/12/2026", 1),
        ("collection", "Vide", 0),
    ]
    text = journal.render_index()
    assert text.startswith("# Index")
    assert "Collection Vide" in text


def test_month_view(journal):
    """La vue du mois montre le calendrier et les tâches du mois."""
    journal.add_event("Partiel", date(2026, 12, 10), time(9))
    task = journal.add_task("Réviser", day=date(2026, 12, 9))
    journal.add_task("Hors mois", day=date(2027, 1, 2))
    view = journal.month_view(2026, 12, show_ids=True)
    assert "10 J  ○ 09:00 Partiel" in view
    assert f"[{task.id[:8]}] • Réviser" in view
    assert "Hors mois" not in view
    assert (2026, 12) not in journal.monthly_logs  # aucune page créée


def test_read_only_views(journal):
    """Les vues exposées ne permettent pas de modifier le journal."""
    with pytest.raises(TypeError):
        journal.daily_logs[date(2026, 1, 1)] = None
    with pytest.raises(TypeError):
        journal.collections["x"] = None


# --- to_dict / from_dict ----------------------------------------------------
def _sample_journal() -> Journal:
    """Construit un journal qui utilise toutes les pages."""
    journal = Journal(future_capacity=8)
    task = journal.add_task("A", "desc", date(2026, 12, 5),
                            Signifier.PRIORITY, deadline=date(2026, 12, 9))
    journal.add_event("E", date(2026, 12, 5), time(9), end_time=time(10))
    journal.migrate_task(task.id, date(2026, 12, 6))
    journal.migrate_month(2026, 12)
    journal.add_future_task("F", 2027, 3, today=date(2026, 12, 5))
    journal.create_collection("Lectures", "livres")
    journal.add_note("Clean Code", collection="Lectures")
    return journal


def test_journal_roundtrip():
    """Un journal rechargé est identique à l'original."""
    original = _sample_journal()
    copy = Journal.from_dict(original.to_dict())
    assert copy.to_dict() == original.to_dict()
    assert len(copy) == len(original)
    assert copy.future_log.max_per_month == 8
    assert copy.collection("Lectures").description == "livres"


def test_to_dict_skips_empty_pages(journal):
    """Les pages vides ne sont pas sauvegardées."""
    journal.daily_log(date(2026, 12, 1))
    journal.monthly_log(2026, 12)
    data = journal.to_dict()
    assert data["daily_logs"] == {} and data["monthly_logs"] == {}


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(format="autre"),
    lambda d: d.update(version=99),
    lambda d: d.update(daily_logs={"pas-une-date": []}),
    lambda d: d.update(monthly_logs={"2026-13": []}),
    lambda d: d.update(monthly_logs={"2026": []}),
    lambda d: d.update(daily_logs={"2026-12-05": "pas une liste"}),
    lambda d: d.update(collections=[{"name": "A"}, {"name": "A"}]),
    lambda d: d.update(collections=[{"description": "sans nom"}]),
    lambda d: d.update(future_capacity="beaucoup"),
    lambda d: d["daily_logs"]["2026-12-05"].append(
        dict(d["daily_logs"]["2026-12-05"][0])),  # id en double
    lambda d: d.update(future_capacity=1, future_log=d["future_log"] + [
        dict(d["future_log"][0], id="f" * 32)]),  # mois plein
])
def test_from_dict_rejects_corrupted_data(mutate):
    """Un journal corrompu lève StorageError avec un message clair."""
    data = _sample_journal().to_dict()
    mutate(data)
    with pytest.raises(StorageError):
        Journal.from_dict(data)


def test_from_dict_rejects_non_dict():
    """Une donnée qui n'est pas un objet est refusée."""
    with pytest.raises(StorageError):
        Journal.from_dict([1, 2, 3])
