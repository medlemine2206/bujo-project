"""Sauvegarde et rechargement du journal au format JSON.

Choix de sécurité (un journal contient des données personnelles) :

* **JSON et pas pickle** : charger un fichier pickle peut exécuter du code
  arbitraire. Un JSON ne contient que des données, qui sont ensuite
  validées par :meth:`bujo.journal.Journal.from_dict`.
* **Écriture atomique** : on écrit dans un fichier temporaire du même
  dossier puis on le renomme. En cas de coupure au milieu de l'écriture,
  l'ancien fichier reste intact : le journal n'est jamais à moitié écrit.
* **Sauvegarde de l'ancienne version** dans ``<fichier>.bak``.
* **Droits restreints** : le fichier n'est lisible que par son
  propriétaire (``0o600``, effectif sous Linux et macOS).
* **Taille maximale** à la lecture, pour ne pas charger en mémoire un
  fichier énorme par erreur.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from os import PathLike
from pathlib import Path
from typing import Any, Union

from bujo.exceptions import StorageError
from bujo.journal import Journal

logger = logging.getLogger(__name__)

#: Taille maximale acceptée pour un fichier de journal (50 Mo).
MAX_FILE_SIZE = 50 * 1024 * 1024

PathType = Union[str, PathLike[str]]


def write_json_atomic(data: Any, path: PathType,
                      backup: bool = True) -> Path:
    """Écrit ``data`` en JSON dans ``path`` de façon atomique.

    Utilisé pour le journal et pour le profil de l'utilisateur.

    :param backup: copier l'ancienne version dans ``<fichier>.bak``
    :return: le chemin du fichier écrit
    :raises StorageError: si l'écriture échoue
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, ensure_ascii=False, indent=2)
    tmp_name = None
    try:
        if backup and target.exists():
            shutil.copy2(target, target.with_name(target.name + ".bak"))
        with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=target.parent,
                prefix=f".{target.name}.", suffix=".tmp",
                delete=False) as tmp:
            tmp_name = tmp.name
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)  # opération atomique
    except OSError as exc:
        if tmp_name and os.path.exists(tmp_name):
            os.remove(tmp_name)
        logger.error("Échec de l'écriture de %s : %s", target, exc)
        raise StorageError(f"Impossible d'écrire {target} : {exc}") from exc
    return target


def read_json(path: PathType) -> Any:
    """Lit un fichier JSON en refusant les fichiers trop gros.

    :raises StorageError: si le fichier est absent, trop gros ou invalide
    """
    source = Path(path)
    try:
        size = source.stat().st_size
        if size > MAX_FILE_SIZE:
            raise StorageError(
                f"{source} est trop volumineux ({size} octets).")
        return json.loads(source.read_text(encoding="utf-8"))
    except StorageError:
        logger.error("Fichier refusé : %s", source)
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        logger.error("Lecture impossible de %s : %s", source, exc)
        raise StorageError(f"Impossible de lire {source} : {exc}") from exc


def save_journal(journal: Journal, path: PathType,
                 backup: bool = True) -> Path:
    """Sauvegarde ``journal`` dans le fichier JSON ``path``.

    :param backup: copier l'ancienne version dans ``<fichier>.bak``
    :return: le chemin du fichier écrit
    :raises StorageError: si l'écriture échoue
    """
    target = write_json_atomic(journal.to_dict(), path, backup)
    logger.info("Journal sauvegardé dans %s (%d entrées)", target,
                len(journal))
    return target


def load_journal(path: PathType) -> Journal:
    """Recharge un journal depuis le fichier JSON ``path``.

    :raises StorageError: si le fichier est absent, trop gros, n'est pas
        du JSON valide ou ne décrit pas un journal cohérent
    """
    data = read_json(path)
    try:
        journal = Journal.from_dict(data)
    except StorageError as exc:
        logger.error("Journal invalide dans %s : %s", path, exc)
        raise
    logger.info("Journal chargé depuis %s (%d entrées)", path, len(journal))
    return journal


def load_or_create(path: PathType) -> Journal:
    """Recharge le journal s'il existe, sinon retourne un journal vide."""
    if Path(path).exists():
        return load_journal(path)
    logger.info("Aucun journal dans %s : création d'un journal vide", path)
    return Journal()
