"""Full mock exam in the current NCP-AIO shape: 35 questions, then 3 hands-on labs, one clock.

The real exam runs in two ordered sections inside one 120-minute session: the
multiple-choice questions first, then three labs on Slurm, Kubernetes and Base
Command Manager. Submitting the question section starts the labs, and the
questions cannot be reopened. This mock keeps that sequence. NVIDIA does not
publish how the two sections are weighted or the cut score; this mock weights
them 50/50 and uses a 70% practice target. Treat the number as a guide.
``labs_only`` keeps the three labs and a 40-minute clock for exam-day pacing.
"""

from __future__ import annotations

import random
import time

from ..content import questions as qb
from ..content import scenarios as sc
from ..content.domains import DOMAINS
from . import progress
from .exam import PRACTICE_PASS_PCT, ask_questions, load_scored_bank, offer_review, review_before_submit
from .lab import LabSession, run_exam_lab, show_results, show_solution
from .study import ON_RAMP
from .ui import UI, TimeUp

N_QUESTIONS = 35
ZH_N_QUESTIONS = 30
MINUTES = 120
LABS_ONLY_MINUTES = 40
LAB_AREAS = ("slurm", "kubernetes", "bcm")  # one lab per platform the exam labs run on
QUESTION_WEIGHT = 0.5
ZH_LAB_POOLS = (
    ("tsh-node-lost-driver-after-category-change",),
    ("wkl-k8s-pod-pending-gpu", "wkl-k8s-taint-toleration", "wkl-k8s-replica-pending-after-mig"),
    ("ins-bcm-add-node-category",),
)
ZH_LAB_TOPICS = ("Slurm troubleshooting in BCM", "Run a workload in Kubernetes", "Add a node in BCM")


def pick_labs(seed: int | None = None) -> list[sc.Scenario]:
    """One scenario per area (by tag), never the same scenario twice. On-ramp labs are too easy for an exam."""
    rng = random.Random(seed)
    chosen: list[sc.Scenario] = []
    for area in LAB_AREAS:
        pool = [s for s in sc.load_all() if area in s.tags and ON_RAMP not in s.tags and s not in chosen]
        if pool:
            chosen.append(rng.choice(pool))
    return chosen


def combined_score(question_pct: float, lab_fractions: list[float]) -> float:
    lab_pct = 100.0 * sum(lab_fractions) / len(lab_fractions) if lab_fractions else 0.0
    return QUESTION_WEIGHT * question_pct + (1 - QUESTION_WEIGHT) * lab_pct


def report_card(ui: UI, qs: list[dict], res: dict, labs: list[LabSession], lab_scores: dict[str, float]) -> None:
    """Per-domain bars over questions and labs together, then what to practise."""
    cards: list[tuple[str, str, str, float | None]] = []
    for d in DOMAINS:
        parts: list[float] = []
        q_cell = res["per_domain"].get(d, "")
        if q_cell:
            c, t = map(int, q_cell.split("/"))
            parts.append(c / max(1, t))
        in_domain = [lab_scores[lab.scenario_required.id] for lab in labs if lab.scenario_required.domain == d]
        lab_cell = ""
        if in_domain:
            parts.append(sum(in_domain) / len(in_domain))
            lab_cell = f"{parts[-1]:.0%}"
        cards.append((d, q_cell, lab_cell, 100 * sum(parts) / len(parts) if parts else None))

    rows = [
        [ui.t(d), q, lab, f"{ui.bar(round(pct), 100, 12)} {pct:3.0f}%" if pct is not None else ui.t("no data")]
        for d, q, lab, pct in cards
    ]
    ui.out("")
    if ui.color:
        ui.out(ui.table([ui.t("Domain"), ui.t("Questions"), ui.t("Labs"), ui.t("Combined")], rows))
    else:
        for d, q_cell, lab_cell, bar in rows:
            ui.out(ui.t("  {0:<36} questions {1:>5}  labs {2:>4}  {3}", d, q_cell or "-", lab_cell or "-", bar))

    todo = [f"greenray lab {lab.scenario_required.code}" for lab in labs if lab_scores[lab.scenario_required.id] < 1]
    linked = {sc.find(q["lab"]).code for q in qs if q["id"] in res["missed"] and q.get("lab")}
    todo += [f"greenray lab {code}" for code in sorted(linked) if f"greenray lab {code}" not in todo]
    todo = todo[:5]
    scored = [(d, pct) for d, _, _, pct in cards if pct is not None]
    if scored:
        worst = min(scored, key=lambda dp: dp[1])[0]
        todo.append(f'greenray exam -n 20 -m 40 -d "{worst}"')
    if todo:
        ui.out(ui.yellow(ui.t("\nPractise next:")))
        for item in todo:
            ui.out(f"  {item}")


