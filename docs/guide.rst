Guide d'utilisation de la bibliothèque
======================================

Toutes les opérations passent par la classe :class:`bujo.journal.Journal`.

Ajouter des entrées
-------------------

.. code-block:: python

   from datetime import date, time
   from bujo import Journal, Signifier

   journal = Journal()
   tache = journal.add_task("Rendre le projet", "dépôt GitHub",
                            day=date(2026, 12, 5),
                            signifier=Signifier.PRIORITY,
                            deadline=date(2026, 12, 15))
   journal.add_event("Réunion", date(2026, 12, 5), time(14),
                     end_time=time(15, 30))
   journal.add_note("Il pleut", day=date(2026, 12, 5))

Ou en **saisie rapide**, comme sur papier :

.. code-block:: python

   journal.quick_add("* • Rendre le projet")     # tâche prioritaire
   journal.quick_add("○ 14:00-15:30 Réunion")    # événement avec créneau
   journal.quick_add("! – Idée d'application")   # note « idée »

========================  =========================
Symbole                   Signification
========================  =========================
``•`` (ou ``.``)          tâche à faire
``×``                     tâche terminée
``>``                     tâche migrée
``<``                     tâche planifiée (Future Log)
``~~nom~~``               tâche abandonnée
``○`` (ou ``o``)          événement
``–`` (ou ``-``)          note
``*`` / ``!``             signifiants priorité / idée
========================  =========================

Cycle de vie d'une tâche
------------------------

Seule une tâche **à faire** peut changer d'état. Toute autre transition
lève :class:`~bujo.exceptions.InvalidTransitionError`.

.. code-block:: python

   journal.complete_task(tache.id)   # ×
   journal.cancel_task(autre.id)     # ~~barrée~~

Migration
---------

.. code-block:: python

   nouvelle = journal.migrate_task(tache.id, date(2026, 12, 6))
   journal.migrate_day(date(2026, 12, 6), date(2026, 12, 7))
   journal.migrate_month(2026, 12)   # vers le Monthly Log de janvier

L'ancienne tâche passe à ``>`` et une nouvelle tâche est créée, avec un
nouvel identifiant et ``origin_id`` vers l'ancienne (voir
:doc:`adr/0001-migration-cree-une-nouvelle-tache`).

Future Log
----------

.. code-block:: python

   journal.schedule_task(tache.id, 2027, 3)          # <  dans le Future Log
   journal.add_future_task("Préparer le stage", 2027, 3)
   journal.open_month(2027, 3)    # en mars : recopie dans le Monthly Log
   print(journal.future_log.render())

Collections et index
--------------------

.. code-block:: python

   journal.create_collection("Lectures", "livres conseillés")
   journal.quick_add("• Clean Code", collection="Lectures")
   print(journal.render_index())

Recherche, export et statistiques
---------------------------------

.. code-block:: python

   from bujo.search import search, overdue_tasks
   from bujo.export import month_to_markdown, write_markdown
   from bujo.stats import summary, render_summary, chronic_tasks

   search(journal, kind="task", state="todo", signifier="*",
          keyword="projet", start=date(2026, 12, 1))
   write_markdown(month_to_markdown(journal, 2026, 12), "decembre.md")
   print(render_summary(summary(journal)))
   chronic_tasks(journal)   # tâches reportées 3 fois ou plus

Sauvegarde
----------

.. code-block:: python

   journal.save("journal.json")
   journal = Journal.load("journal.json")

Journalisation
--------------

La bibliothèque n'écrit rien tant que l'application ne l'a pas demandé :

.. code-block:: python

   from bujo import setup_logging
   setup_logging("logs")   # logs/debug.log et logs/errors.log
