Ligne de commande et interface graphique
========================================

La commande ``bujo``
--------------------

Le journal est enregistré dans ``~/.bujo/journal.json`` (ou dans le fichier
indiqué par ``--file`` ou ``$BUJO_FILE``). Les identifiants peuvent être
abrégés : les premiers caractères suffisent.

.. code-block:: text

   bujo add "* • Rendre le projet" --desc "avant minuit" --deadline 2026-12-15
   bujo add "○ 14:00-15:30 Réunion binôme" --date demain
   bujo today                    # Daily Log du jour, avec les identifiants
   bujo done 3f2a                # terminer
   bujo cancel 3f2a              # abandonner
   bujo migrate 3f2a --to demain
   bujo migrate-day --from 2026-12-05 --to 2026-12-06
   bujo migrate-month 2026-12
   bujo schedule 3f2a 2027-03    # planifier dans le Future Log
   bujo open-month 2027-03
   bujo review                   # assistant de fin de journée
   bujo month 2026-12            # calendrier + tâches du mois
   bujo future | bujo index | bujo pending
   bujo collection create Lectures
   bujo add "• Clean Code" --collection Lectures
   bujo search -k projet --type task --state todo --sig "*"
   bujo search --overdue
   bujo export month 2026-12 -o decembre.md
   bujo stats 2026-12

L'assistant de migration
~~~~~~~~~~~~~~~~~~~~~~~~

``bujo review`` reprend le geste central de la méthode : pour chaque tâche
non terminée du jour, il demande de la terminer, la migrer au lendemain, la
planifier, l'abandonner ou la sauter. Une tâche déjà reportée plusieurs
fois est signalée.

Interface graphique
-------------------

.. code-block:: bash

   pip install streamlit
   streamlit run app/streamlit_app.py

Vues : jour (saisie rapide et boutons ×, >, ~~), mois, Future Log,
collections, recherche, statistiques et index. L'interface utilise le même
fichier que la ligne de commande.
