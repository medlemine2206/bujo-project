"""Tests de l'interface en ligne de commande."""

import io
import logging
from datetime import date, timedelta

import pytest

from bujo import Journal, TaskState
from bujo.cli import journal_path, main, parse_day, parse_month


@pytest.fixture(autouse=True)
def close_log_files():
    """Ferme les fichiers de log ouverts par la CLI après chaque test."""
    yield
    logger = logging.getLogger("bujo")
    for handler in logger.handlers:
        handler.close()
    logger.handlers.clear()


class Cli:
    """Petit utilitaire pour lancer la CLI sur un fichier temporaire."""

    def __init__(self, path):
        """Mémorise le fichier du journal."""
        self.path = path

    def __call__(self, *args, answers=()):
        """Lance ``bujo`` et retourne (code, texte affiché)."""
        out = io.StringIO()
        replies = iter(answers)
        code = main(["--file", str(self.path), *args], out=out,
                    ask=lambda prompt: next(replies))
        return code, out.getvalue()

    def journal(self):
        """Recharge le journal sauvegardé."""
        return Journal.load(self.path)

    def first_id(self, name):
        """Identifiant de la première entrée portant ce nom."""
        return self.journal().find_by_name(name)[0].id


@pytest.fixture
def cli(tmp_path):
    """CLI branchée sur un journal temporaire."""
    return Cli(tmp_path / "journal.json")


DAY = "2026-12-05"


def test_parse_day_and_month():
    """Les dates relatives et ISO sont comprises."""
    assert parse_day("aujourd'hui") == date.today()
    assert parse_day("demain") == date.today() + timedelta(days=1)
    assert parse_day("HIER") == date.today() - timedelta(days=1)
    assert parse_day("2026-12-05") == date(2026, 12, 5)
    assert parse_month("2027-02") == (2027, 2)
    for bad, func in (("05/12/2026", parse_day), ("2026-13", parse_month),
                      ("bientôt", parse_month)):
        with pytest.raises(Exception):
            func(bad)


def test_journal_path(monkeypatch, tmp_path):
    """--file > $BUJO_FILE > fichier par défaut."""
    monkeypatch.setenv("BUJO_FILE", str(tmp_path / "env.json"))
    assert journal_path(None) == tmp_path / "env.json"
    assert journal_path(tmp_path / "cli.json") == tmp_path / "cli.json"
    monkeypatch.delenv("BUJO_FILE")
    assert journal_path(None).name == "journal.json"


def test_add_and_today(cli):
    """add enregistre l'entrée ; today l'affiche avec son identifiant."""
    code, out = cli("add", "*", "•", "Rendre", "le", "projet", "--date", DAY,
                    "--desc", "avant minuit", "--deadline", "2026-12-15")
    assert code == 0 and out.startswith("Ajouté [")
    cli("add", "○ 14:00 Réunion", "--date", DAY)
    code, out = cli("today", "--date", DAY, "--details")
    assert "* • Rendre le projet (avant le 15/12/2026)" in out
    assert "avant minuit" in out
    assert "○ 14:00 Réunion" in out
    assert (cli.path.parent / "logs" / "debug.log").exists()


def test_today_empty(cli):
    """Un jour sans entrée l'indique."""
    assert "rien pour ce jour" in cli("today")[1]


def test_deadline_on_note_is_an_error(cli):
    """Une date limite n'a de sens que pour une tâche."""
    code, _ = cli("add", "- note", "--deadline", "2026-12-15")
    assert code == 1
    assert not cli.path.exists()  # rien n'est sauvegardé en cas d'erreur


def test_done_cancel_delete(cli):
    """Les commandes d'action acceptent un identifiant abrégé."""
    for name in ("A", "B", "C"):
        cli("add", name, "--date", DAY)
    cli("done", cli.first_id("A")[:6])
    cli("cancel", cli.first_id("B")[:6])
    code, out = cli("delete", cli.first_id("C")[:6])
    assert code == 0 and "Supprimée" in out
    states = {t.name: t.state for t in cli.journal().entries()}
    assert states == {"A": TaskState.DONE, "B": TaskState.CANCELLED}


def test_unknown_id_returns_error(cli, capsys):
    """Un identifiant inconnu donne un message clair et le code 1."""
    cli("add", "A")
    code, _ = cli("done", "zzzz")
    assert code == 1
    assert "Aucune entrée" in capsys.readouterr().err


def test_migrate_commands(cli):
    """migrate, migrate-day et migrate-month déplacent les tâches."""
    cli("add", "A", "--date", DAY)
    code, out = cli("migrate", cli.first_id("A")[:8])
    assert "06/12/2026" in out
    cli("add", "B", "--date", "2026-12-06")
    code, out = cli("migrate-day", "--from", "2026-12-06",
                    "--to", "2026-12-08")
    assert "2 tâche(s)" in out
    code, out = cli("migrate-month", "2026-12")
    assert "2 tâche(s)" in out
    journal = cli.journal()
    assert len(journal.monthly_log(2027, 1)) == 2


