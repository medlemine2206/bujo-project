"""Tests de la configuration du logging (debug.log et errors.log)."""

import logging

import pytest

from bujo import Journal, setup_logging


@pytest.fixture
def log_dir(tmp_path):
    """Configure le logging dans un dossier temporaire puis nettoie."""
    setup_logging(tmp_path)
    yield tmp_path
    logger = logging.getLogger("bujo")
    for handler in logger.handlers:
        handler.close()
    logger.handlers.clear()


def _flush():
    """Force l'écriture des handlers sur disque."""
    for handler in logging.getLogger("bujo").handlers:
        handler.flush()


def test_creates_two_files(log_dir):
    """setup_logging crée debug.log et errors.log."""
    assert (log_dir / "debug.log").exists()
    assert (log_dir / "errors.log").exists()


def test_info_only_in_debug_file(log_dir):
    """Une action normale va dans debug.log mais pas dans errors.log."""
    Journal().add_task("Courses")
    _flush()
    assert "Courses" in (log_dir / "debug.log").read_text(encoding="utf-8")
    assert (log_dir / "errors.log").read_text(encoding="utf-8") == ""


def test_errors_go_to_both_files(log_dir):
    """Une erreur est écrite dans les deux fichiers."""
    with pytest.raises(Exception):
        Journal().delete_entry("inexistant")
    _flush()
    assert "inexistant" in (log_dir / "errors.log").read_text(
        encoding="utf-8")
    assert "inexistant" in (log_dir / "debug.log").read_text(
        encoding="utf-8")


def test_calling_twice_does_not_duplicate_handlers(log_dir):
    """Appeler setup_logging deux fois ne double pas les handlers."""
    setup_logging(log_dir)
    assert len(logging.getLogger("bujo").handlers) == 2
