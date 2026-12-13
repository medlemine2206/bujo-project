"""Interface graphique du Bullet Journal (Streamlit) : point d'entrée.

Lancement, depuis la racine du projet ::

    pip install -r requirements.txt
    streamlit run app/streamlit_app.py

Au premier lancement, un questionnaire demande le prénom, le profil et les
objectifs. Les données sont rangées dans le même dossier que celles de la
commande ``bujo`` (``~/.bujo/`` ou le dossier de ``$BUJO_FILE``) :
``journal.json``, ``profile.json`` et ``trackers.json``.

Organisation du code :

* ``ui.py`` : thème clair/sombre et composants visuels ;
* ``views.py`` : une fonction par page ;
* ce fichier : barre latérale, navigation et choix de la page.
"""

from __future__ import annotations

import html

import streamlit as st

from bujo import BujoError
from bujo.profile import load_profile
from bujo.storage import load_or_create
from bujo.trackers import load_trackers
from ui import html_block, inject_theme
from views import (PATH, PROFILE_PATH, TRACKERS_PATH, Context, onboarding,
                   view_board, view_collections, view_focus, view_future,
                   view_habits, view_month, view_mood, view_search,
                   view_stats, view_today, view_week)

#: Pages : clé -> (libellé avec icône, fonction d'affichage).
PAGES = {
    "today": (":material/today: Aujourd'hui", view_today),
    "week": (":material/view_week: Semaine", view_week),
    "board": (":material/view_kanban: Tableau", view_board),
    "month": (":material/calendar_month: Mois", view_month),
    "habits": (":material/check_circle: Habitudes", view_habits),
    "focus": (":material/timer: Focus", view_focus),
    "mood": (":material/mood: Humeur", view_mood),
    "stats": (":material/insights: Statistiques", view_stats),
    "future": (":material/event_upcoming: Future Log", view_future),
    "collections": (":material/folder: Collections", view_collections),
    "search": (":material/search: Recherche", view_search),
}


def default_dark() -> bool:
    """Thème de départ : celui du navigateur, si Streamlit le connaît."""
    try:
        return st.context.theme.type == "dark"
    except AttributeError:  # anciennes versions de Streamlit
        return False


def sidebar(ctx: Context) -> str:
    """Logo, profil, navigation et réglages ; retourne la page choisie."""
    p = ctx.profile
    with st.sidebar:
        html_block(
            '<div class="brand"><i>•</i>bujo</div>'
            f'<div class="me"><span class="avatar">{html.escape(p.initials)}'
            f"</span><span><b>{html.escape(p.name)}</b><br><small>"
            f"{html.escape(p.info.label)} · {len(ctx.journal)} entrées"
            "</small></span></div>")
        page = st.radio("Navigation", list(PAGES), key="view",
                        format_func=lambda k: PAGES[k][0],
                        label_visibility="collapsed")
        html_block('<p class="side-title">Réglages</p>')
        st.toggle("Mode sombre", key="dark")
        if st.button(":material/person: Modifier mon profil",
                     width="stretch"):
            st.session_state["edit_profile"] = True
            st.rerun()
    return page


def main() -> None:
    """Construit la page."""
    st.set_page_config(page_title="bujo", page_icon="•", layout="wide",
                       initial_sidebar_state="expanded")
    st.session_state.setdefault("dark", default_dark())
    inject_theme(st.session_state["dark"])
    if "error" in st.session_state:
        st.error(st.session_state.pop("error"), icon=":material/error:")

    journal = load_or_create(PATH)
    try:
        profile = load_profile(PROFILE_PATH)
        trackers = load_trackers(TRACKERS_PATH)
    except BujoError as exc:
        st.error(f"Fichier illisible ({exc}). Corrige-le ou supprime-le.")
        return

    if profile is None or st.session_state.get("edit_profile"):
        html_block('<style>section[data-testid="stSidebar"]'
                   "{display:none}</style>")
        onboarding(journal, profile)
        return

    ctx = Context(journal, profile, trackers, st.session_state["dark"])
    shown = st.session_state.setdefault("menu", True)
    if not shown:
        html_block('<style>section[data-testid="stSidebar"]'
                   "{display:none !important}</style>")
    page = sidebar(ctx)
    if st.button(":material/menu: " + ("Masquer le menu" if shown
                                       else "Afficher le menu"),
                 key="menu-toggle", type="tertiary"):
        st.session_state["menu"] = not shown
        st.rerun()
    PAGES[page][1](ctx)


main()
