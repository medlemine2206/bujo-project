# ADR 0005 — Symboles par polymorphisme

* **Statut** : acceptée
* **Date** : 2026-11-23

## Décision

`Entry` est une classe abstraite avec une propriété abstraite `symbol` et
une méthode `render()`. Chaque sous-classe définit son symbole (`•`, `×`,
`>`, `<` selon l'état pour une tâche, `○` pour un événement, `–` pour une
note). Les pages affichent leurs entrées avec `entry.render()` sans jamais
tester leur type.

Seule `Task` possède un état et des transitions, centralisées dans
`_transition()` : la règle « seule une tâche à faire peut changer d'état »
n'est écrite qu'une fois.

## Conséquences

* Migrer une note ou un événement est impossible par construction
  (`InvalidTransitionError`).
* La saisie rapide (`bujo.parser`) fait l'opération inverse : elle lit les
  symboles pour créer la bonne entrée.
