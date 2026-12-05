"""Tests des profils d'utilisateur et des modèles d'entrées."""

from datetime import date, time

import pytest

from bujo import EmptyNameError, Event, Journal, Note, Signifier, StorageError
from bujo.profile import (GOALS, PROFILE_KINDS, UserProfile, load_profile,
                          profile_path, save_profile)
from bujo.templates import FIELDS, TEMPLATES

TODAY = date(2026, 12, 5)


@pytest.fixture
def journal():
    """Journal vide."""
    return Journal()


# --- Modèles ---
def test_every_template_is_well_formed():
    """Chaque modèle a des champs connus et des obligatoires inclus."""
    for key, template in TEMPLATES.items():
        assert template.key == key
        assert set(template.fields) <= set(FIELDS)
        assert set(template.required) <= set(template.fields)
        assert all(template.label_of(f) for f in template.fields)


def test_every_profile_template_exists():
    """Les profils ne citent que des modèles existants."""
    for kind in PROFILE_KINDS.values():
        assert set(kind.templates) <= set(TEMPLATES)


def test_template_validation(journal):
    """Champ inconnu ou obligatoire vide : ValueError, rien n'est créé."""
    with pytest.raises(ValueError, match="inconnu"):
        TEMPLATES["homework"].apply(journal, subject="Maths", color="bleu")
    with pytest.raises(ValueError, match="Date limite"):
        TEMPLATES["homework"].apply(journal, subject="  Maths ")
    with pytest.raises(ValueError, match="Matière"):
        TEMPLATES["homework"].apply(journal, subject="  ",
                                    deadline=TODAY)
    assert len(journal) == 0


def test_revision_task_or_slot(journal):
    """Sans heure : une tâche ; avec heure : un créneau."""
    task, = TEMPLATES["revision"].apply(journal, today=TODAY,
                                        subject="Probabilités")
    assert task.render() == "• Réviser Probabilités"
    assert task.log_date == TODAY
    slot, = TEMPLATES["revision"].apply(
        journal, today=TODAY, subject="Maths", day=date(2026, 12, 6),
        start=time(14), end=time(16))
    assert isinstance(slot, Event)
    assert slot.render() == "○ 14:00-16:00 Révision : Maths"


def test_exam_prep(journal):
    """Préparer un examen : collection d'étapes + événement de l'examen."""
    entries = TEMPLATES["exam_prep"].apply(
        journal, today=TODAY, subject="Probabilités",
        deadline=date(2026, 12, 18))
    coll = journal.collection("Examen — Probabilités")
    assert len(coll) == 4
    assert all(t.deadline == date(2026, 12, 17) for t in coll)
    exam = entries[-1]
    assert isinstance(exam, Event) and exam.signifier is Signifier.PRIORITY
    assert exam.id in journal.daily_log(date(2026, 12, 18))
    TEMPLATES["exam_prep"].apply(journal, today=TODAY,
                                 subject="Probabilités",
                                 deadline=date(2026, 12, 18))
    assert len(coll) == 8  # même collection réutilisée


def test_deadline_today_never_goes_to_the_past(journal):
    """La « veille » n'est jamais avant aujourd'hui."""
    _, review = TEMPLATES["project"].apply(journal, today=TODAY,
                                           subject="BuJo", deadline=TODAY)
    assert review.deadline == TODAY


@pytest.mark.parametrize("key, values, first", [
    ("project", {"subject": "le projet BuJo", "deadline": TODAY},
     "* • Rendre le projet BuJo (avant le 05/12/2026)"),
    ("homework", {"subject": "Analyse", "deadline": TODAY},
     "• Faire le TD de Analyse (avant le 05/12/2026)"),
    ("lecture", {"subject": "Mémoire", "start": time(8)},
     "○ 08:00 Cours : Mémoire"),
    ("prepare_class", {"subject": "Python", "group": "ING1"},
     "* • Préparer le cours de Python (ING1)"),
    ("teaching", {"subject": "Python", "group": "ING1", "start": time(10),
                  "end": time(12)}, "○ 10:00-12:00 Python (ING1)"),
    ("grading", {"subject": "Python"}, "• Corriger les copies de Python"),
    ("exam_subject", {"subject": "Python", "group": "ING2"},
     "* • Rédiger le sujet d'examen de Python (ING2)"),
    ("admin_deadline", {"subject": "Envoyer les notes", "deadline": TODAY},
     "* • Envoyer les notes (avant le 05/12/2026)"),
    ("appointment", {"subject": "banque"}, "○ Rendez-vous : banque"),
    ("deliverable", {"subject": "la maquette", "deadline": TODAY},
     "* • Livrer la maquette (avant le 05/12/2026)"),
    ("sport", {}, "○ Sport"),
    ("sport", {"subject": "Football", "start": time(18)},
     "○ 18:00 Football"),
    ("habit", {"subject": "Lire 20 minutes"}, "• Lire 20 minutes"),
])
def test_simple_templates(journal, key, values, first):
    """Les modèles simples créent la bonne première entrée."""
    entries = TEMPLATES[key].apply(journal, today=TODAY, **values)
    assert entries[0].render() == first


