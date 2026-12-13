"""Composants visuels de l'interface : thème, cartes, entrées, calendrier.

Ce module ne contient aucune logique de Bullet Journal : il transforme les
objets de la bibliothèque ``bujo`` en HTML et en widgets Streamlit. Tous les
textes venant du journal passent par ``html.escape`` avant d'être insérés
dans le HTML.
"""

from __future__ import annotations

import calendar
import html
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import streamlit as st

from bujo import Entry, Event, Task, TaskState
from bujo.journal import Journal
from bujo.logs import MONTH_NAMES, WEEKDAY_LETTERS, month_label, next_month

WEEKDAYS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi",
            "Dimanche")
CSS_FILE = Path(__file__).with_name("style.css")

#: Couleurs des deux thèmes. Les composants n'utilisent que ces variables
#: CSS : changer de thème revient à changer ce dictionnaire.
THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F5F5FA", "surface": "#FFFFFF", "surface2": "#F0F0F7",
        "border": "#E3E3EE", "text": "#17172A", "muted": "#64647A",
        "primary": "#5B5BD6", "primary-soft": "#ECECFD",
        "on-primary": "#FFFFFF", "shadow": "rgba(23,23,42,.06)",
    },
    "dark": {
        "bg": "#0E0F1C", "surface": "#171A2C", "surface2": "#20233A",
        "border": "#2D3050", "text": "#ECEDF7", "muted": "#A3A5C2",
        "primary": "#9393FF", "primary-soft": "#26285A",
        "on-primary": "#0E0F1C", "shadow": "rgba(0,0,0,.35)",
    },
}

#: Couleur et libellé de chaque type d'entrée ou état de tâche.
KINDS: dict[str, tuple[str, str]] = {
    "todo": ("#5B5BD6", "à faire"),
    "done": ("#1F9D63", "terminée"),
    "migrated": ("#8A8AA3", "migrée"),
    "scheduled": ("#7C5CFF", "planifiée"),
    "cancelled": ("#E5484D", "abandonnée"),
    "event": ("#2F80ED", "événement"),
    "note": ("#D98A12", "note"),
}


# --- Thème et petits outils ---
def inject_theme(dark: bool) -> None:
    """Applique la feuille de style et les couleurs du thème choisi."""
    palette = THEMES["dark" if dark else "light"]
    variables = ";".join(f"--{k}:{v}" for k, v in palette.items())
    css = CSS_FILE.read_text(encoding="utf-8")
    st.markdown(f"<style>:root{{{variables}}}\n{css}</style>",
                unsafe_allow_html=True)


def palette(dark: bool) -> dict[str, str]:
    """Couleurs du thème (utilisées aussi par les graphiques)."""
    return THEMES["dark" if dark else "light"]


def html_block(markup: str) -> None:
    """Affiche du HTML déjà échappé."""
    st.markdown(markup, unsafe_allow_html=True)


def esc(text: str) -> str:
    """Raccourci pour échapper un texte venant du journal."""
    return html.escape(str(text))


def french_date(day: date, with_year: bool = False) -> str:
    """Retourne par exemple « Vendredi 11 décembre »."""
    text = f"{WEEKDAYS[day.weekday()]} {day.day} " \
        f"{MONTH_NAMES[day.month].lower()}"
    return f"{text} {day.year}" if with_year else text


def kind_of(entry: Entry) -> str:
    """Clé de couleur d'une entrée : état pour une tâche, sinon son type."""
    return entry.state.value if isinstance(entry, Task) else entry.kind


def page_title(title: str, subtitle: str = "") -> None:
    """Titre de page avec un sous-titre facultatif."""
    sub = f'<p class="subtitle">{esc(subtitle)}</p>' if subtitle else ""
    html_block(f'<div class="page-title"><h1>{esc(title)}</h1>{sub}</div>')


def stat_chips(chips: Iterable[tuple[str, str]]) -> None:
    """Rangée de petites cartes chiffrées (valeur, libellé)."""
    items = "".join(f'<div class="chip-stat"><b>{esc(v)}</b>'
                    f"<span>{esc(label)}</span></div>"
                    for v, label in chips)
    html_block(f'<div class="chips">{items}</div>')


def panel(title: str, body: str, extra: str = "") -> str:
    """HTML d'un panneau avec titre (corps déjà échappé)."""
    right = f"<span>{extra}</span>" if extra else ""
    return (f'<section class="panel"><div class="panel-head"><h3>'
            f"{esc(title)}</h3>{right}</div>{body}</section>")


