"""Vues de l'interface : une fonction par page, plus le questionnaire.

Chaque vue reçoit un :class:`Context` (journal, profil, trackers, thème) et
n'utilise que l'API de la bibliothèque ``bujo``. Les modifications passent
par :func:`journal_action`, :func:`run` ou :func:`trackers_action`, qui
rechargent les données, appliquent le changement et sauvegardent.
"""

from __future__ import annotations

import time as clock
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Any, Optional

import altair as alt
import pandas as pd
import streamlit as st

from bujo import BujoError, Entry, Task, TaskState
from bujo.cli import journal_path
from bujo.journal import Journal
from bujo.logs import month_label, next_month
from bujo.profile import (GOALS, PROFILE_KINDS, UserProfile, profile_path,
                          save_profile)
from bujo.search import search
from bujo.stats import chronic_tasks, migration_count, summary
from bujo.storage import load_or_create, save_journal
from bujo.templates import Template
from bujo.trackers import (MOOD_LABELS, Trackers, load_trackers,
                           save_trackers, trackers_path)
from ui import (KINDS, WEEKDAYS, calendar_widget, entries_html,
                entry_actions, entry_html, esc, french_date, html_block,
                page_title, palette, panel, ring_svg, stat_chips)

PATH = journal_path(None)
PROFILE_PATH = profile_path(PATH)
TRACKERS_PATH = trackers_path(PATH)


@dataclass
class Context:
    """Tout ce dont une vue a besoin."""

    journal: Journal
    profile: UserProfile
    trackers: Trackers
    dark: bool


# --- Données et actions ---
def selected_day() -> date:
    """Jour affiché (partagé par les vues Jour, Semaine et Mois)."""
    return st.session_state.setdefault("day", date.today())


def go_to_day(day: date, view: Optional[str] = "today") -> None:
    """Rappel de clic : afficher ce jour (et changer de vue si demandé)."""
    st.session_state["day"] = day
    if view:
        st.session_state["view"] = view


def stay_on(day: date) -> None:
    """Rappel de clic : changer de jour sans changer de vue."""
    go_to_day(day, None)


def _error(exc: Exception) -> None:
    """Garde un message d'erreur pour l'afficher après le rechargement."""
    st.session_state["error"] = str(exc)


def journal_action(op: str, entry_id: str, *args: Any) -> None:
    """Rappel de bouton : agit sur une tâche puis sauvegarde le journal."""
    journal = load_or_create(PATH)
    actions: dict[str, Callable[..., Any]] = {
        "complete": journal.complete_task, "cancel": journal.cancel_task,
        "migrate": journal.migrate_task, "schedule": journal.schedule_task,
        "delete": journal.delete_entry,
    }
    try:
        actions[op](entry_id, *args)
        save_journal(journal, PATH)
    except (BujoError, ValueError) as exc:
        _error(exc)


def run(change: Callable[[Journal], Any]) -> None:
    """Applique un changement au journal (formulaires), puis recharge."""
    journal = load_or_create(PATH)
    try:
        change(journal)
        save_journal(journal, PATH)
    except (BujoError, ValueError) as exc:
        _error(exc)
    st.rerun()


def trackers_action(change: Callable[[Trackers], Any]) -> None:
    """Applique un changement aux trackers et les sauvegarde."""
    trackers = load_trackers(TRACKERS_PATH)
    try:
        change(trackers)
        save_trackers(trackers, TRACKERS_PATH)
    except (BujoError, ValueError) as exc:
        _error(exc)


# --- En-tête commun ---
def header(ctx: Context, title: str, subtitle: str = "") -> None:
    """Salutation, titre de la page et chiffres du jour."""
    today = date.today()
    t = ctx.trackers
    log = ctx.journal.daily_logs.get(today)
    pending = len(log.pending_tasks()) if log else 0
    best = max((t.streak(h, today) for h in t.habits), default=0)
    mood = t.moods.get(today)
    html_block(f'<p class="hello">Bonjour {esc(ctx.profile.name)},</p>')
    page_title(title, subtitle)
    stat_chips([
        (str(pending), "tâches à faire aujourd'hui"),
        (f"{best} j", "meilleure série d'habitude"),
        (f"{t.focus_minutes(today)} min", "de concentration aujourd'hui"),
        (mood.label if mood else "—", "humeur du jour"),
    ])


