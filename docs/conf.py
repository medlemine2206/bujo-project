"""Configuration de la documentation Sphinx."""

import os
import sys

sys.path.insert(0, os.path.abspath(".."))

import bujo  # noqa: E402

project = "bujo"
author = "Mohamed Lemine Ahmed Jeddou, Rayan Elorf"
copyright = "2026, " + author
version = release = bujo.__version__
language = "fr"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "myst_parser",
]
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
exclude_patterns = ["_build"]

autodoc_member_order = "bysource"
autodoc_typehints = "description"
autodoc_default_options = {
    "members": True,
    "undoc-members": False,
    "show-inheritance": True,
}

html_theme = "alabaster"
html_title = f"bujo {release}"
