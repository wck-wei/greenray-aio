"""Scenario list and progress report."""

from __future__ import annotations

from ..content import scenarios as sc
from ..content.domains import DOMAIN_WEIGHTS, DOMAINS
from . import progress, reflect, study
from .ui import UI


def list_scenarios(ui: UI, at_prompt: bool = False) -> None:
    """Every lab by exam domain, easy ones first. ``at_prompt``: a prompt for the code follows.

    Codes are fixed names, so a lab added later has a high number whatever its level;
    grouping by level keeps the list readable without ever renumbering.
    """
    prog = progress.load()["scenarios"]
    scenarios = sc.load_all()
    for d in DOMAINS:
        in_domain = sorted((s for s in scenarios if s.domain == d), key=sc.code_order)
        rows, styles = [], []
        for level in sc.DIFFICULTIES:
            group = [s for s in in_domain if s.difficulty == level]
            if not group:
                continue
            rows.append(["", ui.level(level, ui.t(level.capitalize())), "", ""])
            styles.append("")
            for s in group:
                p = prog.get(s.id)
                mark = "✔" if p and p["passed"] else ("…" if p else " ")
                rows.append([mark, s.code, s.id, ui.locale.scenario(s, "title")])
                styles.append("green" if mark == "✔" else ("yellow" if mark == "…" else ""))
        ui.out("")
        if ui.color:
            ui.out(ui.bold(ui.t("{0}  ({1}% of exam)", ui.t(d), int(DOMAIN_WEIGHTS[d] * 100))))
            ui.out(ui.table(["", ui.t("Code"), ui.t("Scenario"), ui.t("Title")], rows, styles))
        else:
            ui.out(ui.t("{0}  ({1}% of exam)", ui.t(d), int(DOMAIN_WEIGHTS[d] * 100)))
            for mark, code, sid, title in rows:
                ui.out(f"    {mark} {code:<7} {sid:<42} {title}" if sid else f"  {code}")
    # the hint has to be what works where it is read: a shell command, or just the code at the menu's prompt
    ui.out(ui.dim(ui.t("\nStart one with its code or id: {0}", "tsh-1" if at_prompt else "greenray lab tsh-1")))


def show_progress(ui: UI) -> None:
    data = progress.load()
    scenarios = sc.load_all()
    rows = []
    for d in DOMAINS:
        ids = [s.id for s in scenarios if s.domain == d]
        done = sum(bool(data["scenarios"].get(i, {}).get("passed")) for i in ids)
        clean = sum(bool(data["scenarios"].get(i, {}).get("clean_passes")) for i in ids)
        alone = sum(bool(data["scenarios"].get(i, {}).get("independent_passes")) for i in ids)
        rows.append(
            [ui.t(d), f"{ui.bar(done, len(ids), 12)} {done}/{len(ids)}", f"{clean}/{len(ids)}", f"{alone}/{len(ids)}"]
        )
    ui.out("")
    if ui.color:
        ui.out(ui.table([ui.t("Domain"), ui.t("Passed"), ui.t("Without hints"), ui.t("Unguided incidents")], rows))
    else:
        ui.out(ui.t("Hands-on scenarios by domain"))
        for domain, passed_cell, clean_cell, alone_cell in rows:
            ui.out(
                ui.t(
                    "  {0:<36} passed {1}   without hints {2}   as an incident, unguided {3}",
                    domain,
                    passed_cell.split()[-1],
                    clean_cell,
                    alone_cell,
                )
            )
    nxt = study.recommend(data, limit=1)
    if nxt:
        ui.out(ui.dim(ui.t("  next up: {0}", nxt[0].command)))
    if reflect.count():
        ui.out(ui.dim(ui.t("  your notes: {0} scenario(s) in {1}", reflect.count(), reflect.notes_dir())))

    ui.out(ui.bold(ui.t("\nExams")))
    if not data["exams"]:
        ui.out(ui.t("  none yet. Try: greenray mock"))
    for e in data["exams"][-10:]:
        domains = "  ".join(
            f"{ui.t(d) if ui.locale.chinese and d in DOMAINS else d.split()[0]}:{v}" for d, v in e["per_domain"].items()
        )
        kind = e.get("kind", "questions")
        if kind in ("questions", "drill", "mock", "labs"):
            kind = ui.t(kind)
        ui.out(
            ui.t(
                "  {0}  {1:<9} {2:5.1f}%  ({3}/{4} Q, {5} min)  {6}",
                e["date"],
                kind,
                e["score"],
                e["correct"],
                e["total"],
                e["minutes"],
                domains,
            )
        )

    weak = study.weakest_domain(data)
    if weak:
        worst, pct = weak
        ui.out(
            ui.yellow(
                ui.t(
                    '\nWeakest domain (last 5 exams): {0} ({1:.0f}%). Drill it: greenray exam -d "{2}"',
                    ui.t(worst) if worst in DOMAINS else worst,
                    pct,
                    worst,
                )
            )
        )
