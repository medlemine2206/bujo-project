"""Tests de la sauvegarde JSON."""

import json
import os
import stat
import sys
from datetime import date

import pytest

from bujo import Journal, StorageError, TaskState
from bujo import storage
from bujo.storage import load_journal, load_or_create, save_journal


@pytest.fixture
def journal():
    """Petit journal avec une tâche migrée."""
    j = Journal()
    task = j.add_task("Réviser", day=date(2026, 12, 5))
    j.migrate_task(task.id, date(2026, 12, 6))
    return j


def test_save_and_load(tmp_path, journal):
    """Sauvegarder puis recharger redonne le même journal."""
    path = tmp_path / "sub" / "journal.json"
    assert save_journal(journal, path) == path
    loaded = load_journal(path)
    assert loaded.to_dict() == journal.to_dict()
    states = sorted(t.state.value for t in loaded.entries())
    assert states == [TaskState.MIGRATED.value, TaskState.TODO.value]


def test_file_is_readable_json_in_utf8(tmp_path, journal):
    """Le fichier est du JSON lisible, accents compris (pas de pickle)."""
    path = tmp_path / "journal.json"
    save_journal(journal, path)
    text = path.read_text(encoding="utf-8")
    assert "Réviser" in text
    assert json.loads(text)["format"] == "bujo-journal"


def test_backup_and_no_temp_file_left(tmp_path, journal):
    """L'ancienne version va dans .bak et aucun fichier temporaire ne reste."""
    path = tmp_path / "journal.json"
    save_journal(journal, path)
    journal.add_note("Nouvelle note")
    save_journal(journal, path)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["journal.json", "journal.json.bak"]
    assert len(load_journal(path.with_name("journal.json.bak"))) == 2
    assert len(load_journal(path)) == 3


def test_save_without_backup(tmp_path, journal):
    """backup=False n'écrit pas de .bak."""
    path = tmp_path / "journal.json"
    save_journal(journal, path, backup=False)
    save_journal(journal, path, backup=False)
    assert not path.with_name("journal.json.bak").exists()


@pytest.mark.skipif(sys.platform == "win32",
                    reason="les droits POSIX n'existent pas sous Windows")
def test_file_permissions_are_private(tmp_path, journal):
    """Seul le propriétaire peut lire le journal."""
    path = tmp_path / "journal.json"
    save_journal(journal, path)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_failed_write_keeps_old_file(tmp_path, journal, monkeypatch):
    """Si l'écriture échoue, l'ancien fichier reste intact."""
    path = tmp_path / "journal.json"
    save_journal(journal, path)
    before = path.read_text(encoding="utf-8")

    def broken_replace(src, dst):
        raise OSError("disque plein")

    monkeypatch.setattr(storage.os, "replace", broken_replace)
    journal.add_note("perdue")
    with pytest.raises(StorageError, match="disque plein"):
        save_journal(journal, path)
    assert path.read_text(encoding="utf-8") == before
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "journal.json", "journal.json.bak"]


def test_load_missing_file(tmp_path):
    """Un fichier absent lève StorageError."""
    with pytest.raises(StorageError):
        load_journal(tmp_path / "absent.json")


@pytest.mark.parametrize("content", [
    "pas du json", "[1, 2]", '{"format": "autre"}', "",
])
def test_load_invalid_content(tmp_path, content):
    """Un contenu invalide lève StorageError."""
    path = tmp_path / "journal.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(StorageError):
        load_journal(path)


def test_load_non_utf8(tmp_path):
    """Un fichier binaire est refusé proprement."""
    path = tmp_path / "journal.json"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(StorageError):
        load_journal(path)


def test_load_too_big(tmp_path, monkeypatch):
    """Un fichier plus gros que la limite est refusé avant lecture."""
    path = tmp_path / "journal.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(storage, "MAX_FILE_SIZE", 1)
    with pytest.raises(StorageError, match="volumineux"):
        load_journal(path)


def test_load_or_create(tmp_path, journal):
    """load_or_create recharge si le fichier existe, sinon crée."""
    path = tmp_path / "journal.json"
    assert len(load_or_create(path)) == 0
    save_journal(journal, path)
    assert len(load_or_create(path)) == 2


def test_journal_save_and_load_shortcuts(tmp_path, journal):
    """Journal.save et Journal.load délèguent au module storage."""
    path = tmp_path / "journal.json"
    journal.save(path)
    assert Journal.load(path).to_dict() == journal.to_dict()
