"""Statistiques sur le journal.

L'idée vient de Ryder Carroll, créateur de la méthode : si une tâche est
migrée encore et encore, c'est peut-être qu'elle ne vaut pas la peine
d'être faite. Grâce à ``origin_id``, on peut remonter la chaîne des
migrations d'une tâche et repérer ces tâches « chroniques ».
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Optional

from bujo.entries import Task, TaskState
from bujo.exceptions import EntryNotFoundError
from bujo.journal import Journal


def migration_chain(journal: Journal, task_id: str) -> list[Task]:
    """Retourne l'historique d'une tâche, de la plus ancienne à elle-même.

    On suit ``origin_id`` vers le passé. Si une tâche de la chaîne a été
    supprimée, l'historique s'arrête là.
    """
    chain = [journal.get_task(task_id)]
    seen = {task_id}
    while chain[-1].origin_id and chain[-1].origin_id not in seen:
        try:
            previous = journal.get_task(chain[-1].origin_id)
        except EntryNotFoundError:
            break
        seen.add(previous.id)
        chain.append(previous)
    return list(reversed(chain))


def migration_count(journal: Journal, task_id: str) -> int:
    """Nombre de fois qu'une tâche a été reportée (migrée ou planifiée)."""
    return len(migration_chain(journal, task_id)) - 1


def chronic_tasks(journal: Journal, threshold: int = 3) -> list[Task]:
    """Tâches encore à faire déjà reportées au moins ``threshold`` fois.

    Ce sont les candidates à l'abandon lors de la prochaine migration.
    """
    return [t for t in journal.pending_tasks(include_collections=True)
            if migration_count(journal, t.id) >= threshold]


@dataclass(frozen=True)
class Summary:
    """Bilan d'une période."""

    tasks_by_state: dict[str, int]
    events: int
    notes: int

    @property
    def total_tasks(self) -> int:
        """Nombre total de tâches de la période."""
        return sum(self.tasks_by_state.values())

    @property
    def completion_rate(self) -> Optional[float]:
        """Part des tâches *traitées* qui ont été terminées (0 à 1).

        Une tâche migrée ou planifiée n'est pas comptée : elle continue sa
        vie ailleurs. On compare donc les terminées aux terminées +
        abandonnées + encore à faire. None si aucune tâche n'est concernée.
        """
        done = self.tasks_by_state.get("done", 0)
        relevant = done + self.tasks_by_state.get("cancelled", 0) \
            + self.tasks_by_state.get("todo", 0)
        return done / relevant if relevant else None


def summary(journal: Journal, start: Optional[date] = None,
            end: Optional[date] = None) -> Summary:
    """Calcule le bilan des Daily et Monthly Logs entre deux dates incluses."""
    states: Counter[str] = Counter({s.value: 0 for s in TaskState})
    events = notes = 0
    pages = [*journal.daily_logs.values(), *journal.monthly_logs.values()]
    for page in pages:
        for entry in page:
            if start and entry.log_date < start:
                continue
            if end and entry.log_date > end:
                continue
            if isinstance(entry, Task):
                states[entry.state.value] += 1
            elif entry.kind == "event":
                events += 1
            else:
                notes += 1
    return Summary(dict(states), events, notes)


def render_summary(stats: Summary, title: str = "Bilan") -> str:
    """Affiche un bilan sous forme de texte."""
    lines = [f"# {title}", f"Tâches : {stats.total_tasks}"]
    lines += [f"  {TaskState(state).label:<12} {count}"
              for state, count in stats.tasks_by_state.items()]
    lines.append(f"Événements : {stats.events}")
    lines.append(f"Notes : {stats.notes}")
    rate = stats.completion_rate
    lines.append("Taux de réussite : "
                 + ("—" if rate is None else f"{rate:.0%}"))
    return "\n".join(lines)
