"""Modèles d'entrées adaptés au profil de l'utilisateur.

Un modèle crée en une fois les entrées d'une situation courante. Par
exemple, « Préparer un examen » crée une collection avec les étapes de
révision et l'événement du jour de l'examen ; « Planifier une réunion »
crée l'événement, la tâche d'envoi de l'ordre du jour la veille et celle du
compte rendu. ::

    from bujo.templates import TEMPLATES
    TEMPLATES["exam_prep"].apply(journal, subject="Probabilités",
                                 deadline=date(2026, 12, 18))

Chaque modèle déclare les champs qu'il demande (:data:`FIELDS`), ce qui
permet à une interface de construire son formulaire automatiquement.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from typing import Any, Optional

from bujo.entries import Entry, Signifier
from bujo.exceptions import CollectionError
from bujo.journal import Journal
from bujo.logs import Collection

#: Champs qu'un modèle peut demander, avec leur libellé par défaut.
FIELDS: dict[str, str] = {
    "subject": "Matière ou sujet",
    "group": "Classe ou groupe",
    "day": "Date",
    "start": "Heure de début",
    "end": "Heure de fin",
    "deadline": "Date limite",
    "people": "Participants",
    "items": "Éléments (séparés par des virgules)",
}

Values = dict[str, Any]
Builder = Callable[[Journal, Values, date], list[Entry]]


@dataclass(frozen=True)
class Template:
    """Un modèle d'entrées.

    :param key: identifiant court (``"exam_prep"``)
    :param label: nom affiché (« Préparer un examen »)
    :param description: une phrase qui dit ce que le modèle crée
    :param fields: champs demandés, dans l'ordre d'affichage
    :param required: champs obligatoires
    :param labels: libellés propres à ce modèle (sinon ceux de FIELDS)
    """

    key: str
    label: str
    description: str
    fields: tuple[str, ...]
    required: tuple[str, ...]
    builder: Builder = field(repr=False, compare=False)
    labels: dict[str, str] = field(default_factory=dict, compare=False)

    def label_of(self, name: str) -> str:
        """Libellé d'un champ pour ce modèle."""
        return self.labels.get(name, FIELDS[name])

    def apply(self, journal: Journal, today: Optional[date] = None,
              **values: Any) -> list[Entry]:
        """Crée les entrées du modèle dans ``journal`` et les retourne.

        :param today: date du jour (paramètre utile pour les tests)
        :raises ValueError: si un champ est inconnu ou si un champ
            obligatoire manque
        """
        unknown = set(values) - set(self.fields)
        if unknown:
            raise ValueError(f"Champ(s) inconnu(s) : {sorted(unknown)}")
        clean = {k: (v.strip() if isinstance(v, str) else v)
                 for k, v in values.items()}
        missing = [self.label_of(f) for f in self.required
                   if clean.get(f) in (None, "")]
        if missing:
            raise ValueError("À remplir : " + ", ".join(missing))
        return self.builder(journal, clean, today or date.today())


# --- Petits outils partagés par les modèles ---
def _collection(journal: Journal, name: str) -> Collection:
    """Retourne la collection ``name``, en la créant si besoin."""
    try:
        return journal.collection(name)
    except CollectionError:
        return journal.create_collection(name)


def _with_group(text: str, values: Values) -> str:
    """Ajoute la classe ou le groupe entre parenthèses s'il est donné."""
    return f"{text} ({values['group']})" if values.get("group") else text


def _event(journal: Journal, name: str, values: Values, today: date,
           description: str = "") -> Entry:
    """Crée un événement au jour, à l'heure et avec la fin donnés."""
    people = values.get("people")
    if people:
        description = f"Participants : {people}" + (
            f" · {description}" if description else "")
    start: Optional[time] = values.get("start")
    end: Optional[time] = values.get("end") if start else None
    return journal.add_event(name, values.get("day") or today, start,
                             description, end_time=end)


def _the_day_before(day: date, today: date) -> date:
    """La veille de ``day``, sans revenir avant aujourd'hui."""
    return max(day - timedelta(days=1), today)


# --- Étudiants ---
def _revision(j: Journal, v: Values, today: date) -> list[Entry]:
    """Une séance de révision : événement si une heure est donnée."""
    if v.get("start"):
        return [_event(j, f"Révision : {v['subject']}", v, today)]
    return [j.add_task(f"Réviser {v['subject']}", day=v.get("day") or today)]


def _exam_prep(j: Journal, v: Values, today: date) -> list[Entry]:
    """Collection d'étapes de révision + événement le jour de l'examen."""
    exam: date = v["deadline"]
    coll = _collection(j, f"Examen — {v['subject']}").name
    before = _the_day_before(exam, today)
    steps = ["Relire le cours", "Faire une fiche de synthèse",
             "Refaire les TD", "Faire une annale en temps limité"]
    tasks: list[Entry] = [j.add_task(s, day=today, deadline=before,
                                     collection=coll) for s in steps]
    tasks.append(j.add_event(f"Examen : {v['subject']}", exam,
                             signifier=Signifier.PRIORITY))
    return tasks


