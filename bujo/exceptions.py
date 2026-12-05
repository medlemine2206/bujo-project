"""Exceptions personnalisées de la bibliothèque bujo.

Toutes héritent de :class:`BujoError`, ce qui permet à un utilisateur de la
bibliothèque d'attraper toutes nos erreurs d'un coup avec ``except BujoError``.
Quand c'est pertinent, elles héritent aussi d'une exception standard
(``ValueError``, ``KeyError``) pour rester naturelles à attraper.
"""


class BujoError(Exception):
    """Classe de base de toutes les erreurs de la bibliothèque."""


class EmptyNameError(BujoError, ValueError):
    """Levée quand une entrée ou une collection a un nom vide."""


class InvalidDateError(BujoError, ValueError):
    """Levée quand une date est invalide ou incohérente."""


class EntryNotFoundError(BujoError, KeyError):
    """Levée quand aucune entrée ne correspond à l'identifiant demandé."""

    # KeyError entoure son message de guillemets ; on garde un message
    # lisible, comme pour les autres exceptions.
    __str__ = Exception.__str__


class AmbiguousIdError(BujoError, KeyError):
    """Levée quand un préfixe d'identifiant correspond à plusieurs entrées."""

    __str__ = Exception.__str__


class InvalidTransitionError(BujoError):
    """Levée lors d'un changement d'état interdit.

    Exemples : terminer une tâche abandonnée, migrer une note.
    """


class CollectionError(BujoError):
    """Levée pour une collection inconnue ou déjà existante."""


class FutureLogFullError(BujoError):
    """Levée quand un mois du Future Log a atteint sa capacité maximale."""


class ParseError(BujoError, ValueError):
    """Levée quand une ligne de saisie rapide ne peut pas être analysée."""


class StorageError(BujoError):
    """Levée quand un fichier de sauvegarde est illisible ou corrompu."""
