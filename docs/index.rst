bujo — bibliothèque Python de Bullet Journal
============================================

**bujo** gère un Bullet Journal : tâches, événements et notes, rangés en
Daily Logs, Monthly Logs, Future Log et collections, avec le geste central
de la méthode : la **migration** des tâches non terminées.

.. code-block:: python

   from datetime import date
   from bujo import Journal

   journal = Journal()
   tache = journal.quick_add("* • Rendre le projet")
   journal.quick_add("○ 14:00-15:30 Réunion binôme")
   journal.migrate_task(tache.id, date(2026, 12, 6))
   print(journal.daily_log().render())

.. toctree::
   :maxdepth: 2
   :caption: Guide

   installation
   guide
   cli
   conception

.. toctree::
   :maxdepth: 2
   :caption: Référence

   api

.. toctree::
   :maxdepth: 1
   :caption: Décisions d'architecture

   adr/0001-migration-cree-une-nouvelle-tache
   adr/0002-identifiants-uuid
   adr/0003-json-et-pas-pickle
   adr/0004-journal-facade
   adr/0005-symboles-et-polymorphisme
