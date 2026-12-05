"""Interface graphique du Bullet Journal (Streamlit).

Lancement, depuis la racine du projet ::

    pip install streamlit
    streamlit run app/streamlit_app.py

L'interface utilise le même fichier que la ligne de commande
(``~/.bujo/journal.json`` ou ``$BUJO_FILE``). Le prénom affiché vient de
``$BUJO_NAME`` (par défaut « Ahmed »).

Toute la logique est dans la bibliothèque ``bujo`` ; ce fichier ne fait que
l'affichage. Les textes du journal sont échappés avec ``html.escape`` avant
d'être insérés dans le HTML : une entrée contenant du HTML ne peut pas
modifier la page.
"""

from __future__ import annotations

import calendar
import html
import os
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import streamlit as st

from bujo import BujoError, Entry, Event, Task, TaskState
from bujo.cli import journal_path
from bujo.journal import Journal
from bujo.logs import MONTH_NAMES, WEEKDAY_LETTERS, month_label
from bujo.search import search
from bujo.stats import chronic_tasks, migration_count, summary
from bujo.storage import load_or_create, save_journal

PATH = journal_path(None)
NAME = os.environ.get("BUJO_NAME", "Ahmed")
WEEKDAYS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi",
            "Dimanche")
# Étiquette (fond, texte) affichée pour chaque état ou type d'entrée.
TAGS = {
    "todo": ("à faire", "#FFF1DC", "#7A4A00"),
    "done": ("terminée", "#E3F4EA", "#1D6B3F"),
    "migrated": ("migrée", "#EEF0F4", "#3A4664"),
    "scheduled": ("planifiée", "#EEF0F4", "#3A4664"),
    "cancelled": ("abandonnée", "#F4E6E6", "#8A2F2F"),
    "event": ("événement", "#E6ECFA", "#1F3A7A"),
    "note": ("note", "#EEF0F4", "#3A4664"),
}
CSS_FILE = Path(__file__).with_name("style.css")


# --- Données -----------------------------------------------------------------
def load() -> Journal:
    """Recharge le journal depuis le disque à chaque interaction."""
    return load_or_create(PATH)


def run(action: Callable[..., object], *args: object) -> None:
    """Exécute une action sur le journal, sauvegarde, puis rafraîchit."""
    journal = load()
    try:
        action(journal, *args)
        save_journal(journal, PATH)
    except (BujoError, ValueError) as exc:
        st.session_state["error"] = str(exc)
    st.rerun()


def french_date(day: date) -> str:
    """Retourne par exemple « Samedi 5 décembre »."""
    month = MONTH_NAMES[day.month].lower()
    return f"{WEEKDAYS[day.weekday()]} {day.day} {month}"


def tag_of(entry: Entry) -> tuple[str, str, str]:
    """Étiquette (texte, fond, couleur) d'une entrée."""
    if isinstance(entry, Task):
        return TAGS[entry.state.value]
    return TAGS[entry.kind]


# --- Morceaux de HTML --------------------------------------------------------
def entry_row(entry: Entry) -> str:
    """Ligne du Daily Log : signifiant, symbole, nom, détails, étiquette."""
    label, bg, fg = tag_of(entry)
    closed = isinstance(entry, Task) and entry.state is not TaskState.TODO
    sig = html.escape(entry.signifier.value) if entry.signifier else ""
    if isinstance(entry, Task) and entry.state is TaskState.CANCELLED:
        symbol, name_style = "", "text-decoration:line-through;"
    else:
        symbol, name_style = html.escape(entry.symbol), ""
    name = html.escape(entry.name)
    if isinstance(entry, Event) and entry.event_time:
        slot = f"{entry.event_time:%H:%M}"
        if entry.end_time:
            slot += f"–{entry.end_time:%H:%M}"
        name = f"{slot}&nbsp;&nbsp;{name}"
    meta = [html.escape(entry.description)] if entry.description else []
    if isinstance(entry, Task) and entry.deadline:
        meta.insert(0, f"avant le {entry.deadline:%d/%m}")
    color = "#7A839C" if closed else "#1B1F2A"
    return (
        f'<li class="row"><span class="sig">{sig}</span>'
        f'<span class="sym" style="color:{color}">{symbol}</span>'
        f'<span class="txt"><span class="name" style="color:{color};'
        f'{name_style}">{name}</span><span class="meta">'
        f'{" · ".join(meta)}</span></span>'
        f'<span class="pill" style="background:{bg};color:{fg}">{label}</span>'
        "</li>"
    )


