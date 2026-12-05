# ADR 0002 — Identifiants UUID

* **Statut** : acceptée
* **Date** : 2026-11-23

## Contexte

Le sujet précise qu'une tâche peut porter le même nom qu'une autre, ou
réapparaître de jour en jour par migration. Le nom ne peut donc pas servir
d'identifiant.

## Décision

Chaque entrée reçoit à sa création un identifiant `uuid4().hex`
(32 caractères hexadécimaux), en lecture seule. Il est conservé lors de la
sauvegarde et du rechargement. La recherche par nom (`find_by_name`) reste
une facilité qui retourne *toutes* les homonymes. En ligne de commande, un
début d'identifiant suffit (`Journal.find`), avec une erreur claire s'il
est ambigu.

## Options écartées

* **Compteur entier** : il faudrait le sauvegarder et le synchroniser, et
  deux journaux fusionnés auraient des doublons.
* **Le nom** : non unique par nature.

## Conséquences

Un projet de référence étudié (application web de Bullet Journal en
JavaScript) assignait un identifiant jamais initialisé : les mises à jour
ne retrouvaient pas les bonnes entrées. Les tests vérifient ici que deux
entrées de même nom ont des identifiants différents.