# --- Saisie ---
def quick_add(day: date, collection: Optional[str] = None,
              key: str = "q") -> None:
    """Saisie rapide en rapid logging."""
    with st.form(f"add-{key}", clear_on_submit=True, border=False):
        c1, c2, c3 = st.columns([6, 3, 1.4], vertical_alignment="bottom")
        line = c1.text_input(
            "Saisie rapide", key=f"line-{key}",
            placeholder="* • Rendre le projet  ·  ○ 14:00 Réunion  ·  – Note")
        desc = c2.text_input("Description", key=f"desc-{key}",
                             placeholder="facultatif")
        if c3.form_submit_button("Ajouter", width="stretch") \
                and line.strip():
            run(lambda j: j.quick_add(line, day, desc, collection))


def template_form(ctx: Context, day: date) -> None:
    """Modèles adaptés au profil (puis ceux des autres profils)."""
    mine, others = ctx.profile.templates(), ctx.profile.other_templates()
    options = {t.key: t for t in mine + others}
    key = st.selectbox(
        "Modèle", list(options), key="template",
        format_func=lambda k: options[k].label
        + ("" if options[k] in mine else "  · autres profils"))
    template: Template = options[key]
    st.caption(template.description)
    with st.form(f"tpl-{key}", clear_on_submit=True, border=False):
        values: dict[str, Any] = {}
        hint = ", ".join(ctx.profile.groups[:3])
        cols = st.columns(2)
        for i, name in enumerate(template.fields):
            col = cols[i % 2]
            label = template.label_of(name) + (
                " *" if name in template.required else "")
            if name in ("subject", "group", "people", "items"):
                values[name] = col.text_input(
                    label, placeholder=f"ex. {hint}" if hint and name in (
                        "subject", "group") else "")
            elif name == "day":
                values[name] = col.date_input(label, day, format="DD/MM/YYYY")
            elif name == "deadline":
                values[name] = col.date_input(label, None,
                                              format="DD/MM/YYYY")
            else:
                values[name] = col.time_input(
                    label, time(14) if name == "start" else None, step=900)
        if st.form_submit_button("Créer"):
            run(lambda j: template.apply(j, **values))


def add_panel(ctx: Context, day: date) -> None:
    """Onglets de saisie : rapide ou par modèle."""
    with st.container(border=True):
        quick, model = st.tabs([":material/bolt: Saisie rapide",
                                f":material/auto_awesome: Modèles · "
                                f"{ctx.profile.info.label}"])
        with quick:
            quick_add(day)
        with model:
            template_form(ctx, day)


def entry_list(entries: list[Entry], key: str, empty: str,
               show_date: bool = False, narrow: bool = False) -> None:
    """Liste d'entrées ; chaque tâche à faire a ses boutons d'action.

    :param narrow: colonne étroite (tableau) : boutons sans texte
    """
    if not entries:
        html_block(f'<p class="empty">{esc(empty)}</p>')
    for entry in entries:
        html_block(entry_html(entry, compact=narrow, show_date=show_date))
        if isinstance(entry, Task) and entry.state is TaskState.TODO:
            entry_actions(entry, key, journal_action, icons_only=narrow)


# --- Aujourd'hui ---
def view_today(ctx: Context) -> None:
    """Le jour choisi : saisie, entrées, calendrier, habitudes, humeur."""
    day = selected_day()
    header(ctx, french_date(day, day.year != date.today().year),
           "Objectif : " + " · ".join(ctx.profile.goals)
           if ctx.profile.goals else "")
    add_panel(ctx, day)
    left, right = st.columns([3, 2], gap="large")
    log = ctx.journal.daily_logs.get(day)
    entries = list(log) if log else []
    with left:
        nav = st.columns([1, 2, 1], vertical_alignment="center")
        nav[0].button(":material/chevron_left: Veille",
                      width="stretch", on_click=stay_on,
                      args=(day - timedelta(days=1),))
        if nav[1].button(":material/today: Aujourd'hui",
                         width="stretch"):
            stay_on(date.today())
            st.rerun()
        nav[2].button("Lendemain :material/chevron_right:",
                      width="stretch", on_click=stay_on,
                      args=(day + timedelta(days=1),))
        html_block(f'<div class="panel-head"><h3>Daily Log</h3><span>'
                   f"{len(entries)} entrée(s)</span></div>")
        entry_list(entries, "today", "Rien pour ce jour : ajoute une "
                   "entrée ci-dessus.")
    with right:
        calendar_widget(ctx.journal, day.year, day.month, day, "today",
                        stay_on)
        habits_today(ctx, day)
        mood_today(ctx, day)


