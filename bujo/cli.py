"""Interface en ligne de commande : ``bujo``.

Exemples ::

    bujo add "* • Rendre le projet" --desc "avant minuit"
    bujo add "○ 14:00-15:30 Réunion binôme"
    bujo today
    bujo done 3f2a
    bujo migrate 3f2a --to demain
    bujo review                 # assistant de fin de journée
    bujo month 2026-12
    bujo search -k projet --state todo
    bujo export month 2026-12 -o decembre.md

Le journal est sauvegardé dans ``~/.bujo/journal.json`` (modifiable avec
``--file`` ou la variable d'environnement ``BUJO_FILE``). Les identifiants
peuvent être abrégés : les premiers caractères suffisent.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Optional, TextIO

from bujo import __version__
from bujo.entries import Task, TaskState
from bujo.exceptions import BujoError
from bujo.export import (journal_to_markdown, log_to_markdown,
                         month_to_markdown, write_markdown)
from bujo.journal import Journal
from bujo.logging_config import setup_logging
from bujo.logs import BaseLog, month_label
from bujo.search import overdue_tasks, search
from bujo.stats import (chronic_tasks, migration_count, render_summary,
                        summary)
from bujo.storage import load_or_create, save_journal

DEFAULT_FILE = Path.home() / ".bujo" / "journal.json"

_RELATIVE_DAYS = {"aujourd'hui": 0, "aujourdhui": 0, "today": 0,
                  "demain": 1, "tomorrow": 1, "hier": -1, "yesterday": -1}


# --- Conversion des arguments --------------------------------------------
def parse_day(value: str) -> date:
    """Convertit ``2026-12-05``, ``aujourd'hui``, ``demain`` ou ``hier``."""
    key = value.strip().lower()
    if key in _RELATIVE_DAYS:
        return date.today() + timedelta(days=_RELATIVE_DAYS[key])
    try:
        return date.fromisoformat(key)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"date invalide : {value!r} (format AAAA-MM-JJ)") from None


def parse_month(value: str) -> tuple[int, int]:
    """Convertit ``2026-12`` en ``(2026, 12)``."""
    try:
        year, month = (int(part) for part in value.split("-"))
        date(year, month, 1)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"mois invalide : {value!r} (format AAAA-MM)") from None
    return year, month


