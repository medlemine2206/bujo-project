Installation
============

Avec Anaconda (recommandé pour le développement)
------------------------------------------------

.. code-block:: bash

   git clone https://github.com/medlemine2206/bujo-project.git
   cd bujo-project
   conda env create -f environment.yml
   conda activate bujo
   pip install -e .

La commande ``pip install -e .`` installe la bibliothèque en mode
« éditable » : les modifications du code sont prises en compte sans
réinstaller, et la commande ``bujo`` devient disponible.

Depuis PyPI
-----------

.. code-block:: bash

   pip install bujo-cytech          # bibliothèque + commande bujo
   pip install "bujo-cytech[gui]"   # avec l'interface Streamlit

Le paquet s'appelle ``bujo-cytech`` (le nom ``bujo`` est déjà pris sur
PyPI), mais il s'importe avec ``import bujo``.

Vérifier l'installation
-----------------------

.. code-block:: bash

   pytest              # 247 tests
   bujo --version