def habits_today(ctx: Context, day: date) -> None:
    """Cases à cocher des habitudes pour le jour affiché."""
    with st.container(border=True):
        html_block('<div class="panel-head"><h3>Habitudes</h3></div>')
        if not ctx.trackers.habits:
            st.caption("Ajoute tes habitudes dans la page Habitudes.")
        for name in ctx.trackers.habits:
            streak = ctx.trackers.streak(name, day)
            st.checkbox(f"{name}  ·  {streak} j", key=f"h-{name}-{day}",
                        value=ctx.trackers.is_done(name, day),
                        on_change=trackers_action,
                        args=(lambda t, n=name: t.toggle(n, day),))


def mood_today(ctx: Context, day: date) -> None:
    """Choix rapide de l'humeur du jour."""
    current = ctx.trackers.moods.get(day)
    with st.container(border=True):
        html_block('<div class="panel-head"><h3>Humeur</h3></div>')
        picked = st.segmented_control(
            "Humeur", list(MOOD_LABELS), format_func=MOOD_LABELS.get,
            default=current.score if current else None,
            key=f"mood-{day}", label_visibility="collapsed")
        if picked and (current is None or picked != current.score):
            trackers_action(lambda t: t.set_mood(
                day, picked, current.note if current else ""))
            st.rerun()


# --- Semaine ---
def view_week(ctx: Context) -> None:
    """Les 7 jours de la semaine côte à côte."""
    day = selected_day()
    monday = day - timedelta(days=day.weekday())
    sunday = monday + timedelta(days=6)
    header(ctx, f"Semaine du {monday:%d/%m} au {sunday:%d/%m}")
    nav = st.columns([1, 1, 1, 4])
    nav[0].button(":material/chevron_left: Précédente", on_click=stay_on,
                  args=(day - timedelta(days=7),), width="stretch")
    nav[1].button("Cette semaine", on_click=stay_on, args=(date.today(),),
                  width="stretch")
    nav[2].button("Suivante :material/chevron_right:", on_click=stay_on,
                  args=(day + timedelta(days=7),), width="stretch")
    cols = st.columns(7, gap="small")
    for i, col in enumerate(cols):
        current = monday + timedelta(days=i)
        log = ctx.journal.daily_logs.get(current)
        entries = list(log) if log else []
        today = " today" if current == date.today() else ""
        with col:
            html_block(
                f'<div class="day-col{today}" lang="fr"><div class="day-head">'
                f"<b>{WEEKDAYS[i][:3]}. {current.day}</b>"
                f"<span>{len(entries)}</span></div>"
                f"{entries_html(entries, '—', compact=True)}</div>")
            st.button("Ouvrir", key=f"open-{current}", on_click=go_to_day,
                      args=(current,), width="stretch",
                      type="tertiary")


# --- Tableau ---
def view_board(ctx: Context) -> None:
    """Tableau des tâches par état (façon Kanban)."""
    header(ctx, "Tableau des tâches")
    day = selected_day()
    period = st.segmented_control(
        "Période", ["Semaine", "Mois", "Tout"], default="Semaine",
        key="board-period")
    if period == "Semaine":
        start = day - timedelta(days=day.weekday())
        end = start + timedelta(days=6)
    elif period == "Mois":
        start = day.replace(day=1)
        end = date(*next_month(day.year, day.month), 1) - timedelta(days=1)
    else:
        start = end = None
    tasks = [t for t in search(ctx.journal, kind="task", start=start,
                               end=end)]
    columns = [
        ("À faire", "todo", [TaskState.TODO]),
        ("Terminées", "done", [TaskState.DONE]),
        ("Reportées", "migrated", [TaskState.MIGRATED, TaskState.SCHEDULED]),
        ("Abandonnées", "cancelled", [TaskState.CANCELLED]),
    ]
    for col, (title, color_key, states) in zip(st.columns(4, gap="medium"),
                                               columns):
        items = [t for t in tasks if isinstance(t, Task)
                 and t.state in states]
        with col:
            html_block(f'<p class="col-head"><i style="background:'
                       f'{KINDS[color_key][0]}"></i>{title}'
                       f"<span>{len(items)}</span></p>")
            with st.container(border=True):
                entry_list(items, f"board-{color_key}", "Aucune tâche.",
                           show_date=True, narrow=True)