def _confirm(ui: UI, question: str, deadline: float, quit_means_yes: bool = False) -> bool:
    """y confirms; Ctrl-C and end of input decline, except where leaving is the safe answer.

    When the clock runs out on the question, nothing is confirmed: the exam is graded as it stands.
    """
    try:
        answer = ui.ask_until(question, deadline).strip().lower()
    except (KeyboardInterrupt, EOFError):
        ui.out("")
        return quit_means_yes
    except TimeUp:
        ui.out("")
        return False
    return answer in ("y", "yes") or (quit_means_yes and answer in ("q", "quit"))


def _question_section(ui: UI, qs: list[dict], deadline: float, answers: dict, flagged: set) -> bool | None:
    """Section 1: the questions. True when submitted (or time ran out), None when the learner left the exam."""
    ui.out(ui.bold(ui.t("=== Section 1 of 2: {0} questions ===", len(qs))))
    while time.time() < deadline:
        left = int((deadline - time.time()) // 60)
        ui.out(ui.bold(ui.t("\n--- Question section ({0} min left) ---", left)))
        ui.out(ui.cyan(ui.t("  q) Questions ({0}/{1} answered)", len(answers), len(qs))))
        ui.out(ui.cyan(ui.t("  r) Review or change answers before submitting ({0} flagged)", len(flagged))))
        ui.out(ui.blue(ui.t("  s) Submit the questions and start the labs (no way back)")))
        ui.out(ui.blue(ui.t("  x) Leave without grading")))
        try:
            choice = ui.ask_until("> ", deadline, typed=True).strip().lower()
        except KeyboardInterrupt:  # Ctrl-C at the menu is a request to leave, not a cancelled line
            ui.out("")
            choice = "x"
        except TimeUp:
            break
        if choice == "q":
            if len(answers) == len(qs):  # nothing left to ask: going back in means looking again
                review_before_submit(ui, qs, deadline, answers, flagged)
                continue
            ask_questions(
                ui,
                qs,
                deadline,
                answers,
                flagged,
                leave="return to the section menu",
                flag_note="f flags it for review before you submit (r in the section menu) and after the exam",
            )
            if len(answers) < len(qs) or time.time() >= deadline:
                continue
            ui.out(ui.green(ui.t("\nAll {0} questions answered.", len(qs))))
            if flagged:
                ui.out(
                    ui.yellow(ui.t("{0} flagged. Answer n here to review them first (r in the menu).", len(flagged)))
                )
            choice = "s"
        if choice in ("r", "review"):
            review_before_submit(ui, qs, deadline, answers, flagged)
        elif choice in ("s", "submit"):
            unanswered = len(qs) - len(answers)
            note = ui.t("{0} unanswered count as wrong; ", unanswered) if unanswered else ""
            question = ui.t("Submit the question section and start the labs? {0}you cannot come back. [y/N] ", note)
            if _confirm(ui, question, deadline):
                ui.out(ui.yellow(ui.t("Question section submitted.")))
                return True
        elif choice in ("x", "exit", "quit", "abandon"):
            if _confirm(
                ui, ui.t("Leave the exam? Nothing is graded or recorded. [y/N] "), deadline, quit_means_yes=True
            ):
                ui.out(ui.dim(ui.t("Exam abandoned.")))
                return None
        elif choice:
            ui.out(
                ui.red(
                    ui.t(
                        "Unknown choice '{0}'. Enter q for the questions, r to review, s to submit, or x to leave.",
                        choice,
                    )
                )
            )
    return True


def _lab_section(
    ui: UI, qs: list[dict], labs: list[LabSession], deadline: float, answers: dict, touched: set[int]
) -> bool:
    """Section 2: the labs. False when the learner left the exam without grading."""
    ui.out(ui.bold(ui.t("\n=== Section {0}: {1} labs ===", ui.t("2 of 2" if qs else "1 of 1"), len(labs))))
    ui.out(ui.t("Labs keep your work when you go back to this menu. Finish when you are done."))
    while time.time() < deadline:
        left = int((deadline - time.time()) // 60)
        ui.out(ui.bold(ui.t("\n--- Lab section ({0} min left) ---", left)))
        for i, lab in enumerate(labs, 1):
            s = lab.scenario_required
            topic = ui.t(ZH_LAB_TOPICS[i - 1]) if ui.locale.chinese else s.title
            ui.out(ui.level(s.difficulty, ui.t("  {0}) Lab {0}: {1}", i, topic)))
        ui.out(ui.blue(ui.t("  f) Finish and grade")))
        ui.out(ui.blue(ui.t("  x) Leave without grading")))
        try:
            choice = ui.ask_until("> ", deadline, typed=True).strip().lower()
        except KeyboardInterrupt:
            ui.out("")
            choice = "x"
        except TimeUp:
            break
        if choice.isdigit() and 1 <= int(choice) <= len(labs):
            lab_no = int(choice)
            touched.add(lab_no)

            def status(n: int = lab_no) -> str:
                q_part = ui.t("Q {0}/{1} submitted · ", len(answers), len(qs)) if qs else ""
                return ui.t("{0}lab {1}/{2}", q_part, n, len(labs))

            run_exam_lab(ui, labs[lab_no - 1], deadline, status=status)
        elif choice in ("f", "finish"):
            if _confirm(ui, ui.t("Finish the exam now? [y/N] "), deadline):
                return True
        elif choice in ("x", "exit", "quit", "abandon"):
            if _confirm(
                ui, ui.t("Leave the exam? Nothing is graded or recorded. [y/N] "), deadline, quit_means_yes=True
            ):
                ui.out(ui.dim(ui.t("Exam abandoned.")))
                return False
        elif choice in ("q", "r"):
            closed = ui.t(
                "The question section is closed; it cannot be reopened." if qs else "This mock has no questions."
            )
            ui.out(ui.red(ui.t("{0} Enter a lab number, f to finish, or x to leave.", closed)))
        elif choice:
            ui.out(ui.red(ui.t("Unknown choice '{0}'. Enter a lab number, f to finish, or x to leave.", choice)))
    return True


def run_mock(ui: UI, seed: int | None = None, labs_only: bool = False) -> None:
    qs: list[dict] = []
    if not labs_only:
        bank = load_scored_bank(ui)
        if bank is None:
            return
        qs = qb.pick(bank, ZH_N_QUESTIONS if ui.locale.chinese else N_QUESTIONS, seed=seed)
    if ui.locale.chinese:
        rng = random.Random(seed)
        scenarios = [sc.find(rng.choice(pool)) for pool in ZH_LAB_POOLS]
    else:
        scenarios = pick_labs(seed)
    labs = [LabSession(s, color=ui.color, ui=ui) for s in scenarios]
    minutes = LABS_ONLY_MINUTES if labs_only else MINUTES
    start = time.time()
    deadline = start + minutes * 60
    answers: dict = {}
    flagged: set = set()
    touched: set[int] = set()

    if labs_only:
        ui.out(ui.bold(ui.t("\nLabs-only mock: {0} labs, {1} minutes total (exam-day pacing)", len(labs), minutes)))
    else:
        ui.out(
            ui.bold(
                ui.t(
                    "\nMock NCP-AIO exam: {0} questions, then {1} labs, {2} minutes on one clock",
                    len(qs),
                    len(labs),
                    minutes,
                )
            )
        )
        ui.out(ui.t("Two sections in order, as in the real exam: the questions first, then the labs."))
        ui.out(ui.t("Submitting the question section starts the labs; the questions cannot be reopened."))
    if labs_only:
        note = ui.t(
            "The result is the average of the labs; there are no questions to weigh against them. "
            "The {0:.0f}% target is this simulator's assumption.",
            PRACTICE_PASS_PCT,
        )
    else:
        note = ui.t(
            "Format as reported by recent candidates (re-check NVIDIA's exam page before booking). The 50/50 "
            "question/lab weighting and the {0:.0f}% target are this simulator's assumptions.",
            PRACTICE_PASS_PCT,
        )
    ui.out(ui.dim(note))
    ui.out(ui.dim(ui.t("No hints, no solutions, no grading until you finish.\n")))

    with ui.private_history():
        proceed: bool | None = True
        if qs:
            proceed = _question_section(ui, qs, deadline, answers, flagged)
        if proceed is None:
            return
        if proceed and time.time() < deadline:
            if not _lab_section(ui, qs, labs, deadline, answers, touched):
                return
        if time.time() >= deadline:
            ui.out(ui.red(ui.t("\nTime is up. Grading.")))

    elapsed = (time.time() - start) / 60
    res = qb.score(qs, answers)
    # a lab that was never opened, or only opened, scores nothing: its untouched invariants are not the learner's work
    lab_scores = {lab.scenario_required.id: lab.exam_score() if i in touched else 0.0 for i, lab in enumerate(labs, 1)}
    lab_pct = 100.0 * sum(lab_scores.values()) / max(1, len(lab_scores))
    total = lab_pct if labs_only else combined_score(res["pct"], list(lab_scores.values()))
    verdict = ui.green(ui.t("PASS")) if total >= PRACTICE_PASS_PCT else ui.red(ui.t("NOT YET"))

    ui.out(ui.bold(ui.t("\nResult: {0:.1f}%  {1}   ({2:.0f} of {3} min used)", total, verdict, elapsed, minutes)))
    if qs:
        ui.out(ui.t("  Questions: {0}/{1} = {2:.0f}%", res["correct"], res["total"], res["pct"]))
    for i, lab in enumerate(labs, 1):
        if i not in touched:
            ui.out(ui.t("  Lab {0}: not attempted", lab.scenario_required.id))
            continue
        if not lab.achieved_something():
            ui.out(ui.t("  Lab {0}: opened, nothing achieved (0%)", lab.scenario_required.id))
            ui.out(
                ui.dim(
                    ui.t("    Criteria that were already met at the start count once you achieve one of the others.")
                )
            )
            continue
        ui.out(
            ui.t(
                "  Lab {0}: {1:.0f}% of objectives",
                lab.scenario_required.id,
                lab_scores[lab.scenario_required.id] * 100,
            )
        )
        show_results(ui, lab.grade(), kinds=lab.scenario_required.kinds, scenario=lab.scenario_required)
    if not labs_only:
        ui.out(
            ui.dim(
                ui.t(
                    "(Questions and labs weighted {0:.0%}/{1:.0%}; NVIDIA does not publish the real weighting or cut score.)",
                    QUESTION_WEIGHT,
                    1 - QUESTION_WEIGHT,
                )
            )
        )
    report_card(ui, qs, res, labs, lab_scores)
    progress.record_exam(
        "labs" if labs_only else "mock",
        total,
        res["total"],
        res["correct"],
        res["per_domain"],
        elapsed,
        res["missed"],
        labs={k: round(v, 2) for k, v in lab_scores.items()},
    )

    if qs:
        offer_review(ui, qs, answers, res["missed"], flagged)
    for lab in labs:
        if lab_scores[lab.scenario_required.id] < 1 and ui.ask(
            ui.t("\nShow the solution for lab '{0}'? [Y/n] ", ui.locale.scenario(lab.scenario_required, "title"))
        ).strip().lower() in ("", "y", "yes"):
            show_solution(ui, lab.scenario_required)
