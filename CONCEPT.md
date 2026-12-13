# Concept du projet — Bibliothèque Python « bujo »

## 1. L'idée en une phrase

Un **journal** contient des **logs** (pages datées : jour, mois, futur) et des
**collections** (pages thématiques). Chaque page contient des **entrées**
(tâches, événements, notes). Les tâches ont un **cycle de vie** dont le geste
central est la **migration**.

## 2. Modèle objet

```
                    Entry  (classe abstraite)
        id, name, description, created_at, log_date, signifier
        symbol (abstrait), to_dict(), from_dict()
              ┌───────────┼───────────┐
             Task       Event        Note
           + state     + date       (rien de plus,
           + complete()  + time      ne peut pas être
           + migrate()               migrée ni terminée)
           + schedule()
           + cancel()

    BaseLog (abstraite) ── contient des Entry (dict id -> Entry)
        ├── DailyLog    (une date précise)
        ├── MonthlyLog  (année + mois)
        └── FutureLog   (niveau 3)

    Collection ── page libre nommée (niveau 3)

    Journal ── point d'entrée de l'API
        daily_logs   : dict[date, DailyLog]
        monthly_logs : dict[(année, mois), MonthlyLog]
        collections  : dict[str, Collection]
        index        : où trouver chaque entrée (id -> log)
```

## 3. Cycle de vie d'une tâche (machine à états)

```
                    complete()
        TODO ─────────────────────► DONE
         │  \
         │   \ migrate()            (une copie TODO est créée
         │    └───────────────────► MIGRATED   dans le log cible)
         │
         ├── schedule() ──────────► SCHEDULED  (part dans le Future Log)
         │
         └── cancel() ────────────► CANCELLED
```

Règle : **seule une tâche TODO peut changer d'état.** Toute autre transition
lève `InvalidTransitionError` (ex. terminer une tâche abandonnée).
Une `Note` ou un `Event` qu'on tente de migrer lève aussi une erreur.

### Décision de conception : la migration crée une NOUVELLE tâche

Dans un vrai BuJo, on barre l'ancienne ligne (`>`) et on la réécrit ailleurs.
On reproduit ça : l'ancienne tâche passe en `MIGRATED` (on garde l'historique),
et une nouvelle tâche `TODO` avec un **nouvel id** est créée dans le log cible.
Elle garde un lien `origin_id` vers l'ancienne. C'est pour ça que le sujet
impose un identifiant unique : deux tâches peuvent avoir le même nom.

## 4. Symboles (rapid logging)

| Objet                | Symbole |
|----------------------|---------|
| Task TODO            | `•`     |
| Task DONE            | `×`     |
| Task MIGRATED        | `>`     |
| Task SCHEDULED       | `<`     |
| Task CANCELLED       | `~~nom~~` |
| Event                | `○`     |
| Note                 | `–`     |
| Signifiant PRIORITY  | `*` (préfixe) |
| Signifiant IDEA      | `!` (préfixe) |

Chaque sous-classe sait afficher son propre symbole → **polymorphisme** :
le log fait juste `entry.render()` sans savoir de quel type il s'agit.

## 5. Découpage en modules

| Module                    | Rôle                                              | Niveau |
|---------------------------|---------------------------------------------------|--------|
| `bujo/exceptions.py`      | Exceptions personnalisées                         | 1      |
| `bujo/entries.py`         | Entry, Task, Event, Note, états, signifiants      | 1      |
| `bujo/logs.py`            | DailyLog, MonthlyLog, FutureLog, Collection       | 1–3    |
| `bujo/journal.py`         | Classe Journal (façade de l'API) + index          | 1–3    |
| `bujo/logging_config.py`  | Logging : `debug.log` + `errors.log`              | 1      |
| `bujo/parser.py`          | Saisie rapide (« * • Rendre le projet »)          | 3      |
| `bujo/storage.py`         | Sauvegarde / chargement JSON sûr                  | 3      |
| `bujo/search.py`          | Recherche multi-critères, tâches en retard        | 3      |
| `bujo/export.py`          | Export Markdown                                   | 3      |
| `bujo/stats.py`           | Bilan, chaîne de migration, tâches chroniques     | 3      |
| `bujo/profile.py`         | Profil de l'utilisateur (questionnaire)           | bonus  |
| `bujo/templates.py`       | Modèles d'entrées selon le profil                 | bonus  |
| `bujo/trackers.py`        | Habitudes, humeur, sessions de concentration      | bonus  |
| `bujo/cli.py`             | Commande `bujo` (argparse) + assistant de revue   | bonus  |
| `app/`                    | Interface Streamlit (`ui.py`, `views.py`)         | bonus  |

## 6. Future Log et collections

```
    Task TODO  ── schedule_task(id, 2027, 3) ──►  Task SCHEDULED  (<)
                                                   + copie TODO dans le Future Log
                                                     (log_date = 01/03/2027, origin_id)

    en mars 2027 : open_month(2027, 3)
        copie du Future Log  ──►  MIGRATED (>)
        + nouvelle tâche TODO dans le Monthly Log de mars
```

Les collections sont des pages libres nommées (`create_collection`), qui
reçoivent des tâches et des notes (`collection="Lectures"`). Un événement
appartient toujours à un jour. L'index (`journal.index()`) liste le Future
Log, les mois, les jours non vides et les collections.

## 7. Avancement

| Niveau | Contenu | État |
|---|---|---|
| 1 | tâches, cycle de vie, 3 types d'entrées, logging, exceptions | ✅ |
| 2 | Daily/Monthly Logs, migration jour/mois, signifiants, affichage | ✅ |
| 3 | Future Log, index, collections, JSON, Markdown, recherche, couverture > 90 % | ✅ (100 %) |
| Bonus | packaging PyPI + CD, CLI, Docker, GUI Streamlit, assistant de migration, stats | ✅ |

Les décisions importantes sont détaillées dans `docs/adr/`.