def test_meeting(journal):
    """Réunion : événement, ordre du jour la veille, compte rendu le jour."""
    day = date(2026, 12, 10)
    event, agenda, report = TEMPLATES["meeting"].apply(
        journal, today=TODAY, subject="Conseil de classe", day=day,
        start=time(9), people="Direction, profs principaux")
    assert event.description == "Participants : Direction, profs principaux"
    assert agenda.log_date == date(2026, 12, 9)
    assert report.log_date == day


def test_end_time_is_ignored_without_start(journal):
    """Une heure de fin seule n'a pas de sens : elle est ignorée."""
    event, = TEMPLATES["appointment"].apply(journal, today=TODAY,
                                            subject="médecin",
                                            end=time(10))
    assert event.end_time is None


def test_collection_templates(journal):
    """Dossiers, rapport, courses et idées vont dans leur collection."""
    TEMPLATES["file_followup"].apply(journal, today=TODAY, subject="Bourse")
    TEMPLATES["report"].apply(journal, today=TODAY, subject="Alternance",
                              deadline=date(2027, 6, 1))
    TEMPLATES["shopping"].apply(journal, today=TODAY,
                                items="pain, lait, , pain ")
    idea, = TEMPLATES["idea"].apply(journal, today=TODAY,
                                    subject="Mode sombre")
    tutor = TEMPLATES["tutor_meeting"].apply(journal, today=TODAY,
                                             day=date(2026, 12, 8))
    assert len(journal.collection("Dossiers")) == 1
    assert len(journal.collection("Rapport — Alternance")) == 4
    assert [t.name for t in journal.collection("Courses")] == [
        "pain", "lait", "pain"]
    assert isinstance(idea, Note) and idea.signifier is Signifier.IDEA
    assert tutor[1].log_date == date(2026, 12, 7)


# --- Profils ---
def test_profile_cleaning_and_templates():
    """Le profil nettoie ses champs et propose ses modèles."""
    profile = UserProfile("  Ahmed Jeddou ", "teacher",
                          [GOALS[2], " ", GOALS[2]], "ING1, ING2, ,ING1",
                          "  pour mes cours ")
    assert profile.name == "Ahmed Jeddou" and profile.initials == "AJ"
    assert profile.goals == [GOALS[2]]
    assert profile.groups == ["ING1", "ING2"]
    assert profile.reason == "pour mes cours"
    assert profile.info.label == "Enseignant(e)"
    assert [t.key for t in profile.templates()][0] == "prepare_class"
    keys = {t.key for t in profile.templates() + profile.other_templates()}
    assert keys == set(TEMPLATES)


@pytest.mark.parametrize("kind, groups, expected", [
    ("student", [], ["Révisions"]),
    ("teacher", ["ING1", "ING2"], ["Classe ING1", "Classe ING2"]),
    ("admin", [], ["Dossiers"]),
    ("professional", ["Onduleurs"], ["Projet Onduleurs"]),
    ("personal", [], ["Courses"]),
])
def test_starter_collections(journal, kind, groups, expected):
    """Chaque profil crée ses collections de départ, une seule fois."""
    profile = UserProfile("Léa", kind, groups=groups)
    assert profile.starter_collections() == expected
    assert [c.name for c in profile.setup(journal)] == expected
    assert profile.setup(journal) == []  # déjà là


@pytest.mark.parametrize("name, kind, error", [
    ("", "student", EmptyNameError),
    (None, "student", EmptyNameError),
    ("Léa", "astronaute", ValueError),
])
def test_invalid_profile(name, kind, error):
    """Prénom vide ou profil inconnu sont refusés."""
    with pytest.raises(error):
        UserProfile(name, kind)


def test_save_and_load_profile(tmp_path):
    """Le profil se sauvegarde à côté du journal et se recharge."""
    path = profile_path(tmp_path / "journal.json")
    assert path == tmp_path / "profile.json"
    assert load_profile(path) is None
    profile = UserProfile("Rayan", "student", [GOALS[0]], ["Maths"], "réviser")
    save_profile(profile, path)
    assert load_profile(path) == profile


@pytest.mark.parametrize("content", [
    '{"format": "autre"}', "[]", '{"format": "bujo-profile"}',
    '{"format": "bujo-profile", "name": "A", "kind": "?"}',
    '{"format": "bujo-profile", "name": 3, "kind": "student"}',
])
def test_invalid_profile_file(tmp_path, content):
    """Un fichier de profil invalide lève StorageError."""
    path = tmp_path / "profile.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(StorageError):
        load_profile(path)