def card(title: str, body: str, extra: str = "", dark: bool = False) -> str:
    """Une carte blanche (ou bleu nuit) avec un titre."""
    cls = "card dark" if dark else "card"
    return (f'<section class="{cls}"><div class="card-head"><h3>'
            f"{html.escape(title)}</h3><span>{extra}</span></div>{body}"
            "</section>")


def calendar_html(journal: Journal, year: int, month: int,
                  today: date) -> tuple[str, int]:
    """Mini calendrier du mois : un point sous chaque jour avec événement."""
    event_days = {d.day for d, log in journal.daily_logs.items()
                  if (d.year, d.month) == (year, month)
                  and any(isinstance(e, Event) for e in log)}
    first_weekday, nb_days = calendar.monthrange(year, month)
    cells = ['<div class="cal">']
    cells += [f'<span class="dow">{c}</span>' for c in WEEKDAY_LETTERS]
    cells += ['<span class="day"></span>'] * first_weekday
    for n in range(1, nb_days + 1):
        is_today = date(year, month, n) == today
        cls = "day today" if is_today else "day"
        dot = '<i class="dot"></i>' if n in event_days else "<i></i>"
        cells.append(f'<span class="{cls}">{n}{dot}</span>')
    cells.append("</div>")
    return "".join(cells), len(event_days)


def ring_html(rate: Optional[float]) -> str:
    """Cercle de progression du taux de réussite."""
    value = 0 if rate is None else rate
    filled = round(213.6 * value, 1)
    text = "—" if rate is None else f"{rate:.0%}"
    return (
        '<svg width="84" height="84" viewBox="0 0 84 84" role="img" '
        f'aria-label="Taux de réussite {text}"><circle cx="42" cy="42" r="34" '
        'fill="none" stroke="#E8EBF2" stroke-width="10"/>'
        + (f'<circle cx="42" cy="42" r="34" fill="none" stroke="#14213D" '
           f'stroke-width="10" stroke-linecap="round" '
           f'stroke-dasharray="{filled} 214" transform="rotate(-90 42 42)"/>'
           if filled else "")
        + '<text x="42" y="48" '
        'text-anchor="middle" font-family="Space Grotesk, sans-serif" '
        f'font-size="18" font-weight="700" fill="#14213D">{text}</text></svg>'
    )


def html_block(markup: str) -> None:
    """Affiche du HTML (déjà échappé) dans la page."""
    st.markdown(markup, unsafe_allow_html=True)


def entries_list(entries: Iterable[Entry], empty: str) -> str:
    """Liste d'entrées dans une carte pointillée."""
    rows = "".join(entry_row(e) for e in entries)
    return f'<ul class="log">{rows}</ul>' if rows else \
        f'<p class="empty">{html.escape(empty)}</p>'


# --- Actions sur une tâche ---------------------------------------------------
def task_actions(journal: Journal, tasks: list[Task], key: str) -> None:
    """Choisir une tâche à faire puis la terminer, migrer, planifier..."""
    if not tasks:
        return
    labels = {t.id: t.render() for t in tasks}
    chosen = st.selectbox("Sélection", list(labels), key=f"sel-{key}",
                          format_func=labels.get)
    task = journal.get_task(chosen)
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("× Terminer", key=f"done-{key}", use_container_width=True):
        run(lambda j, i: j.complete_task(i), chosen)
    if c2.button("> Migrer à demain", key=f"mig-{key}",
                 use_container_width=True):
        run(lambda j, i, d: j.migrate_task(i, d), chosen,
            task.log_date + timedelta(days=1))
    if c3.button("~~ Abandonner", key=f"can-{key}",
                 use_container_width=True):
        run(lambda j, i: j.cancel_task(i), chosen)
    with c4.popover("< Planifier", use_container_width=True):
        target = st.date_input("Mois visé", task.log_date + timedelta(days=31),
                               key=f"plan-date-{key}")
        if st.button("Planifier", key=f"plan-{key}"):
            run(lambda j, i, d: j.schedule_task(i, d.year, d.month), chosen,
                target)