def test_schedule_future_and_open_month(cli):
    """schedule, future et open-month gèrent le Future Log."""
    cli("add", "Impôts", "--date", DAY)
    code, out = cli("schedule", cli.first_id("Impôts")[:8], "2027-05")
    assert "Mai 2027" in out
    assert "## Mai 2027" in cli("future")[1]
    assert "1 tâche(s)" in cli("open-month", "2027-05")[1]


def test_views(cli):
    """month, index et pending affichent les pages."""
    cli("add", "○ 09:00 Partiel", "--date", "2026-12-10")
    cli("add", "Réviser", "--date", "2026-12-09")
    assert "10 J  ○ 09:00 Partiel" in cli("month", "2026-12")[1]
    assert cli("month")[0] == 0  # mois courant par défaut
    assert "Jour       09/12/2026" in cli("index")[1]
    assert "• Réviser  (09/12/2026)" in cli("pending")[1]


def test_collections(cli):
    """create, add --collection, list, show, delete."""
    cli("collection", "create", "Lectures", "--desc", "livres")
    cli("add", "• Clean Code", "--collection", "Lectures")
    assert "Lectures (1 entrées)" in cli("collection", "list")[1]
    assert "• Clean Code" in cli("collection", "show", "Lectures")[1]
    assert cli("collection", "delete", "Lectures")[0] == 0
    assert cli("collection", "show", "Lectures")[0] == 1


def test_search_command(cli):
    """search combine les filtres ; --overdue liste les retards."""
    cli("add", "* Rendre le projet", "--date", DAY,
        "--deadline", "2026-12-01")
    cli("add", "- note sur le projet", "--date", DAY)
    out = cli("search", "-k", "projet", "--type", "task")[1]
    assert out.startswith("1 résultat(s)")
    out = cli("search", "--sig", "*", "--state", "todo", "--from", DAY,
              "--to", DAY)[1]
    assert "Rendre le projet" in out
    assert "1 résultat(s)" in cli("search", "--overdue")[1]


def test_export_commands(cli, tmp_path):
    """export day/month/all, à l'écran ou dans un fichier."""
    cli("add", "Tâche", "--date", DAY)
    assert "## 05/12/2026" in cli("export", "day", DAY)[1]
    assert cli("export", "day", "2026-01-01")[0] == 1
    assert "# Décembre 2026" in cli("export", "month", "2026-12")[1]
    target = tmp_path / "journal.md"
    code, out = cli("export", "all", "-o", str(target))
    assert code == 0 and target.read_text(encoding="utf-8").startswith(
        "# Bullet Journal")


def test_stats_command(cli):
    """stats affiche le bilan et les tâches chroniques."""
    cli("add", "Lire", "--date", DAY)
    for day in ("2026-12-06", "2026-12-07", "2026-12-08"):
        task_id = [t for t in cli.journal().pending_tasks()][0].id
        cli("migrate", task_id, "--to", day)
    out = cli("stats", "2026-12")[1]
    assert "Bilan — Décembre 2026" in out
    assert "reportées 3 fois ou plus" in out and "(3×)" in out
    assert "Bilan du journal" in cli("stats")[1]


def test_review_assistant(cli):
    """review traite chaque tâche selon la réponse de l'utilisateur."""
    for name in ("Finie", "Reportée", "Planifiée", "Abandonnée", "Ignorée"):
        cli("add", name, "--date", DAY)
    answers = ["x", "t", "m", "p", "2026-13", "p", "2027-03", "a", "s"]
    code, out = cli("review", "--date", DAY, answers=answers)
    assert code == 0
    assert "Choix non reconnu" in out and "Erreur" in out
    states = {t.name: t.state for t in cli.journal().daily_log(
        date(2026, 12, 5))}
    assert states == {"Finie": TaskState.DONE,
                      "Reportée": TaskState.MIGRATED,
                      "Planifiée": TaskState.SCHEDULED,
                      "Abandonnée": TaskState.CANCELLED,
                      "Ignorée": TaskState.TODO}


def test_review_quit_and_warning(cli):
    """q arrête la revue ; une tâche souvent reportée est signalée."""
    cli("add", "Vieille tâche", "--date", "2026-12-03")
    for day in ("2026-12-04", "2026-12-05"):
        task_id = cli.journal().pending_tasks()[0].id
        cli("migrate", task_id, "--to", day)
    cli("add", "Autre", "--date", DAY)
    code, out = cli("review", "--date", DAY, answers=["q"])
    assert "Déjà reportée 2 fois" in out
    assert len(cli.journal().pending_tasks()) == 2


def test_review_nothing_to_do(cli):
    """Sans tâche à faire, la revue s'arrête tout de suite."""
    assert "Aucune tâche" in cli("review", "--date", DAY)[1]


def test_corrupted_file_is_reported(cli, capsys):
    """Un fichier corrompu donne une erreur claire, sans plantage."""
    cli.path.write_text("{oups", encoding="utf-8")
    assert cli("today")[0] == 1
    assert "Impossible de lire" in capsys.readouterr().err


def test_main_uses_stdout_by_default(tmp_path, capsys):
    """Sans flux fourni, la CLI écrit sur la sortie standard."""
    assert main(["--file", str(tmp_path / "j.json"), "index"]) == 0
    assert "# Index" in capsys.readouterr().out
