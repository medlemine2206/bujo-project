# ADR 0003 — Sauvegarde en JSON, pas en pickle

* **Statut** : acceptée
* **Date** : 2026-12-05

## Contexte

Un journal personnel contient des données privées. Il faut le sauvegarder
de façon sûre et lisible.

## Décision

* Format **JSON** avec un champ `format` et un numéro de `version`.
* Chaque objet sait se convertir (`to_dict`) et se reconstruire
  (`from_dict`) ; un registre de classes (`Entry._registry`, rempli par
  `__init_subclass__`) choisit la bonne classe selon le champ `type`.
* Toutes les données relues sont **validées** ; une erreur lève
  `StorageError` avec un message clair.
* **Écriture atomique** : fichier temporaire dans le même dossier, puis
  `os.replace`. L'ancienne version est copiée dans `.bak`.
* Fichier en droits `0o600` et taille maximale à la lecture (50 Mo).

## Options écartées

* **pickle** : charger un fichier pickle peut exécuter du code arbitraire.
* **Base SQL** : plus lourd que nécessaire pour un journal personnel ;
  envisageable plus tard grâce à la séparation `to_dict` / stockage.

## Conséquences

Le fichier se lit et se corrige à la main. Un fichier corrompu ne fait
jamais planter l'application : la CLI affiche une erreur et s'arrête.