# --- Barre latérale ----------------------------------------------------------
def sidebar(journal: Journal) -> str:
    """Logo, profil, navigation, collections et légende ; retourne la vue."""
    initials = "".join(w[0] for w in NAME.split()[:2]).upper() or "?"
    with st.sidebar:
        html_block(
            '<div class="brand"><span class="logo">•</span>bujo</div>'
            f'<div class="me"><span class="avatar">{html.escape(initials)}'
            f'</span><span><b>{html.escape(NAME)}</b><br>'
            f'<small>{len(journal)} entrées</small></span></div>'
        )
        view = st.radio("Vue", ["Aujourd'hui", "Mois", "Future Log",
                                "Collections", "Recherche", "Statistiques"],
                        label_visibility="collapsed")
        if journal.collections:
            items = "".join(
                f"<li>{html.escape(c.name)}<span>{len(c)}</span></li>"
                for c in journal.collections.values())
            html_block(f'<p class="side-title">Collections</p>'
                       f'<ul class="side-list">{items}</ul>')
        html_block(
            '<div class="legend"><span><b>•</b> à faire</span>'
            "<span><b>×</b> terminée</span><span><b>&gt;</b> migrée</span>"
            "<span><b>&lt;</b> planifiée</span><span><b>○</b> événement</span>"
            '<span><b>–</b> note</span><span><b class="acc">*</b> priorité'
            '</span><span><b class="acc">!</b> idée</span></div>'
            f'<p class="file">{html.escape(str(PATH))}</p>'
        )
    return view


# --- Vues --------------------------------------------------------------------
def header(day: date, journal: Journal) -> None:
    """Salutation, date et compte à rebours de la prochaine date limite."""
    upcoming = sorted((t for t in journal.pending_tasks(True)
                       if t.deadline and t.deadline >= day),
                      key=lambda t: t.deadline)
    chip = ""
    if upcoming:
        left = (upcoming[0].deadline - day).days
        when = "aujourd'hui" if left == 0 else f"dans <b>{left} jour" \
            f"{'s' if left > 1 else ''}</b>"
        chip = (f'<span class="chip"><i></i>{html.escape(upcoming[0].name)} '
                f"{when}</span>")
    html_block(
        f'<header class="top"><div><p class="hello">Bonjour '
        f"{html.escape(NAME)},</p><h1>{french_date(day)}</h1></div>"
        f"{chip}</header>"
    )


def quick_add(day: date, collection: Optional[str] = None,
              key: str = "q") -> None:
    """Formulaire de saisie rapide en rapid logging."""
    with st.form(f"add-{key}", clear_on_submit=True):
        c1, c2, c3 = st.columns([6, 3, 1.3], vertical_alignment="bottom")
        line = c1.text_input(
            "Saisie rapide",
            placeholder="* • Rendre le projet  ·  ○ 14:00 Réunion  ·  – Note")
        desc = c2.text_input("Description", placeholder="facultatif")
        if c3.form_submit_button("Ajouter", use_container_width=True) \
                and line.strip():
            run(lambda j: j.quick_add(line, day, desc, collection))


def view_today(journal: Journal) -> None:
    """Vue principale : Daily Log, calendrier, revue du soir, bilan."""
    day = st.session_state.get("day", date.today())
    header(day, journal)
    quick_add(day)
    left, right = st.columns([3, 2], gap="large")
    log = journal.daily_logs.get(day)
    entries = list(log) if log else []
    with left:
        nav = st.columns([1, 2, 1])
        if nav[0].button("← Veille", use_container_width=True):
            st.session_state["day"] = day - timedelta(days=1)
            st.rerun()
        picked = nav[1].date_input("Jour", day, label_visibility="collapsed")
        if picked != day:
            st.session_state["day"] = picked
            st.rerun()
        if nav[2].button("Lendemain →", use_container_width=True):
            st.session_state["day"] = day + timedelta(days=1)
            st.rerun()
        html_block(
            '<section class="paper"><div class="card-head"><h3>Daily Log</h3>'
            f"<span>{len(entries)} entrée{'s' if len(entries) > 1 else ''}"
            f"</span></div>{entries_list(entries, 'Rien pour ce jour.')}"
            "</section>")
        task_actions(journal, log.pending_tasks() if log else [], "day")
    with right:
        cal, nb_events = calendar_html(journal, day.year, day.month,
                                       date.today())
        html_block(card(month_label(day.year, day.month), cal,
                        f"{nb_events} jour(s) avec événement"))
        review(journal, day, log.pending_tasks() if log else [])
        week_card(journal, day)