# --- Construction du parseur ---------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    """Construit le parseur d'arguments de la commande ``bujo``."""
    parser = argparse.ArgumentParser(
        prog="bujo", description="Bullet Journal en ligne de commande.")
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    parser.add_argument("--file", type=Path, default=None,
                        help="fichier du journal (défaut : $BUJO_FILE ou "
                             "~/.bujo/journal.json)")
    sub = parser.add_subparsers(dest="command", required=True,
                                metavar="COMMANDE")

    p = sub.add_parser("add", help="ajouter une entrée en rapid logging")
    p.add_argument("text", nargs="+",
                   help='ex. "* • Réviser", "○ 14:00 Réunion", "– Note"')
    p.add_argument("--date", type=parse_day, default=None)
    p.add_argument("--desc", default="", help="description")
    p.add_argument("--deadline", type=parse_day, default=None,
                   help="date limite (tâches uniquement)")
    p.add_argument("--collection", default=None)

    p = sub.add_parser("today", help="afficher le Daily Log du jour")
    p.add_argument("--date", type=parse_day, default=None)
    p.add_argument("--details", action="store_true",
                   help="afficher les descriptions")

    p = sub.add_parser("month", help="afficher un mois (calendrier + tâches)")
    p.add_argument("month", type=parse_month, nargs="?", default=None)

    sub.add_parser("future", help="afficher le Future Log")
    sub.add_parser("index", help="afficher l'index du journal")
    sub.add_parser("pending", help="lister toutes les tâches à faire")

    for name, helptext in (("done", "terminer une tâche"),
                           ("cancel", "abandonner une tâche"),
                           ("delete", "supprimer une entrée")):
        sub.add_parser(name, help=helptext).add_argument("id")

    p = sub.add_parser("migrate", help="migrer une tâche vers un autre jour")
    p.add_argument("id")
    p.add_argument("--to", type=parse_day, default=None,
                   help="jour cible (défaut : lendemain de la tâche)")

    p = sub.add_parser("migrate-day",
                       help="migrer les tâches à faire d'un jour")
    p.add_argument("--from", dest="source", type=parse_day, default=None,
                   help="jour source (défaut : aujourd'hui)")
    p.add_argument("--to", type=parse_day, default=None,
                   help="jour cible (défaut : lendemain)")

    p = sub.add_parser("migrate-month",
                       help="migrer les tâches à faire vers le mois suivant")
    p.add_argument("month", type=parse_month)

    p = sub.add_parser("schedule", help="planifier une tâche (Future Log)")
    p.add_argument("id")
    p.add_argument("month", type=parse_month)

    p = sub.add_parser("open-month",
                       help="recopier le Future Log dans le Monthly Log")
    p.add_argument("month", type=parse_month)

    p = sub.add_parser("review", help="assistant de migration d'un jour")
    p.add_argument("--date", type=parse_day, default=None)

    p = sub.add_parser("search", help="rechercher des entrées")
    p.add_argument("-k", "--keyword", default=None)
    p.add_argument("--type", dest="kind", choices=["task", "event", "note"])
    p.add_argument("--state", choices=[s.value for s in TaskState])
    p.add_argument("--sig", choices=["*", "!"], help="signifiant")
    p.add_argument("--from", dest="start", type=parse_day, default=None)
    p.add_argument("--to", dest="end", type=parse_day, default=None)
    p.add_argument("--collection", default=None)
    p.add_argument("--overdue", action="store_true",
                   help="uniquement les tâches en retard")

    p = sub.add_parser("collection", help="gérer les collections")
    csub = p.add_subparsers(dest="action", required=True, metavar="ACTION")
    c = csub.add_parser("create", help="créer une collection")
    c.add_argument("name")
    c.add_argument("--desc", default="")
    csub.add_parser("list", help="lister les collections")
    c = csub.add_parser("show", help="afficher une collection")
    c.add_argument("name")
    c = csub.add_parser("delete", help="supprimer une collection")
    c.add_argument("name")

    p = sub.add_parser("export", help="exporter en Markdown")
    esub = p.add_subparsers(dest="scope", required=True, metavar="PORTÉE")
    e = esub.add_parser("day", help="un jour")
    e.add_argument("date", type=parse_day)
    e = esub.add_parser("month", help="un mois")
    e.add_argument("month", type=parse_month)
    esub.add_parser("all", help="tout le journal")
    for e in esub.choices.values():
        e.add_argument("-o", "--output", type=Path, default=None,
                       help="fichier de sortie (défaut : affichage)")

    p = sub.add_parser("stats", help="bilan et tâches chroniques")
    p.add_argument("month", type=parse_month, nargs="?", default=None)
    return parser


