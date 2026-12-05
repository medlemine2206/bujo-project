"""Démonstration complète de la bibliothèque bujo.

Lancement depuis la racine du dépôt ::

    pip install -e .        # une seule fois
    python examples/demo.py

Le script remplit un journal sur décembre 2026, montre chaque
fonctionnalité, puis écrit :

* ``logs/debug.log`` et ``logs/errors.log`` (fichiers de log du rendu) ;
* ``examples/journal_demo.json`` (sauvegarde) ;
* ``examples/decembre_2026.md`` (export Markdown).
"""

from datetime import date, time
from pathlib import Path

from bujo import BujoError, Journal, Signifier, setup_logging
from bujo.export import month_to_markdown, write_markdown
from bujo.search import search
from bujo.stats import migration_count, render_summary, summary

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent


def main() -> None:
    """Déroule le scénario de démonstration."""
    setup_logging(ROOT / "logs")
    journal = Journal(future_capacity=8)

    # Niveau 1 : tâches, événements, notes.
    d5, d6, d7 = date(2026, 12, 5), date(2026, 12, 6), date(2026, 12, 7)
    projet = journal.add_task("Rendre le projet", "dépôt GitHub public", d5,
                              Signifier.PRIORITY, deadline=date(2026, 12, 15))
    journal.quick_add("○ 14:00-15:30 Réunion binôme", d5)
    journal.quick_add("! – Idée : statistiques de migration", d5)
    lire = journal.quick_add("• Lire le cours de mémoire", d5)
    journal.complete_task(lire.id)
    sport = journal.quick_add("• Aller au sport", d5)
    journal.cancel_task(sport.id)

    # Niveau 2 : migration d'un jour à l'autre, puis d'un mois au suivant.
    projet = journal.migrate_task(projet.id, d6)
    journal.migrate_day(d6, d7)
    journal.add_event("Soutenance", date(2026, 12, 16), time(9))

    # Niveau 3 : Future Log, collections, recherche, statistiques.
    journal.add_future_task("Préparer le stage", 2027, 3,
                            today=date(2026, 12, 5))
    journal.create_collection("Lectures", "livres conseillés")
    journal.quick_add("• Clean Code", collection="Lectures")
    journal.quick_add("• Fluent Python", collection="Lectures")

    print(journal.daily_log(d5).render(show_descriptions=True))
    print()
    print(journal.month_view(2026, 12))
    print()
    print(journal.future_log.render())
    print()
    print(journal.render_index())
    print()
    print("Recherche « projet » :",
          [e.render() for e in search(journal, keyword="projet")])
    current = journal.pending_tasks()[0]
    print(f"« {current.name} » a été reportée "
          f"{migration_count(journal, current.id)} fois.")
    print()
    print(render_summary(summary(journal), "Bilan de décembre"))

    # Une erreur volontaire, pour montrer errors.log.
    try:
        journal.complete_task(lire.id)
    except BujoError as exc:
        print(f"\nErreur attendue : {exc}")

    journal.save(HERE / "journal_demo.json")
    write_markdown(month_to_markdown(journal, 2026, 12),
                   HERE / "decembre_2026.md")
    print("\nFichiers écrits : examples/journal_demo.json, "
          "examples/decembre_2026.md, logs/*.log")


if __name__ == "__main__":
    main()