# --- Mois ---
def view_month(ctx: Context) -> None:
    """Calendrier du mois et tâches du mois."""
    day = selected_day()
    header(ctx, month_label(day.year, day.month))
    left, right = st.columns([2, 3], gap="large")
    with left:
        calendar_widget(ctx.journal, day.year, day.month, day, "month",
                        go_to_day)
        st.caption("Clique sur un jour pour ouvrir son Daily Log.")
    tasks: list[Entry] = list(ctx.journal.monthly_logs.get(
        (day.year, day.month)) or [])
    for d, log in sorted(ctx.journal.daily_logs.items()):
        if (d.year, d.month) == (day.year, day.month):
            tasks += log.pending_tasks()
    with right:
        html_block(f'<div class="panel-head"><h3>Tâches du mois</h3><span>'
                   f"{len(tasks)}</span></div>")
        entry_list(tasks, "month", "Aucune tâche ce mois-ci.",
                   show_date=True)
        nxt = month_label(*next_month(day.year, day.month))
        if st.button(f":material/redo: Migrer les tâches restantes vers "
                     f"{nxt}", width="stretch"):
            run(lambda j: j.migrate_month(day.year, day.month))


# --- Habitudes ---
def view_habits(ctx: Context) -> None:
    """Suivi d'habitudes : grille de la semaine et historique."""
    header(ctx, "Habitudes", "Coche chaque jour ce que tu as fait.")
    with st.form("new-habit", clear_on_submit=True, border=False):
        c1, c2 = st.columns([6, 1.4], vertical_alignment="bottom")
        name = c1.text_input("Nouvelle habitude",
                             placeholder="Lire 20 minutes, Sport, Réviser…")
        if c2.form_submit_button("Ajouter", width="stretch") \
                and name.strip():
            trackers_action(lambda t: t.add_habit(name))
            st.rerun()
    t = ctx.trackers
    if not t.habits:
        st.info("Aucune habitude pour l'instant.")
        return
    day = selected_day()
    monday = day - timedelta(days=day.weekday())
    days = [monday + timedelta(days=i) for i in range(7)]
    with st.container(border=True):
        head = st.columns([3] + [1] * 7 + [1.2, 0.8])
        head[0].markdown("**Habitude**")
        for col, d in zip(head[1:8], days):
            col.markdown(f"**{WEEKDAYS[d.weekday()][:1]}** {d.day}")
        head[8].markdown("**Série**")
        for name in t.habits:
            row = st.columns([3] + [1] * 7 + [1.2, 0.8],
                             vertical_alignment="center")
            row[0].markdown(esc(name))
            for col, d in zip(row[1:8], days):
                col.checkbox(f"{name} {d}", key=f"g-{name}-{d}",
                             value=t.is_done(name, d),
                             label_visibility="collapsed",
                             on_change=trackers_action,
                             args=(lambda tr, n=name, dd=d: tr.toggle(n, dd),))
            row[8].markdown(f'<span class="streak">{t.streak(name)} j'
                            "</span>", unsafe_allow_html=True)
            row[9].button(":material/delete:", key=f"del-{name}",
                          help="Supprimer l'habitude",
                          on_click=trackers_action,
                          args=(lambda tr, n=name: tr.remove_habit(n),))
    rows = [{"Habitude": name, "Jour": d, "Fait": d in done}
            for name, done in t.habits.items()
            for d in (date.today() - timedelta(days=i) for i in range(56))]
    pal = palette(ctx.dark)
    chart = alt.Chart(pd.DataFrame(rows)).mark_rect(
        cornerRadius=3).encode(
        x=alt.X("yearmonthdate(Jour):O", title=None,
                axis=alt.Axis(format="%d/%m", labelAngle=0,
                              labelOverlap=True)),
        y=alt.Y("Habitude:N", title=None),
        color=alt.Color("Fait:N", legend=None, scale=alt.Scale(
            domain=[False, True], range=[pal["surface2"], pal["primary"]])),
        tooltip=[alt.Tooltip("Jour:T", format="%d/%m/%Y"), "Habitude",
                 "Fait"])
    st.markdown("#### Les 8 dernières semaines")
    st.altair_chart(style_chart(chart, pal, height=40 * len(t.habits) + 40),
                    width="stretch")