def _project(j: Journal, v: Values, today: date) -> list[Entry]:
    """Rendu de projet : tâche prioritaire avec date limite."""
    return [j.add_task(f"Rendre {v['subject']}", day=today,
                       signifier=Signifier.PRIORITY, deadline=v["deadline"]),
            j.add_task(f"Relire et tester {v['subject']}", day=today,
                       deadline=_the_day_before(v["deadline"], today))]


def _homework(j: Journal, v: Values, today: date) -> list[Entry]:
    """TD ou devoir à rendre."""
    return [j.add_task(f"Faire le TD de {v['subject']}", day=today,
                       deadline=v["deadline"])]


def _lecture(j: Journal, v: Values, today: date) -> list[Entry]:
    """Un cours à l'emploi du temps."""
    return [_event(j, f"Cours : {v['subject']}", v, today)]


# --- Enseignants ---
def _prepare_class(j: Journal, v: Values, today: date) -> list[Entry]:
    """Préparer un cours pour une classe (ex. ING1)."""
    name = _with_group(f"Préparer le cours de {v['subject']}", v)
    return [j.add_task(name, day=today, signifier=Signifier.PRIORITY,
                       deadline=v.get("deadline"))]


def _teaching(j: Journal, v: Values, today: date) -> list[Entry]:
    """Une séance de cours devant une classe."""
    return [_event(j, _with_group(v["subject"], v), v, today)]


def _grading(j: Journal, v: Values, today: date) -> list[Entry]:
    """Corriger des copies avant une date."""
    name = _with_group(f"Corriger les copies de {v['subject']}", v)
    return [j.add_task(name, day=today, deadline=v.get("deadline"))]


def _exam_subject(j: Journal, v: Values, today: date) -> list[Entry]:
    """Écrire un sujet d'examen et son corrigé."""
    name = _with_group(f"Rédiger le sujet d'examen de {v['subject']}", v)
    deadline = v.get("deadline")
    return [j.add_task(name, day=today, signifier=Signifier.PRIORITY,
                       deadline=deadline),
            j.add_task(_with_group(f"Rédiger le corrigé de {v['subject']}",
                                   v), day=today, deadline=deadline)]


# --- Administration et monde professionnel ---
def _meeting(j: Journal, v: Values, today: date) -> list[Entry]:
    """Réunion : événement, ordre du jour la veille, compte rendu le jour."""
    day: date = v.get("day") or today
    subject = v["subject"]
    return [_event(j, f"Réunion : {subject}", v, today),
            j.add_task(f"Envoyer l'ordre du jour : {subject}",
                       day=_the_day_before(day, today)),
            j.add_task(f"Rédiger le compte rendu : {subject}", day=day)]


def _file_followup(j: Journal, v: Values, today: date) -> list[Entry]:
    """Suivi d'un dossier, rangé dans la collection « Dossiers »."""
    coll = _collection(j, "Dossiers").name
    return [j.add_task(f"Suivre le dossier : {v['subject']}",
                       deadline=v.get("deadline"), collection=coll)]


def _admin_deadline(j: Journal, v: Values, today: date) -> list[Entry]:
    """Échéance administrative à ne pas manquer."""
    return [j.add_task(v["subject"], day=today, signifier=Signifier.PRIORITY,
                       deadline=v["deadline"])]


def _appointment(j: Journal, v: Values, today: date) -> list[Entry]:
    """Un rendez-vous."""
    return [_event(j, f"Rendez-vous : {v['subject']}", v, today)]


def _deliverable(j: Journal, v: Values, today: date) -> list[Entry]:
    """Un livrable professionnel."""
    return [j.add_task(f"Livrer {v['subject']}", day=today,
                       signifier=Signifier.PRIORITY, deadline=v["deadline"])]


def _tutor_meeting(j: Journal, v: Values, today: date) -> list[Entry]:
    """Point avec le tuteur, préparé la veille."""
    day: date = v.get("day") or today
    return [_event(j, "Point avec le tuteur", v, today),
            j.add_task("Préparer les questions pour le tuteur",
                       day=_the_day_before(day, today))]


def _report(j: Journal, v: Values, today: date) -> list[Entry]:
    """Rapport ou mémoire : une collection avec les grandes étapes."""
    coll = _collection(j, f"Rapport — {v['subject']}").name
    return [j.add_task(step, deadline=v.get("deadline"), collection=coll)
            for step in ("Faire le plan", "Rassembler les sources",
                         "Rédiger", "Relire et mettre en forme")]


# --- Usage personnel ---
def _shopping(j: Journal, v: Values, today: date) -> list[Entry]:
    """Liste de courses dans la collection « Courses »."""
    coll = _collection(j, "Courses").name
    items = [i.strip() for i in (v.get("items") or "").split(",")
             if i.strip()]
    return [j.add_task(item, collection=coll) for item in items]