# --- Entrées ---
def entry_html(entry: Entry, compact: bool = False,
               show_date: bool = False) -> str:
    """Carte d'une entrée : pastille colorée, nom, détails, étiquette."""
    key = kind_of(entry)
    color, label = KINDS[key]
    name = esc(entry.name)
    if isinstance(entry, Event) and entry.event_time:
        slot = f"{entry.event_time:%H:%M}"
        if entry.end_time:
            slot += f"–{entry.end_time:%H:%M}"
        name = f'<span class="time">{slot}</span>{name}'
    if entry.signifier:
        name = f'<span class="sig">{esc(entry.signifier.value)}</span>{name}'
    meta = []
    if show_date:
        meta.append(f"{entry.log_date:%d/%m}")
    if isinstance(entry, Task) and entry.deadline:
        late = " late" if entry.is_overdue() else ""
        meta.append(f'<span class="due{late}">avant le '
                    f"{entry.deadline:%d/%m}</span>")
    if entry.description and not compact:
        meta.append(esc(entry.description))
    closed = isinstance(entry, Task) and entry.state is not TaskState.TODO
    cls = "entry compact" if compact else "entry"
    cls += " closed" if closed else ""
    cls += " struck" if key == "cancelled" else ""
    meta_html = f'<span class="meta">{" · ".join(meta)}</span>' if meta \
        else ""
    tag = "" if compact else f'<span class="tag" style="color:{color};' \
        f'background:{color}1F">{label}</span>'
    return (f'<div class="{cls}"><i class="dot" style="background:'
            f'{color}"></i><div class="txt"><span class="name">{name}</span>'
            f"{meta_html}</div>{tag}</div>")


def entries_html(entries: Iterable[Entry], empty: str,
                 compact: bool = False, show_date: bool = False) -> str:
    """Liste d'entrées, ou un message si elle est vide."""
    rows = "".join(entry_html(e, compact, show_date) for e in entries)
    return rows or f'<p class="empty">{esc(empty)}</p>'


def entry_actions(task: Task, key: str, act: Callable[..., None],
                  icons_only: bool = False) -> None:
    """Boutons d'action d'une tâche à faire : terminer, demain, abandonner.

    :param icons_only: n'afficher que les icônes (colonnes étroites) ;
        le texte reste dans l'infobulle
    """
    buttons = [
        ("check", "Fait", "Terminer", "complete", ()),
        ("arrow_forward", "Demain", "Migrer à demain", "migrate",
         (task.log_date + timedelta(days=1),)),
        ("close", "Abandon", "Abandonner", "cancel", ()),
    ]
    for col, (icon, text, tip, op, extra) in zip(
            st.columns(3, gap="small"), buttons):
        label = f":material/{icon}:" + ("" if icons_only else f" {text}")
        col.button(label, key=f"{op}-{key}-{task.id}", help=tip,
                   width="stretch", on_click=act,
                   args=(op, task.id, *extra))


# --- Calendrier cliquable ---
def calendar_widget(journal: Journal, year: int, month: int, shown: date,
                    key: str, on_pick: Callable[[date], None]) -> None:
    """Calendrier du mois ; un clic sur un jour appelle ``on_pick``."""
    busy = {d.day for d, log in journal.daily_logs.items()
            if (d.year, d.month) == (year, month) and len(log)}
    with st.container(key=f"cal-{key}"):
        head = st.columns([1, 5, 1], vertical_alignment="center")
        prev = (year - 1, 12) if month == 1 else (year, month - 1)
        head[0].button(":material/chevron_left:", key=f"{key}-prev",
                       on_click=on_pick, args=(date(*prev, 1),),
                       help="Mois précédent")
        head[1].markdown(f'<p class="cal-title">{month_label(year, month)}'
                         "</p>", unsafe_allow_html=True)
        head[2].button(":material/chevron_right:", key=f"{key}-next",
                       on_click=on_pick,
                       args=(date(*next_month(year, month), 1),),
                       help="Mois suivant")
        html_block('<div class="dow">' + "".join(
            f"<span>{c}</span>" for c in WEEKDAY_LETTERS) + "</div>")
        first, nb_days = calendar.monthrange(year, month)
        cells: list[Optional[int]] = [None] * first + list(
            range(1, nb_days + 1))
        cells += [None] * (-len(cells) % 7)
        for week in range(0, len(cells), 7):
            cols = st.columns(7, gap="small")
            for col, n in zip(cols, cells[week:week + 7]):
                if n is None:
                    continue
                day = date(year, month, n)
                label = f"**{n}**" if day == date.today() else str(n)
                if n in busy:
                    label += " :violet[•]"
                col.button(label, key=f"{key}-{n}", on_click=on_pick,
                           args=(day,), width="stretch",
                           type="primary" if day == shown else "tertiary",
                           help=french_date(day))


def ring_svg(fraction: float, center: str, sub: str = "",
             size: int = 120, color: str = "var(--primary)") -> str:
    """Anneau de progression (taux, minuteur) avec un texte au centre."""
    r = size / 2 - 9
    length = 2 * 3.14159 * r
    filled = max(0.0, min(1.0, fraction)) * length
    arc = (f'<circle cx="{size / 2}" cy="{size / 2}" r="{r}" fill="none" '
           f'stroke="{color}" stroke-width="10" stroke-linecap="round" '
           f'stroke-dasharray="{filled:.1f} {length:.1f}" '
           f'transform="rotate(-90 {size / 2} {size / 2})"/>'
           if filled > 0 else "")
    sub_svg = (f'<text x="50%" y="{size / 2 + 20}" text-anchor="middle" '
               f'class="ring-sub">{esc(sub)}</text>') if sub else ""
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 {size} '
            f'{size}" role="img" aria-label="{esc(center)} {esc(sub)}">'
            f'<circle cx="{size / 2}" cy="{size / 2}" r="{r}" fill="none" '
            f'stroke="var(--surface2)" stroke-width="10"/>{arc}'
            f'<text x="50%" y="{size / 2 + 6}" text-anchor="middle" '
            f'class="ring-text">{esc(center)}</text>{sub_svg}</svg>')