# --- Focus (Pomodoro) ---
def view_focus(ctx: Context) -> None:
    """Minuteur Pomodoro : travail puis pause, sessions enregistrées."""
    header(ctx, "Focus", "Méthode Pomodoro : un temps de travail, puis "
           "une pause.")
    s = st.session_state
    s.setdefault("focus_phase", "travail")
    s.setdefault("focus_end", None)
    s.setdefault("focus_left", None)
    left, right = st.columns([3, 2], gap="large")
    with left, st.container(border=True):
        c1, c2, c3 = st.columns(3)
        work = c1.selectbox("Travail", [25, 45, 50, 15], key="focus_work",
                            format_func=lambda m: f"{m} min",
                            disabled=s["focus_end"] is not None)
        pause = c2.selectbox("Pause", [5, 10, 15], key="focus_break",
                             format_func=lambda m: f"{m} min",
                             disabled=s["focus_end"] is not None)
        log = ctx.journal.daily_logs.get(date.today())
        tasks = ["(aucune)"] + [t.name for t in log.pending_tasks()] \
            if log else ["(aucune)"]
        c3.selectbox("Sur quelle tâche ?", tasks, key="focus_task")
        timer(work, pause)
    with right:
        today = date.today()
        sessions = ctx.trackers.focus_on(today)
        body = "".join(f'<div class="mood-note"><b>{x.minutes} min</b>'
                       f"{esc(x.label) or 'Session libre'}</div>"
                       for x in sessions) or \
            '<p class="empty">Aucune session aujourd\'hui.</p>'
        html_block(panel("Sessions du jour", body,
                         f"{ctx.trackers.focus_minutes(today)} min"))
        week = [today - timedelta(days=i) for i in range(6, -1, -1)]
        data = pd.DataFrame({"Jour": [f"{WEEKDAYS[d.weekday()][:3]}."
                                      for d in week],
                             "Minutes": [ctx.trackers.focus_minutes(d)
                                         for d in week], "ordre": range(7)})
        pal = palette(ctx.dark)
        chart = alt.Chart(data).mark_bar(
            cornerRadiusTopLeft=6, cornerRadiusTopRight=6,
            color=pal["primary"]).encode(
            x=alt.X("Jour:N", sort=alt.SortField("ordre"), title=None,
                    axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Minutes:Q", title="minutes"))
        st.markdown("#### 7 derniers jours")
        st.altair_chart(style_chart(chart, pal, 220),
                        width="stretch")


def _remaining() -> float:
    """Secondes restantes du minuteur (en cours ou en pause)."""
    s = st.session_state
    if s["focus_end"] is not None:
        return max(0.0, s["focus_end"] - clock.time())
    return s["focus_left"] if s["focus_left"] is not None else 0.0


def timer(work: int, pause: int) -> None:
    """Affiche le minuteur ; il se met à jour chaque seconde."""
    running = st.session_state["focus_end"] is not None
    st.fragment(run_every=1 if running else None)(_timer_body)(work, pause)


def _timer_body(work: int, pause: int) -> None:
    """Corps du minuteur (fragment rafraîchi chaque seconde)."""
    s = st.session_state
    phase = s["focus_phase"]
    total = (work if phase == "travail" else pause) * 60
    left = _remaining() if (s["focus_end"] or s["focus_left"]) else total
    if s["focus_end"] is not None and left <= 0:
        finish_phase(work, pause)
        st.rerun()
    minutes, seconds = divmod(int(round(left)), 60)
    html_block(f'<div class="timer"><span class="phase">{phase}</span>'
               + ring_svg(1 - left / total if total else 0,
                          f"{minutes:02d}:{seconds:02d}", size=230,
                          color="var(--primary)" if phase == "travail"
                          else "#1F9D63") + "</div>")
    b1, b2, b3 = st.columns(3)
    if s["focus_end"] is None:
        if b1.button(":material/play_arrow: Démarrer", type="primary",
                     width="stretch", key="focus-start"):
            s["focus_end"] = clock.time() + left
            s["focus_left"] = None
            st.rerun()
    elif b1.button(":material/pause: Pause", width="stretch",
                   key="focus-pause"):
        s["focus_left"] = _remaining()
        s["focus_end"] = None
        st.rerun()
    if b2.button(":material/restart_alt: Recommencer",
                 width="stretch", key="focus-reset"):
        s["focus_end"] = s["focus_left"] = None
        s["focus_phase"] = "travail"
        st.rerun()
    if b3.button(":material/skip_next: Passer", width="stretch",
                 key="focus-skip"):
        finish_phase(work, pause, record=False)
        st.rerun()


def finish_phase(work: int, pause: int, record: bool = True) -> None:
    """Fin d'une phase : on enregistre le travail et on enchaîne."""
    s = st.session_state
    if s["focus_phase"] == "travail":
        if record:
            task = s.get("focus_task")
            label = "" if task in (None, "(aucune)") else task
            trackers_action(lambda t: t.add_focus(date.today(), work, label))
            st.toast(f"Session de {work} min enregistrée. Place à la pause !")
        s["focus_phase"] = "pause"
        s["focus_end"] = clock.time() + pause * 60 if record else None
    else:
        s["focus_phase"] = "travail"
        s["focus_end"] = None
    s["focus_left"] = None


# --- Humeur ---
def view_mood(ctx: Context) -> None:
    """Humeur du jour, avec une note, et son évolution sur 30 jours."""
    header(ctx, "Humeur", "Comment s'est passée ta journée ?")
    day = selected_day()
    current = ctx.trackers.moods.get(day)
    left, right = st.columns([2, 3], gap="large")
    with left, st.form("mood", border=True):
        st.markdown(f"**{french_date(day)}**")
        score = st.segmented_control(
            "Humeur", list(MOOD_LABELS), format_func=MOOD_LABELS.get,
            default=current.score if current else None)
        note = st.text_area("Une phrase sur ta journée (facultatif)",
                            value=current.note if current else "")
        if st.form_submit_button("Enregistrer"):
            if score is None:
                _error(ValueError("Choisis une humeur."))
            else:
                trackers_action(lambda t: t.set_mood(day, score, note))
            st.rerun()
    series = ctx.trackers.mood_series(date.today() - timedelta(days=30),
                                      date.today())
    with right:
        st.markdown("#### 30 derniers jours")
        if not series:
            st.info("Pas encore d'humeur enregistrée.")
        else:
            pal = palette(ctx.dark)
            data = pd.DataFrame([{"Jour": d, "Humeur": m.score,
                                  "Libellé": m.label} for d, m in series])
            base = alt.Chart(data).encode(
                x=alt.X("Jour:T", title=None,
                        axis=alt.Axis(format="%d/%m")),
                y=alt.Y("Humeur:Q", scale=alt.Scale(domain=[1, 5]),
                        axis=alt.Axis(values=[1, 2, 3, 4, 5],
                                      labelExpr="['', 'Difficile', 'Bof', "
                                      "'Correct', 'Bien', 'Super']"
                                      "[datum.value]"), title=None),
                tooltip=[alt.Tooltip("Jour:T", format="%d/%m"), "Libellé"])
            chart = base.mark_line(color=pal["primary"], strokeWidth=3) + \
                base.mark_circle(color=pal["primary"], size=80)
            st.altair_chart(style_chart(chart, pal, 260),
                            width="stretch")
        notes = "".join(f'<div class="mood-note"><b>{d:%d/%m} · '
                        f"{m.label}</b>{esc(m.note)}</div>"
                        for d, m in reversed(series) if m.note)
        if notes:
            html_block(panel("Notes récentes", notes))


# --- Statistiques ---
def style_chart(chart: alt.Chart, pal: dict[str, str],
                height: int) -> alt.Chart:
    """Applique les couleurs du thème à un graphique Altair."""
    return chart.properties(height=height, background="transparent") \
        .configure_view(stroke=None) \
        .configure_axis(labelColor=pal["muted"], titleColor=pal["muted"],
                        gridColor=pal["border"], domainColor=pal["border"],
                        tickColor=pal["border"], labelFontSize=12) \
        .configure_legend(labelColor=pal["text"], titleColor=pal["muted"])


def view_stats(ctx: Context) -> None:
    """Graphiques : tâches par jour, concentration, chiffres clés."""
    header(ctx, "Statistiques", "Les 30 derniers jours.")
    today = date.today()
    start = today - timedelta(days=29)
    stats = summary(ctx.journal, start, today)
    s = stats.tasks_by_state
    rate = stats.completion_rate
    k = st.columns(4)
    for col, (value, label) in zip(k, [
            (stats.total_tasks, "tâches"), (s["done"], "terminées"),
            (s["migrated"] + s["scheduled"], "reportées"),
            ("—" if rate is None else f"{rate:.0%}", "taux de réussite")]):
        col.markdown(panel(label.capitalize(),
                           f'<p class="big">{value}</p>'),
                     unsafe_allow_html=True)
    pal = palette(ctx.dark)
    rows = []
    for d, log in ctx.journal.daily_logs.items():
        if start <= d <= today:
            for e in log:
                if isinstance(e, Task):
                    rows.append({"Jour": d, "État": KINDS[e.state.value][1]})
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("#### Tâches par jour")
        if rows:
            order = [KINDS[x][1] for x in
                     ("done", "todo", "migrated", "scheduled", "cancelled")]
            chart = alt.Chart(pd.DataFrame(rows)).mark_bar(
                cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
                x=alt.X("yearmonthdate(Jour):O", title=None,
                        axis=alt.Axis(format="%d/%m", labelAngle=0,
                                      labelOverlap=True)),
                y=alt.Y("count():Q", title="tâches",
                        axis=alt.Axis(tickMinStep=1, format="d")),
                color=alt.Color("État:N", scale=alt.Scale(
                    domain=order, range=[KINDS[x][0] for x in (
                        "done", "todo", "migrated", "scheduled",
                        "cancelled")]), legend=alt.Legend(orient="bottom")),
                order=alt.Order("État:N"))
            st.altair_chart(style_chart(chart, pal, 280),
                            width="stretch")
        else:
            st.info("Pas encore de tâches sur cette période.")
    with right:
        chronic = chronic_tasks(ctx.journal)
        body = "".join(entry_html(t) + f'<p class="muted">Reportée '
                       f"{migration_count(ctx.journal, t.id)} fois</p>"
                       for t in chronic) or \
            '<p class="empty">Aucune tâche reportée 3 fois : bravo.</p>'
        html_block(panel("Tâches qui traînent", body))
        minutes = sum(ctx.trackers.focus_minutes(start + timedelta(days=i))
                      for i in range(30))
        html_block(panel("Concentration", f'<p class="big">{minutes} min'
                         f"</p><p class=\"muted\">sur 30 jours, soit "
                         f"{minutes // 25} pomodoros</p>"))


# --- Future Log, collections, recherche ---
def view_future(ctx: Context) -> None:
    """Future Log : ajout et affichage mois par mois."""
    header(ctx, "Future Log", "Ce qui est prévu pour les mois à venir.")
    with st.form("future", clear_on_submit=True, border=False):
        c1, c2, c3 = st.columns([5, 2, 1.4], vertical_alignment="bottom")
        name = c1.text_input("Tâche à prévoir")
        when = c2.date_input("Mois visé", date.today() + timedelta(days=31),
                             format="DD/MM/YYYY")
        if c3.form_submit_button("Ajouter", width="stretch") \
                and name.strip():
            run(lambda j: j.add_future_task(name, when.year, when.month))
    months = ctx.journal.future_log.months()
    if not months:
        st.info("Le Future Log est vide.")
    cols = st.columns(3, gap="medium")
    for i, (year, month) in enumerate(months):
        entries = ctx.journal.future_log.entries_for(year, month)
        cols[i % 3].markdown(panel(month_label(year, month),
                                   entries_html(entries, ""),
                                   str(len(entries))),
                             unsafe_allow_html=True)


def view_collections(ctx: Context) -> None:
    """Collections : création, contenu et actions."""
    header(ctx, "Collections", "Tes listes : lectures, cours, projets…")
    with st.form("coll", clear_on_submit=True, border=False):
        c1, c2 = st.columns([6, 1.4], vertical_alignment="bottom")
        new = c1.text_input("Nouvelle collection",
                            placeholder="Lectures, Courses, Projet…")
        if c2.form_submit_button("Créer", width="stretch") \
                and new.strip():
            run(lambda j: j.create_collection(new))
    for coll in ctx.journal.collections.values():
        with st.expander(f"{coll.name} · {len(coll)}", expanded=True):
            entry_list(list(coll), f"coll-{coll.name}", "Collection vide.")
            quick_add(date.today(), coll.name, key=coll.name)


def view_search(ctx: Context) -> None:
    """Recherche multi-critères."""
    header(ctx, "Recherche")
    c1, c2, c3 = st.columns([3, 1, 1])
    keyword = c1.text_input("Mot-clé", placeholder="sans accents, c'est ok")
    kinds = {"(tous)": None, "Tâches": "task", "Événements": "event",
             "Notes": "note"}
    kind = c2.selectbox("Type", list(kinds))
    states = {"(tous)": None} | {KINDS[s.value][1].capitalize(): s.value
                                 for s in TaskState}
    state = c3.selectbox("État", list(states))
    results = search(ctx.journal, keyword=keyword or None,
                     kind=kinds[kind], state=states[state])
    html_block(f'<div class="panel-head"><h3>Résultats</h3><span>'
               f"{len(results)}</span></div>")
    entry_list(results, "search", "Aucun résultat.", show_date=True)


# --- Questionnaire ---
def onboarding(journal: Journal, current: Optional[UserProfile]) -> None:
    """Prénom, profil et objectifs de l'utilisateur."""
    html_block('<p class="hello">Bienvenue dans bujo,</p>')
    page_title("Faisons connaissance", "Trois questions pour adapter ton "
               "journal : l'accueil, les modèles et tes premières "
               "collections.")
    kinds = list(PROFILE_KINDS)
    with st.form("onboarding"):
        name = st.text_input("Ton prénom",
                             value=current.name if current else "")
        kind = st.radio(
            "Tu utilises bujo plutôt en tant que…", kinds,
            index=kinds.index(current.kind) if current else 0,
            format_func=lambda k: PROFILE_KINDS[k].label,
            captions=[PROFILE_KINDS[k].description for k in kinds],
            horizontal=True)
        goals = st.multiselect(
            "Pourquoi veux-tu utiliser bujo ?", GOALS,
            placeholder="Choisis un ou plusieurs objectifs",
            default=[g for g in (current.goals if current else [])
                     if g in GOALS])
        reason = st.text_input("Autre chose à ajouter ? (facultatif)",
                               value=current.reason if current else "")
        groups = st.text_input(
            "Tes matières, classes, équipes ou thèmes (séparés par des "
            "virgules, facultatif)",
            value=", ".join(current.groups) if current else "",
            placeholder="ex. Probabilités, Python — ou ING1, ING2")
        starter = st.checkbox("Créer mes collections de départ", value=True)
        if st.form_submit_button("C'est parti"):
            try:
                profile = UserProfile(name, kind, goals, groups, reason)
                save_profile(profile, PROFILE_PATH)
                if starter:
                    profile.setup(journal)
                    save_journal(journal, PATH)
            except (BujoError, ValueError) as exc:
                st.error(str(exc))
                return
            st.session_state["edit_profile"] = False
            st.rerun()
    if current and st.button("Annuler"):
        st.session_state["edit_profile"] = False
        st.rerun()