def _sport(j: Journal, v: Values, today: date) -> list[Entry]:
    """Une séance de sport."""
    return [_event(j, v.get("subject") or "Sport", v, today)]


def _habit(j: Journal, v: Values, today: date) -> list[Entry]:
    """Une habitude à tenir aujourd'hui (à migrer chaque jour)."""
    return [j.add_task(v["subject"], day=v.get("day") or today)]


def _idea(j: Journal, v: Values, today: date) -> list[Entry]:
    """Une idée à garder, dans la collection « Idées »."""
    coll = _collection(j, "Idées").name
    return [j.add_note(v["subject"], signifier=Signifier.IDEA,
                       collection=coll)]


_SUBJECT = {"subject": "Matière"}
_OBJECT = {"subject": "Objet"}

#: Tous les modèles, par identifiant.
TEMPLATES: dict[str, Template] = {t.key: t for t in (
    Template("revision", "Séance de révision",
             "Une tâche « Réviser … », ou un créneau si tu donnes une heure.",
             ("subject", "day", "start", "end"), ("subject",), _revision,
             _SUBJECT),
    Template("exam_prep", "Préparer un examen",
             "Une collection avec 4 étapes de révision et l'examen au "
             "calendrier.", ("subject", "deadline"), ("subject", "deadline"),
             _exam_prep, {**_SUBJECT, "deadline": "Date de l'examen"}),
    Template("project", "Rendu de projet",
             "Une tâche prioritaire avec date limite et une relecture la "
             "veille.", ("subject", "deadline"), ("subject", "deadline"),
             _project, {"subject": "Projet"}),
    Template("homework", "TD ou devoir", "Un TD à rendre avant une date.",
             ("subject", "deadline"), ("subject", "deadline"), _homework,
             _SUBJECT),
    Template("lecture", "Cours à l'emploi du temps",
             "Un créneau de cours dans le calendrier.",
             ("subject", "day", "start", "end"), ("subject",), _lecture,
             _SUBJECT),
    Template("prepare_class", "Préparer un cours",
             "Une tâche prioritaire « Préparer le cours de … (classe) ».",
             ("subject", "group", "deadline"), ("subject",), _prepare_class,
             {**_SUBJECT, "deadline": "À préparer avant le"}),
    Template("teaching", "Séance de cours",
             "Le créneau d'une classe dans le calendrier.",
             ("subject", "group", "day", "start", "end"), ("subject",),
             _teaching, _SUBJECT),
    Template("grading", "Corriger des copies",
             "Une tâche de correction avec date de rendu.",
             ("subject", "group", "deadline"), ("subject",), _grading,
             _SUBJECT),
    Template("exam_subject", "Préparer un sujet d'examen",
             "Le sujet et le corrigé à rédiger.",
             ("subject", "group", "deadline"), ("subject",), _exam_subject,
             _SUBJECT),
    Template("meeting", "Planifier une réunion",
             "La réunion, l'ordre du jour à envoyer la veille et le compte "
             "rendu.", ("subject", "day", "start", "end", "people"),
             ("subject", "day"), _meeting, _OBJECT),
    Template("file_followup", "Suivi de dossier",
             "Une tâche dans la collection « Dossiers ».",
             ("subject", "deadline"), ("subject",), _file_followup,
             {"subject": "Dossier"}),
    Template("admin_deadline", "Échéance administrative",
             "Une tâche prioritaire avec date limite.",
             ("subject", "deadline"), ("subject", "deadline"),
             _admin_deadline, {"subject": "Échéance"}),
    Template("appointment", "Rendez-vous", "Un rendez-vous au calendrier.",
             ("subject", "day", "start", "end"), ("subject",), _appointment,
             {"subject": "Avec qui / pourquoi"}),
    Template("deliverable", "Livrable", "Un livrable prioritaire à date.",
             ("subject", "deadline"), ("subject", "deadline"), _deliverable,
             {"subject": "Livrable"}),
    Template("tutor_meeting", "Point avec le tuteur",
             "Le rendez-vous et la préparation des questions la veille.",
             ("day", "start", "end"), ("day",), _tutor_meeting),
    Template("report", "Rapport ou mémoire",
             "Une collection : plan, sources, rédaction, relecture.",
             ("subject", "deadline"), ("subject",), _report,
             {"subject": "Rapport"}),
    Template("shopping", "Liste de courses",
             "Chaque article devient une tâche de la collection « Courses ».",
             ("items",), ("items",), _shopping,
             {"items": "Articles (séparés par des virgules)"}),
    Template("sport", "Séance de sport", "Un créneau de sport.",
             ("subject", "day", "start", "end"), (), _sport,
             {"subject": "Activité"}),
    Template("habit", "Habitude du jour",
             "Une tâche simple, à migrer chaque soir pour garder le rythme.",
             ("subject", "day"), ("subject",), _habit,
             {"subject": "Habitude"}),
    Template("idea", "Noter une idée",
             "Une note « idée » dans la collection « Idées ».",
             ("subject",), ("subject",), _idea, {"subject": "Idée"}),
)}
