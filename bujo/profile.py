"""Profil de l'utilisateur : qui il est et pourquoi il utilise bujo.

Le profil est demandé au premier lancement (prénom, type de profil,
objectifs). Il sert à personnaliser l'accueil, à proposer les modèles
adaptés (:mod:`bujo.templates`) et à créer des collections de départ.
Il est sauvegardé à part du journal, dans un petit fichier JSON.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from os import PathLike
from pathlib import Path
from typing import Any, Optional, Union

from bujo.exceptions import EmptyNameError, StorageError
from bujo.journal import Journal
from bujo.logs import Collection
from bujo.storage import read_json, write_json_atomic
from bujo.templates import TEMPLATES, Template

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProfileKind:
    """Un type de profil et ce qu'il propose."""

    label: str
    description: str
    groups_label: str
    templates: tuple[str, ...]
    starter: tuple[str, ...]
    group_pattern: Optional[str] = None


#: Types de profils proposés au premier lancement.
PROFILE_KINDS: dict[str, ProfileKind] = {
    "student": ProfileKind(
        "Étudiant(e)", "Cours, révisions, examens et projets.",
        "Tes matières", ("revision", "exam_prep", "project", "homework",
                         "lecture", "idea"),
        ("Révisions",)),
    "teacher": ProfileKind(
        "Enseignant(e)", "Préparation des cours, séances et corrections.",
        "Tes classes (ex. ING1, ING2)",
        ("prepare_class", "teaching", "grading", "exam_subject", "meeting",
         "idea"),
        (), "Classe {}"),
    "admin": ProfileKind(
        "Administration", "Réunions, dossiers et échéances.",
        "Tes services ou équipes",
        ("meeting", "file_followup", "admin_deadline", "appointment",
         "idea"),
        ("Dossiers",)),
    "professional": ProfileKind(
        "Alternant(e) ou salarié(e)",
        "Livrables, réunions d'équipe, points avec le tuteur.",
        "Tes projets", ("deliverable", "meeting", "tutor_meeting", "report",
                        "idea"),
        (), "Projet {}"),
    "personal": ProfileKind(
        "Usage personnel", "Courses, sport, rendez-vous et habitudes.",
        "Tes thèmes (ex. Maison, Voyages)",
        ("habit", "shopping", "sport", "appointment", "idea"),
        ("Courses",)),
}

#: Objectifs proposés (« Pourquoi veux-tu utiliser bujo ? »).
GOALS: tuple[str, ...] = (
    "Organiser mes révisions",
    "Ne plus oublier mes échéances",
    "Préparer mes cours",
    "Planifier des réunions",
    "Suivre mes projets",
    "Prendre de bonnes habitudes",
    "Garder une trace de mes idées",
)


def _clean_list(values: Any) -> list[str]:
    """Nettoie une liste de textes : espaces, vides et doublons retirés."""
    if isinstance(values, str):
        values = values.split(",")
    result: list[str] = []
    for value in values or []:
        text = str(value).strip()
        if text and text not in result:
            result.append(text)
    return result


@dataclass
class UserProfile:
    """Profil de l'utilisateur.

    :param name: prénom affiché dans l'accueil
    :param kind: clé de :data:`PROFILE_KINDS`
    :param goals: objectifs choisis (textes libres acceptés)
    :param groups: matières, classes, équipes ou thèmes
    :param reason: réponse libre à « pourquoi bujo ? »
    :raises EmptyNameError: si le prénom est vide
    :raises ValueError: si le type de profil est inconnu
    """

    name: str
    kind: str
    goals: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    reason: str = ""

    def __post_init__(self) -> None:
        """Valide et nettoie les champs."""
        if not isinstance(self.name, str) or not self.name.strip():
            raise EmptyNameError("Le prénom ne peut pas être vide.")
        if self.kind not in PROFILE_KINDS:
            raise ValueError(f"Profil inconnu : {self.kind!r}")
        self.name = self.name.strip()
        self.goals = _clean_list(self.goals)
        self.groups = _clean_list(self.groups)
        self.reason = str(self.reason or "").strip()

    @property
    def info(self) -> ProfileKind:
        """Description du type de profil."""
        return PROFILE_KINDS[self.kind]

    @property
    def initials(self) -> str:
        """Initiales du prénom (« Ahmed Jeddou » -> « AJ »)."""
        return "".join(w[0] for w in self.name.split()[:2]).upper()

    def templates(self) -> list[Template]:
        """Modèles proposés pour ce profil, dans l'ordre conseillé."""
        return [TEMPLATES[key] for key in self.info.templates]

    def other_templates(self) -> list[Template]:
        """Les autres modèles, accessibles à tous."""
        mine = set(self.info.templates)
        return [t for key, t in TEMPLATES.items() if key not in mine]

    def starter_collections(self) -> list[str]:
        """Noms des collections de départ pour ce profil."""
        names = list(self.info.starter)
        if self.info.group_pattern:
            names += [self.info.group_pattern.format(g) for g in self.groups]
        return names

    def setup(self, journal: Journal) -> list[Collection]:
        """Crée dans ``journal`` les collections de départ manquantes."""
        created = []
        for name in self.starter_collections():
            if name not in journal.collections:
                created.append(journal.create_collection(name))
        return created

    def to_dict(self) -> dict[str, Any]:
        """Convertit le profil en dictionnaire JSON."""
        return {"format": "bujo-profile", "version": 1, "name": self.name,
                "kind": self.kind, "goals": self.goals,
                "groups": self.groups, "reason": self.reason}

    @classmethod
    def from_dict(cls, data: Any) -> UserProfile:
        """Reconstruit un profil ; lève StorageError s'il est invalide."""
        if not isinstance(data, dict) or data.get("format") != "bujo-profile":
            raise StorageError("Ce fichier n'est pas un profil bujo.")
        try:
            return cls(data["name"], data["kind"], data.get("goals", []),
                       data.get("groups", []), data.get("reason", ""))
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"Profil invalide : {exc}") from exc


def profile_path(journal_file: Union[str, PathLike[str]]) -> Path:
    """Fichier du profil : ``profile.json`` à côté du journal."""
    return Path(journal_file).with_name("profile.json")


def save_profile(profile: UserProfile,
                 path: Union[str, PathLike[str]]) -> Path:
    """Sauvegarde le profil (écriture atomique, droits restreints)."""
    target = write_json_atomic(profile.to_dict(), path, backup=False)
    logger.info("Profil enregistré pour %s (%s)", profile.name, profile.kind)
    return target


def load_profile(path: Union[str, PathLike[str]]) -> Optional[UserProfile]:
    """Recharge le profil, ou None s'il n'a pas encore été créé.

    :raises StorageError: si le fichier existe mais est invalide
    """
    if not Path(path).exists():
        return None
    return UserProfile.from_dict(read_json(path))
