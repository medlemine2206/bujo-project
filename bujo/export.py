"""Export d'un log, d'un mois ou du journal entier au format Markdown.

Le Markdown se lit tel quel dans un éditeur de texte et s'affiche joliment
sur GitHub : les tâches abandonnées (``~~nom~~``) y apparaissent barrées.
"""

from __future__ import annotations

from collections.abc import Iterable
from os import PathLike
from pathlib import Path
from typing import Union

from bujo.entries import Entry
from bujo.journal import Journal
from bujo.logs import BaseLog, FutureLog, month_label

_LEGEND = (
    "> Légende : • à faire · × terminée · > migrée · < planifiée · "
    "~~barrée~~ abandonnée · ○ événement · – note · * priorité · ! idée"
)


def _md_lines(entries: Iterable[Entry]) -> list[str]:
    """Transforme des entrées en éléments de liste Markdown."""
    lines = []
    for entry in entries:
        line = entry.render()
        # Un « * » en début de ligne serait lu comme une sous-liste
        # Markdown : on l'échappe pour garder le signifiant de priorité.
        if line.startswith("*"):
            line = "\\" + line
        lines.append(f"- {line}")
        if entry.description:
            lines.append(f"  - *{entry.description}*")
    return lines


def log_to_markdown(log: BaseLog) -> str:
    """Convertit une page (jour, mois, collection, futur) en Markdown."""
    lines = [f"## {log.title}", ""]
    if isinstance(log, FutureLog):
        for year, month in log.months():
            lines += [f"### {month_label(year, month)}", ""]
            lines += _md_lines(log.entries_for(year, month))
            lines.append("")
    else:
        lines += _md_lines(log) or ["*(page vide)*"]
    return "\n".join(lines).rstrip() + "\n"


def month_to_markdown(journal: Journal, year: int, month: int) -> str:
    """Exporte un mois complet : Monthly Log puis chaque Daily Log du mois."""
    parts = [f"# {month_label(year, month)}", "", _LEGEND, ""]
    monthly = journal.monthly_logs.get((year, month))
    if monthly is not None and len(monthly):
        parts.append(log_to_markdown(monthly))
    for day, log in sorted(journal.daily_logs.items()):
        if (day.year, day.month) == (year, month) and len(log):
            parts.append(log_to_markdown(log))
    return "\n".join(parts).rstrip() + "\n"


def journal_to_markdown(journal: Journal) -> str:
    """Exporte tout le journal : index puis toutes les pages non vides."""
    parts = ["# Bullet Journal", "", _LEGEND, "", "```",
             journal.render_index(), "```", ""]
    parts += [log_to_markdown(page) for page in journal.pages() if len(page)]
    return "\n".join(parts).rstrip() + "\n"


def write_markdown(text: str, path: Union[str, PathLike[str]]) -> Path:
    """Écrit un export Markdown (UTF-8) et retourne le chemin du fichier."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target
