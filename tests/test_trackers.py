"""Tests des trackers : habitudes, humeur et sessions de concentration."""

from datetime import date, timedelta

import pytest

from bujo import EmptyNameError, StorageError
from bujo.trackers import (MOOD_LABELS, Mood, TrackerError, Trackers,
                           load_trackers, save_trackers, trackers_path)

D = date(2026, 12, 11)


@pytest.fixture
def trackers():
    """Trackers avec une habitude."""
    t = Trackers()
    t.add_habit("Lire")
    return t


# --- Habitudes ---
def test_add_and_remove_habit(trackers):
    """Ajouter nettoie le nom ; supprimer efface l'historique."""
    assert trackers.add_habit("  Sport ") == "Sport"
    assert list(trackers.habits) == ["Lire", "Sport"]
    trackers.remove_habit("Sport")
    assert list(trackers.habits) == ["Lire"]


@pytest.mark.parametrize("name, error", [
    ("", EmptyNameError), ("  ", EmptyNameError), (None, EmptyNameError),
    ("Lire", TrackerError), (" Lire ", TrackerError),
])
def test_add_habit_errors(trackers, name, error):
    """Nom vide ou doublon refusés."""
    with pytest.raises(error):
        trackers.add_habit(name)


def test_unknown_habit(trackers):
    """Une habitude inconnue lève TrackerError partout."""
    for call in (lambda: trackers.toggle("Yoga", D),
                 lambda: trackers.is_done("Yoga", D),
                 lambda: trackers.remove_habit("Yoga"),
                 lambda: trackers.streak("Yoga", D)):
        with pytest.raises(TrackerError):
            call()


def test_toggle(trackers):
    """Cocher puis décocher."""
    assert trackers.toggle("Lire", D) is True
    assert trackers.is_done("Lire", D)
    assert trackers.toggle("Lire", D) is False
    assert not trackers.is_done("Lire", D)


def test_streak(trackers):
    """La série compte les jours consécutifs jusqu'à aujourd'hui."""
    for i in (1, 2, 3, 5):
        trackers.toggle("Lire", D - timedelta(days=i))
    assert trackers.streak("Lire", D) == 3  # aujourd'hui pas encore coché
    trackers.toggle("Lire", D)
    assert trackers.streak("Lire", D) == 4
    assert trackers.streak("Lire", D + timedelta(days=5)) == 0
    assert trackers.streak("Lire") >= 0  # date du jour par défaut


def test_rate(trackers):
    """Le taux est la part de jours cochés sur la période."""
    trackers.toggle("Lire", D)
    trackers.toggle("Lire", D + timedelta(days=1))
    assert trackers.rate("Lire", D, D + timedelta(days=3)) == 0.5
    assert trackers.rate("Lire", D, D - timedelta(days=1)) == 0.0


# --- Humeur ---
def test_moods():
    """Enregistrer, remplacer, effacer et lister les humeurs."""
    t = Trackers()
    mood = t.set_mood(D, 4, "  bonne journée ")
    assert mood == Mood(4, "bonne journée") and mood.label == "Bien"
    t.set_mood(D, 5)
    t.set_mood(D - timedelta(days=2), 2)
    t.set_mood(D + timedelta(days=9), 3)
    series = t.mood_series(D - timedelta(days=7), D)
    assert [(d, m.score) for d, m in series] == [
        (D - timedelta(days=2), 2), (D, 5)]
    t.clear_mood(D)
    t.clear_mood(D)  # pas d'erreur
    assert D not in t.moods
    assert set(MOOD_LABELS) == {1, 2, 3, 4, 5}


@pytest.mark.parametrize("score", [0, 6, 3.5, "4", True, None])
def test_invalid_mood(score):
    """La note doit être un entier de 1 à 5."""
    with pytest.raises(ValueError):
        Trackers().set_mood(D, score)


# --- Concentration ---
def test_focus_sessions():
    """Les sessions s'additionnent par jour."""
    t = Trackers()
    t.add_focus(D, 25, " Probas ")
    t.add_focus(D, 50)
    t.add_focus(D - timedelta(days=1), 25)
    assert [s.label for s in t.focus_on(D)] == ["Probas", ""]
    assert t.focus_minutes(D) == 75
    assert t.focus_minutes(D + timedelta(days=1)) == 0


@pytest.mark.parametrize("minutes", [0, -5, 2.5, True])
def test_invalid_focus(minutes):
    """La durée doit être un entier positif."""
    with pytest.raises(ValueError):
        Trackers().add_focus(D, minutes)


# --- Sauvegarde ---
def test_roundtrip_and_files(tmp_path, trackers):
    """Sauvegarder puis recharger redonne les mêmes trackers."""
    trackers.toggle("Lire", D)
    trackers.set_mood(D, 3, "ok")
    trackers.add_focus(D, 25, "Python")
    path = trackers_path(tmp_path / "journal.json")
    assert path.name == "trackers.json"
    assert load_trackers(path) == Trackers()  # pas encore de fichier
    save_trackers(trackers, path)
    assert load_trackers(path) == trackers


@pytest.mark.parametrize("data", [
    [], {"format": "autre"},
    {"format": "bujo-trackers", "habits": {"": []}},
    {"format": "bujo-trackers", "habits": {"A": ["hier"]}},
    {"format": "bujo-trackers", "habits": {"A": [], " A": []}},
    {"format": "bujo-trackers", "moods": {"2026-12-11": {"score": 9}}},
    {"format": "bujo-trackers", "moods": {"2026-12-11": {}}},
    {"format": "bujo-trackers", "focus": [{"day": "2026-12-11"}]},
    {"format": "bujo-trackers", "focus": [{"day": "x", "minutes": 5}]},
    {"format": "bujo-trackers", "habits": []},
])
def test_invalid_data(data):
    """Des données invalides lèvent StorageError."""
    with pytest.raises(StorageError):
        Trackers.from_dict(data)
