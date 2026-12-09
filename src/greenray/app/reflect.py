"""Three questions after a passed lab, answered in the learner's own words and kept as notes.

Nothing here is graded. Explaining the evidence, the choice of fix and the verification is
what turns a solved lab into something that transfers to the next incident.
"""

from __future__ import annotations

import time
from pathlib import Path

from .. import config
from ..content.localization import Locale
from ..content.scenarios import Scenario
from .ui import UI

QUESTIONS = (
    "Which piece of evidence told you the root cause?",
    "Why was your fix safer than the alternative you did not choose?",
    "What would you verify before declaring recovery complete?",
)


def notes_dir() -> Path:
    return config.home() / "notes"


def note_path(scenario_id: str) -> Path:
    return notes_dir() / f"{scenario_id}.md"


def save(scenario: Scenario, answers: list[str], ui: UI | None = None) -> Path | None:
    """Append the answered questions to the scenario's note file; nothing is written when all are blank."""
    if not any(a.strip() for a in answers):
        return None
    path = note_path(scenario.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    locale = ui.locale if ui else Locale()
    variant = ui.variant_label(scenario) if ui else scenario.variant_label
    head = f"## {stamp}" + (f" ({variant})" if variant else "")
    body = "".join(f"**{locale.text(q)}**\n\n{a.strip() or '-'}\n\n" for q, a in zip(QUESTIONS, answers))
    with path.open("a", encoding="utf-8") as f:
        if path.stat().st_size == 0:
            f.write(f"# {locale.scenario(scenario, 'title')}\n\n")
        f.write(f"{head}\n\n{body}")
    return path


def count() -> int:
    d = notes_dir()
    return len(list(d.glob("*.md"))) if d.is_dir() else 0


def run(ui: UI, scenario: Scenario) -> None:
    """Ask the three questions; Enter skips one, and all blank skips the note."""
    ui.out("")
    ui.out(ui.bold(ui.t("Reflect (not graded; Enter to skip a question):")))
    answers = []
    for q in QUESTIONS:
        try:
            a = ui.ask(f"  {ui.t(q)}\n  > ")
        except (KeyboardInterrupt, EOFError):
            ui.out("")
            return
        if a.strip().lower() in ("q", "quit"):
            return
        answers.append(a)
    path = save(scenario, answers, ui=ui)
    if path:
        ui.out(ui.dim(ui.t("Saved to {0}", path)))
