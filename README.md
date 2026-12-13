# bujo — Bibliothèque Python de Bullet Journal

[![CI](https://github.com/medlemine2206/bujo-project/actions/workflows/ci.yml/badge.svg)](https://github.com/medlemine2206/bujo-project/actions/workflows/ci.yml)

Bibliothèque Python pour tenir un **Bullet Journal** : tâches, événements et
notes, rangés en Daily Logs, Monthly Logs, Future Log et collections, avec le
geste central de la méthode : la **migration** des tâches non terminées.

* aucune dépendance (bibliothèque standard uniquement) ;
* 317 tests, **100 % de couverture** ;
* une commande `bujo` et une interface graphique Streamlit en bonus.

Projet de génie logiciel — CY Tech, 2026. Le modèle objet et les choix de
conception sont expliqués dans [CONCEPT.md](CONCEPT.md) et dans les
[décisions d'architecture](docs/adr/).

## Installation

```bash
git clone https://github.com/medlemine2206/bujo-project.git
cd bujo-project
conda env create -f environment.yml
conda activate bujo
pip install -e .
```

`pip install -e .` installe la bibliothèque en mode éditable et ajoute la
commande `bujo`. Une fois publiée : `pip install bujo-cytech`.

## Utilisation de la bibliothèque

```python
from datetime import date, time
from bujo import Journal, Signifier, setup_logging

setup_logging("logs")                 # logs/debug.log et logs/errors.log
journal = Journal()

# Niveau 1 : tâches, événements, notes
tache = journal.add_task("Rendre le projet", "dépôt GitHub",
                         signifier=Signifier.PRIORITY,
                         deadline=date(2026, 12, 15))
journal.add_event("Réunion", date.today(), time(14), end_time=time(15, 30))
journal.quick_add("! – Idée : assistant de migration")   # saisie rapide
lire = journal.add_task("Lire le cours", day=date(2026, 12, 5))
journal.complete_task(tache.id)        # ou cancel_task, delete_entry
print(journal.pending_tasks())

# Niveau 2 : migration
nouvelle = journal.migrate_task(lire.id, date(2026, 12, 6))
journal.migrate_day(date(2026, 12, 6), date(2026, 12, 7))
journal.migrate_month(2026, 12)
print(journal.daily_log().render())    # affichage en rapid logging
print(journal.month_view(2026, 12))    # calendrier + tâches du mois

# Niveau 3 : Future Log, collections, index, sauvegarde, export, recherche
stage = journal.add_task("Préparer le stage", day=date(2026, 12, 5))
journal.schedule_task(stage.id, 2027, 3)
journal.create_collection("Lectures")
journal.quick_add("• Clean Code", collection="Lectures")
print(journal.render_index())
journal.save("journal.json")
journal = Journal.load("journal.json")
```

```python
from bujo.search import search
from bujo.export import month_to_markdown, write_markdown
from bujo.stats import summary, render_summary, chronic_tasks

search(journal, kind="task", state="todo", signifier="*", keyword="projet")
write_markdown(month_to_markdown(journal, 2026, 12), "decembre.md")
print(render_summary(summary(journal)))
chronic_tasks(journal)   # tâches reportées 3 fois ou plus
```

Un scénario complet est dans [`examples/demo.py`](examples/demo.py)
(`python examples/demo.py`). Il produit les fichiers de log de
[`logs/`](logs/) et l'export [`examples/decembre_2026.md`](examples/decembre_2026.md).

### Symboles du rapid logging

| Symbole | Signification | Saisie rapide |
|---|---|---|
| `•` | tâche à faire | `•` ou `.` (ou rien) |
| `×` | tâche terminée | |
| `>` | tâche migrée | |
| `<` | tâche planifiée (Future Log) | |
| `~~tâche~~` | tâche abandonnée | |
| `○` | événement | `○` ou `o`, puis `14:00` ou `14:00-15:30` |
| `–` | note | `–` ou `-` |
| `*` / `!` | signifiants priorité / idée | en tête de ligne |

## Ligne de commande

```bash
bujo add "* • Rendre le projet" --desc "avant minuit" --deadline 2026-12-15
bujo add "○ 14:00-15:30 Réunion binôme"
bujo today                     # affiche le jour avec des identifiants courts
bujo done 3f2a                 # quelques caractères de l'id suffisent
bujo migrate 3f2a --to demain
bujo review                    # assistant de fin de journée
bujo month 2026-12
bujo schedule 3f2a 2027-03
bujo search -k projet --state todo
bujo export month 2026-12 -o decembre.md
bujo stats
bujo --help
```

Le journal est enregistré dans `~/.bujo/journal.json` (modifiable avec
`--file` ou `BUJO_FILE`).

## Interface graphique (bonus)

```bash
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

Au premier lancement, un questionnaire demande le prénom, le profil
(étudiant, enseignant, administration, alternant, usage personnel) et les
objectifs : l'accueil, les **modèles** proposés et les collections de départ
en dépendent. L'interface propose ensuite :

| Page | Contenu |
|---|---|
| Aujourd'hui | saisie rapide ou par modèle, Daily Log avec boutons Fait / Demain / Abandon, calendrier cliquable, habitudes et humeur du jour |
| Semaine | les 7 jours côte à côte |
| Tableau | les tâches par état (à faire, terminées, reportées, abandonnées) |
| Mois | calendrier cliquable et tâches du mois, migration du mois |
| Habitudes | grille de la semaine, séries, historique sur 8 semaines |
| Focus | minuteur Pomodoro, sessions enregistrées par tâche |
| Humeur | humeur du jour et courbe sur 30 jours |
| Statistiques | graphiques des tâches, tâches qui traînent, concentration |
| Future Log, Collections, Recherche | comme dans la bibliothèque |

Un interrupteur passe en **mode sombre**, et le menu peut être masqué.

```python
from datetime import date
from bujo.profile import UserProfile
from bujo.templates import TEMPLATES
from bujo.trackers import Trackers

prof = UserProfile("Léa", "teacher", groups=["ING1"])
prof.setup(journal)                      # crée la collection « Classe ING1 »
TEMPLATES["prepare_class"].apply(journal, subject="Python", group="ING1")

trackers = Trackers()
trackers.add_habit("Lire 20 minutes")
trackers.toggle("Lire 20 minutes", date.today())
trackers.set_mood(date.today(), 4, "bonne journée")
```

## Docker (bonus)

```bash
docker build -t bujo .
docker run --rm -v bujo-data:/data bujo add "* • Tester Docker"
docker run --rm -v bujo-data:/data bujo today
```

## Qualité

```bash
flake8 bujo tests app examples      # PEP 8
pydocstyle bujo app examples        # docstrings
pytest --cov=bujo                   # tests + couverture (minimum 90 %)
sphinx-build -b html docs docs/_build/html   # documentation
```

Le pipeline GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)) lance ces
vérifications à chaque push, sur Python 3.10, 3.11 et 3.12. Il construit
aussi la documentation et le paquet.

## Documentation

La documentation Sphinx (guide, référence de l'API, décisions
d'architecture) se construit avec la commande ci-dessus. Elle est publiée
sur GitHub Pages par [`docs.yml`](.github/workflows/docs.yml) (à activer
une fois : *Settings → Pages → Source : GitHub Actions*).

## Publication sur PyPI (pipeline CD)

1. Créer un compte sur [TestPyPI](https://test.pypi.org) et sur
   [PyPI](https://pypi.org), puis un jeton d'API sur chacun.
2. Les ajouter dans *Settings → Secrets and variables → Actions* sous les
   noms `TEST_PYPI_API_TOKEN` et `PYPI_API_TOKEN` (jamais dans le code).
3. Mettre à jour `__version__` dans `bujo/__init__.py` et `CHANGELOG.md`.
4. Créer et pousser un tag de la même version :

   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

Le workflow [`publish.yml`](.github/workflows/publish.yml) vérifie que le
tag correspond à la version, relance les tests, construit le paquet, le
publie sur TestPyPI, puis sur PyPI.

Pour tester l'installation dans un environnement vierge :

```bash
python -m venv /tmp/test && /tmp/test/bin/pip install \
  --index-url https://test.pypi.org/simple/ bujo-cytech
```

## Structure

```
bujo/
  entries.py      Entry (abstraite), Task, Event, Note
  logs.py         DailyLog, MonthlyLog, FutureLog, Collection
  journal.py      Journal : API principale, index, migration
  parser.py       saisie rapide
  storage.py      sauvegarde JSON
  search.py       recherche
  export.py       export Markdown
  stats.py        statistiques
  cli.py          commande bujo
  exceptions.py   exceptions personnalisées
  logging_config.py
app/              interface Streamlit
docs/             documentation Sphinx + ADR
examples/         démonstration
logs/             fichiers de log produits par la démonstration
tests/            tests pytest
```

## Contribuer

Voir [CONTRIBUTING.md](CONTRIBUTING.md) : une branche par fonctionnalité,
fusion par Pull Request relue par l'autre membre du binôme.

## Auteurs

Mohamed Lemine Ahmed Jeddou et Rayan Elorf — licence MIT.