def review(journal: Journal, day: date, pending: list[Task]) -> None:
    """Carte « Revue du soir » et assistant de migration."""
    skipped = st.session_state.setdefault("skipped", set())
    todo = [t for t in pending if t.id not in skipped]
    items = []
    for task in todo[:3]:
        count = migration_count(journal, task.id)
        warn = (f'<small class="warn">Déjà reportée {count} fois : '
                "vaut-elle encore la peine ?</small>") if count >= 2 else ""
        items.append(f'<div class="item">{html.escape(task.render())}'
                     f"{warn}</div>")
    body = ('<p class="muted">Chaque tâche non terminée est terminée, '
            "migrée, planifiée ou abandonnée.</p>" + "".join(items)) \
        if todo else '<p class="muted">Tout est décidé pour ce jour.</p>'
    html_block(card("Revue du soir", body, f"{len(todo)} à décider",
                    dark=True))
    if not todo:
        return
    if not st.session_state.get("reviewing"):
        if st.button("Lancer la revue", type="primary",
                     use_container_width=True):
            st.session_state["reviewing"] = True
            st.rerun()
        return
    task = todo[0]
    st.markdown(f"**{html.escape(task.render())}**")
    cols = st.columns(4)
    if cols[0].button("×", help="Terminer", use_container_width=True):
        run(lambda j, i: j.complete_task(i), task.id)
    if cols[1].button(">", help="Migrer à demain", use_container_width=True):
        run(lambda j, i, d: j.migrate_task(i, d), task.id,
            day + timedelta(days=1))
    if cols[2].button("~~", help="Abandonner", use_container_width=True):
        run(lambda j, i: j.cancel_task(i), task.id)
    if cols[3].button("Sauter", use_container_width=True):
        skipped.add(task.id)
        st.rerun()


def week_card(journal: Journal, day: date) -> None:
    """Bilan de la semaine et prochaine entrée du Future Log."""
    monday = day - timedelta(days=day.weekday())
    stats = summary(journal, monday, monday + timedelta(days=6))
    s = stats.tasks_by_state
    future = journal.future_log.months()
    peek = ""
    if future:
        year, month = future[0]
        first = journal.future_log.entries_for(year, month)[0]
        peek = (f"<br><small>Future Log : <b>{month_label(year, month)}"
                f"</b> — {html.escape(first.name)}</small>")
    body = (f'<div class="week">{ring_html(stats.completion_rate)}<p>'
            f"{s['done']} terminée(s) · {s['migrated']} migrée(s) · "
            f"{s['cancelled']} abandonnée(s){peek}</p></div>")
    html_block(card("Cette semaine", body))


def view_month(journal: Journal) -> None:
    """Calendrier du mois et tâches du mois."""
    ref = st.date_input("Mois", st.session_state.get("day", date.today()))
    html_block(f'<header class="top"><div><h1>'
               f"{month_label(ref.year, ref.month)}</h1></div></header>")
    left, right = st.columns([2, 3], gap="large")
    cal, nb = calendar_html(journal, ref.year, ref.month, date.today())
    left.markdown(card("Calendrier", cal, f"{nb} jour(s) avec événement"),
                  unsafe_allow_html=True)
    tasks: list[Entry] = list(journal.monthly_logs.get((ref.year, ref.month))
                              or [])
    for d, log in sorted(journal.daily_logs.items()):
        if (d.year, d.month) == (ref.year, ref.month):
            tasks += log.pending_tasks()
    with right:
        html_block(f'<section class="paper"><div class="card-head"><h3>'
                   f"Tâches du mois</h3><span>{len(tasks)}</span></div>"
                   f"{entries_list(tasks, 'Aucune tâche ce mois-ci.')}"
                   "</section>")
        if st.button(f"Migrer les tâches restantes vers "
                     f"{month_label(*_next(ref.year, ref.month))}",
                     use_container_width=True):
            run(lambda j: j.migrate_month(ref.year, ref.month))


def _next(year: int, month: int) -> tuple[int, int]:
    """Mois suivant."""
    return (year + 1, 1) if month == 12 else (year, month + 1)