# --- Commandes -------------------------------------------------------------
class _App:
    """Regroupe le journal, la sortie et la saisie pendant une commande."""

    #: Commandes qui ne modifient pas le journal (pas de sauvegarde).
    READ_ONLY = {"today", "month", "future", "index", "pending", "search",
                 "export", "stats"}

    def __init__(self, journal: Journal, out: TextIO,
                 ask: Callable[[str], str]) -> None:
        """Prépare l'application."""
        self.journal = journal
        self.out = out
        self.ask = ask

    def print(self, text: str = "") -> None:
        """Affiche une ligne sur la sortie choisie."""
        print(text, file=self.out)

    def task(self, id_prefix: str) -> Task:
        """Retrouve une tâche à partir d'un identifiant abrégé."""
        return self.journal.get_task(self.journal.find(id_prefix).id)

    def run(self, args: argparse.Namespace) -> None:
        """Exécute la commande demandée."""
        handler = getattr(self, "cmd_" + args.command.replace("-", "_"))
        handler(args)

    def cmd_add(self, args: argparse.Namespace) -> None:
        """Commande ``add``."""
        entry = self.journal.quick_add(" ".join(args.text), args.date,
                                       args.desc, args.collection)
        if args.deadline is not None:
            if not isinstance(entry, Task):
                raise BujoError("Seule une tâche peut avoir une date limite.")
            entry.deadline = args.deadline
        self.print(f"Ajouté [{entry.id[:8]}] {entry.render()}")

    def cmd_today(self, args: argparse.Namespace) -> None:
        """Commande ``today``."""
        day = args.date or date.today()
        log = self.journal.daily_logs.get(day)
        if log is None or not len(log):
            self.print(f"# {day:%d/%m/%Y}\n(rien pour ce jour)")
            return
        self.print(log.render(show_ids=True,
                              show_descriptions=args.details))

    def cmd_month(self, args: argparse.Namespace) -> None:
        """Commande ``month``."""
        year, month = args.month or (date.today().year, date.today().month)
        self.print(self.journal.month_view(year, month, show_ids=True))

    def cmd_future(self, args: argparse.Namespace) -> None:
        """Commande ``future``."""
        self.print(self.journal.future_log.render(show_ids=True))

    def cmd_index(self, args: argparse.Namespace) -> None:
        """Commande ``index``."""
        self.print(self.journal.render_index())

    def cmd_pending(self, args: argparse.Namespace) -> None:
        """Commande ``pending``."""
        tasks = sorted(self.journal.pending_tasks(include_collections=True),
                       key=lambda t: t.log_date)
        self.print("# Tâches à faire")
        for task in tasks:
            page = self.journal.page_of(task.id).title
            self.print(f"[{task.id[:8]}] {task.render()}  ({page})")

    def cmd_done(self, args: argparse.Namespace) -> None:
        """Commande ``done``."""
        task = self.task(args.id)
        self.journal.complete_task(task.id)
        self.print(f"Terminée : {task.render()}")

    def cmd_cancel(self, args: argparse.Namespace) -> None:
        """Commande ``cancel``."""
        task = self.task(args.id)
        self.journal.cancel_task(task.id)
        self.print(f"Abandonnée : {task.render()}")

    def cmd_delete(self, args: argparse.Namespace) -> None:
        """Commande ``delete``."""
        entry = self.journal.delete_entry(self.journal.find(args.id).id)
        self.print(f"Supprimée : {entry.render()}")

    def cmd_migrate(self, args: argparse.Namespace) -> None:
        """Commande ``migrate``."""
        task = self.task(args.id)
        target = args.to or task.log_date + timedelta(days=1)
        new = self.journal.migrate_task(task.id, target)
        self.print(f"Migrée vers le {target:%d/%m/%Y} : "
                   f"[{new.id[:8]}] {new.render()}")

    def cmd_migrate_day(self, args: argparse.Namespace) -> None:
        """Commande ``migrate-day``."""
        source = args.source or date.today()
        target = args.to or source + timedelta(days=1)
        new = self.journal.migrate_day(source, target)
        self.print(f"{len(new)} tâche(s) migrée(s) vers le "
                   f"{target:%d/%m/%Y}.")

    def cmd_migrate_month(self, args: argparse.Namespace) -> None:
        """Commande ``migrate-month``."""
        new = self.journal.migrate_month(*args.month)
        self.print(f"{len(new)} tâche(s) migrée(s) vers le mois suivant.")

    def cmd_schedule(self, args: argparse.Namespace) -> None:
        """Commande ``schedule``."""
        task = self.task(args.id)
        self.journal.schedule_task(task.id, *args.month)
        self.print(f"Planifiée en {month_label(*args.month)} : {task.name}")

    def cmd_open_month(self, args: argparse.Namespace) -> None:
        """Commande ``open-month``."""
        new = self.journal.open_month(*args.month)
        self.print(f"{len(new)} tâche(s) recopiée(s) du Future Log dans "
                   f"{month_label(*args.month)}.")

    def cmd_review(self, args: argparse.Namespace) -> None:
        """Commande ``review`` : décider du sort de chaque tâche à faire.

        C'est le geste central de la méthode : en fin de journée, chaque
        tâche non terminée est terminée, migrée, planifiée ou abandonnée.
        """
        day = args.date or date.today()
        log = self.journal.daily_logs.get(day)
        tasks = log.pending_tasks() if log else []
        if not tasks:
            self.print("Aucune tâche à revoir pour ce jour.")
            return
        self.print(f"Revue du {day:%d/%m/%Y} : {len(tasks)} tâche(s).")
        menu = ("[t]erminée  [m]igrer à demain  [p]lanifier  "
                "[a]bandonner  [s]auter  [q]uitter")
        for task in tasks:
            self.print()
            self.print(task.render())
            count = migration_count(self.journal, task.id)
            if count >= 2:
                self.print(f"  Déjà reportée {count} fois : "
                           "vaut-elle encore la peine ?")
            if not self._review_one(task, day, menu):
                break

    def _review_one(self, task: Task, day: date, menu: str) -> bool:
        """Traite une tâche de la revue ; retourne False pour arrêter."""
        while True:
            choice = self.ask(f"{menu} > ").strip().lower()[:1]
            try:
                if choice == "t":
                    self.journal.complete_task(task.id)
                elif choice == "m":
                    self.journal.migrate_task(task.id,
                                              day + timedelta(days=1))
                elif choice == "p":
                    month = parse_month(self.ask("Mois (AAAA-MM) > "))
                    self.journal.schedule_task(task.id, *month)
                elif choice == "a":
                    self.journal.cancel_task(task.id)
                elif choice == "q":
                    return False
                elif choice != "s":
                    self.print("Choix non reconnu.")
                    continue
            except (BujoError, argparse.ArgumentTypeError) as exc:
                self.print(f"Erreur : {exc}")
                continue
            return True

    def cmd_search(self, args: argparse.Namespace) -> None:
        """Commande ``search``."""
        if args.overdue:
            results = overdue_tasks(self.journal)
        else:
            results = search(self.journal, kind=args.kind, state=args.state,
                             signifier=args.sig, start=args.start,
                             end=args.end, keyword=args.keyword,
                             collection=args.collection)
        self.print(f"{len(results)} résultat(s)")
        for entry in results:
            self.print(f"[{entry.id[:8]}] {entry.log_date:%d/%m/%Y}  "
                       f"{entry.render()}")

    def cmd_collection(self, args: argparse.Namespace) -> None:
        """Commande ``collection`` et ses actions."""
        if args.action == "create":
            created = self.journal.create_collection(args.name, args.desc)
            self.print(f"Collection créée : {created.name}")
        elif args.action == "list":
            for coll in self.journal.collections.values():
                self.print(f"{coll.name} ({len(coll)} entrées)")
        elif args.action == "show":
            self.print(self.journal.collection(args.name).render(
                show_ids=True, show_descriptions=True))
        else:
            removed = self.journal.delete_collection(args.name)
            self.print(f"Collection supprimée : {removed.name}")

    def cmd_export(self, args: argparse.Namespace) -> None:
        """Commande ``export``."""
        if args.scope == "day":
            page: Optional[BaseLog] = self.journal.daily_logs.get(args.date)
            if page is None:
                raise BujoError(f"Aucun Daily Log le {args.date:%d/%m/%Y}.")
            text = log_to_markdown(page)
        elif args.scope == "month":
            text = month_to_markdown(self.journal, *args.month)
        else:
            text = journal_to_markdown(self.journal)
        if args.output is None:
            self.print(text.rstrip())
        else:
            path = write_markdown(text, args.output)
            self.print(f"Export écrit dans {path}")

    def cmd_stats(self, args: argparse.Namespace) -> None:
        """Commande ``stats``."""
        if args.month:
            year, month = args.month
            start = date(year, month, 1)
            end = date(year + month // 12, month % 12 + 1, 1) \
                - timedelta(days=1)
            title = f"Bilan — {month_label(year, month)}"
        else:
            start = end = None
            title = "Bilan du journal"
        self.print(render_summary(summary(self.journal, start, end), title))
        chronic = chronic_tasks(self.journal)
        if chronic:
            self.print("\nTâches reportées 3 fois ou plus :")
            for task in chronic:
                self.print(f"[{task.id[:8]}] {task.render()} "
                           f"({migration_count(self.journal, task.id)}×)")


def journal_path(cli_value: Optional[Path]) -> Path:
    """Choisit le fichier du journal : option, variable d'env., ou défaut."""
    if cli_value is not None:
        return cli_value
    env = os.environ.get("BUJO_FILE")
    return Path(env) if env else DEFAULT_FILE


def main(argv: Optional[Sequence[str]] = None,
         out: Optional[TextIO] = None,
         ask: Callable[[str], str] = input) -> int:
    """Point d'entrée de la commande ``bujo``.

    :param argv: arguments (par défaut ceux de la ligne de commande)
    :param out: flux de sortie (par défaut la sortie standard)
    :param ask: fonction de saisie (remplaçable dans les tests)
    :return: code de sortie (0 = succès, 1 = erreur)
    """
    if out is None:
        out = sys.stdout
        # Sous Windows, une console mal configurée ne sait pas toujours
        # afficher « • » ou « ○ » : on remplace plutôt que de planter.
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    path = journal_path(args.file)
    setup_logging(path.parent / "logs")
    try:
        journal = load_or_create(path)
        _App(journal, out, ask).run(args)
        if args.command not in _App.READ_ONLY:
            save_journal(journal, path)
    except (BujoError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
