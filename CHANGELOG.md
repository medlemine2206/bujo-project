# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/),
versions selon [SemVer](https://semver.org/lang/fr/).

## [1.2.0] — 2026-12-11

### Ajouté
- Module `bujo.trackers` : suivi d'habitudes (séries, taux), humeur du
  jour (1 à 5 + note) et sessions de concentration, sauvegardés dans
  `trackers.json`.
- Nouvelle interface, entièrement redessinée, avec mode clair / sombre :
  vues Semaine, Tableau (par état), Habitudes (grille + historique),
  Focus (minuteur Pomodoro), Humeur (graphique sur 30 jours) et
  Statistiques (graphiques).
- Code de l'interface découpé en `ui.py` (composants) et `views.py` (pages).

## [1.1.0] — 2026-12-05

### Ajouté
- Profil de l'utilisateur (`bujo.profile`) : prénom, type de profil
  (étudiant, enseignant, administration, alternant/salarié, personnel),
  objectifs, collections de départ.
- 20 modèles d'entrées (`bujo.templates`) : séance de révision, préparer
  un examen, préparer un cours (ING1…), corriger des copies, planifier une
  réunion, suivi de dossier, livrable, liste de courses…
- Interface : questionnaire au premier lancement, onglet « Modèles » selon
  le profil, calendrier cliquable (un clic ouvre le Daily Log du jour),
  bouton pour masquer ou afficher le menu.

## [1.0.0] — 2026-12-05

### Ajouté
- Niveau 3 : Future Log (`schedule_task`, `add_future_task`, `open_month`,
  capacité par mois), collections, index, sauvegarde JSON sûre (écriture
  atomique, `.bak`, validation), export Markdown, recherche multi-critères
  sans accents, tâches en retard.
- Saisie rapide en rapid logging (`quick_add`, module `parser`).
- Événements avec heure de fin, tâches avec date limite.
- Statistiques : chaîne de migration, tâches chroniques, bilan.
- Commande `bujo` (argparse) avec assistant de migration `bujo review`.
- Interface graphique Streamlit, Dockerfile.
- Documentation Sphinx, décisions d'architecture (ADR).
- Packaging `pyproject.toml` (`bujo-cytech`), pipeline de publication
  PyPI sur tag, publication de la documentation sur GitHub Pages.

### Modifié
- Messages d'erreur de transition en français lisible.
- CI : Python 3.10 à 3.12, seuil de couverture à 90 %, construction de la
  documentation et du paquet.

## [0.2.0] — 2026-12-04

### Ajouté
- Niveau 2 : `migrate_task`, `migrate_day`, `migrate_month`, signifiants
  sur les événements, tests complets (couverture 100 %).

## [0.1.0] — 2026-11-29

### Ajouté
- Niveau 1 : entrées (tâche, événement, note), cycle de vie, Daily et
  Monthly Logs, journalisation, exceptions, CI.