def view_future(journal: Journal) -> None:
    """Future Log : ajout et affichage mois par mois."""
    html_block('<header class="top"><div><h1>Future Log</h1></div></header>')
    with st.form("future", clear_on_submit=True):
        c1, c2, c3 = st.columns([5, 2, 1.3], vertical_alignment="bottom")
        name = c1.text_input("Tâche à prévoir")
        when = c2.date_input("Mois visé", date.today() + timedelta(days=31))
        if c3.form_submit_button("Ajouter", use_container_width=True) \
                and name.strip():
            run(lambda j: j.add_future_task(name, when.year, when.month))
    months = journal.future_log.months()
    if not months:
        st.info("Le Future Log est vide.")
    cols = st.columns(3)
    for i, (year, month) in enumerate(months):
        entries = journal.future_log.entries_for(year, month)
        cols[i % 3].markdown(card(month_label(year, month),
                                  entries_list(entries, ""),
                                  str(len(entries))),
                             unsafe_allow_html=True)


def view_collections(journal: Journal) -> None:
    """Collections : création, ajout et actions."""
    html_block('<header class="top"><div><h1>Collections</h1></div>'
               "</header>")
    with st.form("coll", clear_on_submit=True):
        c1, c2 = st.columns([6, 1.3], vertical_alignment="bottom")
        new = c1.text_input("Nouvelle collection",
                            placeholder="Lectures, Courses, Projet…")
        if c2.form_submit_button("Créer", use_container_width=True) \
                and new.strip():
            run(lambda j: j.create_collection(new))
    for coll in journal.collections.values():
        with st.expander(f"{coll.name} · {len(coll)}", expanded=True):
            html_block(f'<section class="paper">'
                       f"{entries_list(coll, 'Collection vide.')}</section>")
            quick_add(date.today(), coll.name, key=coll.name)
            task_actions(journal, coll.pending_tasks(), coll.name)


def view_search(journal: Journal) -> None:
    """Recherche multi-critères."""
    html_block('<header class="top"><div><h1>Recherche</h1></div></header>')
    c1, c2, c3 = st.columns([3, 1, 1])
    keyword = c1.text_input("Mot-clé", placeholder="sans accents, c'est ok")
    kind = c2.selectbox("Type", ["(tous)", "task", "event", "note"])
    state = c3.selectbox("État", ["(tous)"] + [s.value for s in TaskState])
    results = search(journal, keyword=keyword or None,
                     kind=None if kind == "(tous)" else kind,
                     state=None if state == "(tous)" else state)
    html_block(f'<section class="paper"><div class="card-head"><h3>'
               f"Résultats</h3><span>{len(results)}</span></div>"
               f"{entries_list(results, 'Aucun résultat.')}</section>")


def view_stats(journal: Journal) -> None:
    """Bilan global et tâches chroniques."""
    html_block('<header class="top"><div><h1>Statistiques</h1></div>'
               "</header>")
    stats = summary(journal)
    s = stats.tasks_by_state
    cols = st.columns(4)
    for col, (label, value) in zip(cols, [
            ("Tâches", stats.total_tasks), ("Terminées", s["done"]),
            ("Migrées", s["migrated"]), ("Événements", stats.events)]):
        col.markdown(card(label, f'<p class="big">{value}</p>'),
                     unsafe_allow_html=True)
    left, right = st.columns([1, 2], gap="large")
    left.markdown(card("Taux de réussite",
                       f'<div class="week">{ring_html(stats.completion_rate)}'
                       "</div>"), unsafe_allow_html=True)
    chronic = chronic_tasks(journal)
    right.markdown(card("Tâches reportées 3 fois ou plus",
                        entries_list(chronic, "Aucune : bravo.")),
                   unsafe_allow_html=True)


# --- Page --------------------------------------------------------------------
st.set_page_config(page_title="bujo", page_icon="•", layout="wide")
html_block(f"<style>{CSS_FILE.read_text(encoding='utf-8')}</style>")
if "error" in st.session_state:
    st.error(st.session_state.pop("error"))

journal_ = load()
VIEWS = {"Aujourd'hui": view_today, "Mois": view_month,
         "Future Log": view_future, "Collections": view_collections,
         "Recherche": view_search, "Statistiques": view_stats}
VIEWS[sidebar(journal_)](journal_)
