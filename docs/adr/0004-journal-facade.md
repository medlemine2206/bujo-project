# ADR 0004 — Le Journal comme façade, avec un index

* **Statut** : acceptée
* **Date** : 2026-11-23

## Décision

L'utilisateur de la bibliothèque passe toujours par `Journal`, qui range
les entrées dans les bonnes pages et tient un **index** `id -> page`.

Structures de données :

| Donnée | Structure | Raison |
|---|---|---|
| entrées d'une page | `dict[id, Entry]` | accès O(1), ordre d'insertion conservé (rapid logging) |
| Daily Logs | `dict[date, DailyLog]` | accès direct par date, tri facile |
| Monthly Logs | `dict[(année, mois), MonthlyLog]` | idem |
| collections | `dict[nom, Collection]` | nom unique |
| index | `dict[id, BaseLog]` | retrouver une entrée sans parcourir les pages |

Les pages sont exposées en lecture seule (`MappingProxyType`) pour que
l'index ne puisse pas être désynchronisé de l'extérieur.

## Conséquences

Ajouter une nouvelle sorte de page (ex. un « weekly log ») ne demande que
d'hériter de `BaseLog` et de l'ajouter au Journal.
