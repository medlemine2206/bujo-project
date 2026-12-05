# ADR 0001 — La migration crée une nouvelle tâche

* **Statut** : acceptée
* **Date** : 2026-12-04

## Contexte

Migrer, c'est reporter une tâche non terminée vers un autre jour ou un
autre mois. On pouvait soit *déplacer* la tâche (changer sa date), soit
faire comme sur papier : barrer l'ancienne ligne (`>`) et la réécrire
ailleurs.

## Décision

L'ancienne tâche passe à l'état `MIGRATED` et reste dans son log. Une
**nouvelle** tâche `TODO`, avec un **nouvel identifiant**, est créée dans le
log cible. Elle garde un lien `origin_id` vers l'ancienne. Nom,
description, signifiant et date limite sont recopiés. La planification
dans le Future Log suit la même règle (`SCHEDULED`, symbole `<`).

On refuse de migrer vers une date passée ou le même jour : migrer, c'est
reporter.

## Conséquences

* L'historique est conservé : un log passé montre ce qui a été reporté.
* On peut remonter la chaîne `origin_id` et compter les reports
  (`bujo.stats.migration_count`), puis repérer les tâches « chroniques ».
* Plusieurs tâches peuvent porter le même nom : l'identifiant unique est
  indispensable (voir ADR 0002).
