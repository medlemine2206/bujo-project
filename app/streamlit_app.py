"""Interface graphique du Bullet Journal (Streamlit).

Lancement ::

    pip install streamlit
    streamlit run app/streamlit_app.py

L'interface utilise le même fichier que la ligne de commande
(``~/.bujo/journal.json`` ou ``$BUJO_FILE``) : on peut passer de l'une à
l'autre. Toute la logique est dans la bibliothèque ``bujo`` ; ce fichier ne
fait que l'affichage.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date, timedelta
from typing import Optional

import streamlit as st

from bujo import BujoError, Entry, Task, TaskState
from bujo.cli import journal_path
from bujo.journal import Journal
from bujo.logs import month_label
from bujo.search import search
from bujo.stats import chronic_tasks, render_summary, summary
from bujo.storage import load_or_create, save_journal

PATH = journal_path(None)


def load() -> Journal:
    """Recharge le journal depuis le disque à chaque interaction."""
    return load_or_create(PATH)


def run(action: Callable[..., object], *args: object) -> None:
    """Exécute une action, sauvegarde, et affiche l'erreur éventuelle."""
    journal = load()
    try:
        action(journal, *args)
        save_journal(journal, PATH)
    except BujoError as exc:
        st.session_state["error"] = str(exc)
    st.rerun()


def show_entries(journal: Journal, entries: Iterable[Entry],
                 day: Optional[date] = None) -> None:
    """Affiche des entrées avec des boutons d'action pour les tâches."""
    for entry in entries:
        cols = st.columns([6, 1, 1, 1])
        cols[0].markdown(f"`{entry.render()}`"
                         + (f"  \n*{entry.description}*"
                            if entry.description else ""))
        if isinstance(entry, Task) and entry.state is TaskState.TODO:
            if cols[1].button("×", key=f"d{entry.id}", help="Terminer"):
                run(lambda j, i: j.complete_task(i), entry.id)
            target = (day or entry.log_date) + timedelta(days=1)
            if cols[2].button(">", key=f"m{entry.id}",
                              help="Migrer au lendemain"):
                run(lambda j, i, t: j.migrate_task(i, t), entry.id, target)
            if cols[3].button("~~", key=f"c{entry.id}", help="Abandonner"):
                run(lambda j, i: j.cancel_task(i), entry.id)


st.set_page_config(page_title="Bullet Journal", page_icon="•")
st.title("• Bullet Journal")
if "error" in st.session_state:
    st.error(st.session_state.pop("error"))

journal = load()
view = st.sidebar.radio("Vue", ["Jour", "Mois", "Future Log", "Collections",
                                "Recherche", "Statistiques", "Index"])
st.sidebar.caption(f"Fichier : {PATH}")

if view == "Jour":
    day = st.date_input("Jour", date.today())
    with st.form("add", clear_on_submit=True):
        line = st.text_input("Saisie rapide",
                             placeholder="* • Rendre le projet · "
                                         "○ 14:00 Réunion · – Note")
        desc = st.text_input("Description (facultatif)")
        if st.form_submit_button("Ajouter") and line:
            run(lambda j: j.quick_add(line, day, desc))
    log = journal.daily_logs.get(day)
    st.subheader(f"{day:%d/%m/%Y}")
    if log is None or not len(log):
        st.info("Rien pour ce jour.")
    else:
        show_entries(journal, log, day)

elif view == "Mois":
    ref = st.date_input("Mois", date.today())
    st.code(journal.month_view(ref.year, ref.month), language=None)
    if st.button(f"Migrer les tâches de {month_label(ref.year, ref.month)} "
                 "vers le mois suivant"):
        run(lambda j: j.migrate_month(ref.year, ref.month))

elif view == "Future Log":
    with st.form("future", clear_on_submit=True):
        name = st.text_input("Tâche à prévoir")
        when = st.date_input("Mois visé", date.today() + timedelta(days=31))
        if st.form_submit_button("Ajouter au Future Log") and name:
            run(lambda j: j.add_future_task(name, when.year, when.month))
    st.code(journal.future_log.render(), language=None)

elif view == "Collections":
    with st.form("coll", clear_on_submit=True):
        new_name = st.text_input("Nouvelle collection")
        if st.form_submit_button("Créer") and new_name:
            run(lambda j: j.create_collection(new_name))
    for coll in journal.collections.values():
        with st.expander(f"{coll.name} ({len(coll)})"):
            line = st.text_input("Ajouter", key=f"add-{coll.name}",
                                 placeholder="• Clean Code")
            if st.button("Ajouter", key=f"btn-{coll.name}") and line:
                run(lambda j, c: j.quick_add(line, collection=c), coll.name)
            show_entries(journal, coll)

elif view == "Recherche":
    keyword = st.text_input("Mot-clé")
    kind = st.selectbox("Type", ["(tous)", "task", "event", "note"])
    state = st.selectbox("État", ["(tous)"] + [s.value for s in TaskState])
    results = search(journal, keyword=keyword or None,
                     kind=None if kind == "(tous)" else kind,
                     state=None if state == "(tous)" else state)
    st.write(f"{len(results)} résultat(s)")
    show_entries(journal, results)

elif view == "Statistiques":
    st.code(render_summary(summary(journal)), language=None)
    chronic = chronic_tasks(journal)
    if chronic:
        st.warning("Tâches reportées 3 fois ou plus : vaut-il la peine de "
                   "les garder ?")
        show_entries(journal, chronic)

else:
    st.code(journal.render_index(), language=None)
