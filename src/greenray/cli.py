"""greenray: NCP-AIO hands-on practice lab.

greenray                     interactive menu
greenray list                scenarios by domain, with your status
greenray lab <code|id>       hands-on scenario (practice mode)
greenray mock [--labs-only]  full mock exam: 35 questions, then 3 labs, 120 minutes
greenray exam [-n] [-m] [-d] question drill
greenray sandbox             healthy cluster, free practice
greenray progress            scores and weakest domain
greenray next                what to practise next
greenray plan                four-week study schedule
greenray validate            content self-test
"""

from __future__ import annotations

import argparse
import sys
from typing import NoReturn

from . import __version__, config
from .app import progress
from .app.exam import run_exam
from .app.lab import pick_incident, run_lab
from .app.mock import run_mock
from .app.reports import list_scenarios, show_progress
from .app.study import show_next, show_plan
from .app.ui import UI
from .content import scenarios as sc
from .content import solutions
from .content.domains import DOMAINS
from .content.localization import Locale
from .content.validate import check_scenario, hint_leaks, structural_problems

MENU = """\
0  Incident        investigate a random problem; root cause hidden
1  Labs            pick a hands-on scenario (guided)
2  Mock exam       35 questions, then 3 labs, in 120 minutes
3  Question drill  60 questions, weighted like the blueprint
4  Domain drill    20 questions from one domain
5  Sandbox         a healthy cluster to explore
6  Progress        what you have passed and your weakest domain
7  Next            what to practise next
8  Plan            a four-week study schedule
q  Quit"""


MENU_HELP = """\
Type the number of a menu entry and press Enter, or q to quit.

Everything here is also a command outside the menu, which is the quicker way once you know them:
  greenray next            what to practise next (start here)
  greenray lab tsh-1       a scenario in guided mode, by its code or id; greenray list shows both
  greenray incident        a random incident with the cause hidden
  greenray mock            the mock exam
  greenray --help          every command and flag

Inside a lab, type help for the lab commands and commands for the simulated tools.
Manual: https://rehmanayounis.github.io/greenray-aio/
"""

# Words accepted at the menu prompt besides the numbers, so a command pasted from the docs also works.
MENU_WORDS = {
    "incident": "0",
    "labs": "1",
    "lab": "1",
    "list": "1",
    "mock": "2",
    "exam": "3",
    "drill": "3",
    "domain": "4",
    "sandbox": "5",
    "progress": "6",
    "next": "7",
    "plan": "8",
    "quit": "q",
    "exit": "q",
}


def _positive(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def menu(ui: UI) -> None:
    ui.out(ui.banner(__version__, ui.t("Hands-on labs for AI infrastructure operations · NCP-AIO exam prep")))
    data = progress.load()
    if not data["scenarios"] and not data["exams"]:
        ui.out(ui.dim(ui.t("First time here? Choose 7: it starts you on the first on-ramp lab. Type help for more.")))
    while True:
        ui.out("")
        ui.out(ui.panel(ui.t("MENU") if ui.locale.chinese else MENU, title=ui.t("Main menu")))
        try:
            raw = ui.ask(ui.t("Choice (0-8, q, or help): ")).strip()
        except KeyboardInterrupt:
            ui.out(ui.dim(ui.t("\n(q leaves; Ctrl-C again at the prompt does nothing)")))
            continue
        words = raw.lower().removeprefix("greenray").split()
        choice = MENU_WORDS.get(words[0], words[0]) if words else ""
        if choice in ("clear", "cls"):
            if ui.interactive:
                ui.out("\033[H\033[2J")
        elif choice in ("help", "?", "h"):
            ui.out(
                ui.panel(
                    (ui.t("MENU_HELP") if ui.locale.chinese else MENU_HELP).rstrip(),
                    title=ui.t("How to use GreenRay AIO"),
                )
            )
        elif choice == "0":
            for i, d in enumerate(DOMAINS, 1):
                ui.out(f"  {i}) {ui.t(d)}")
            k = ui.ask(ui.t("Domain (blank = any): ")).strip()
            domain = DOMAINS[int(k) - 1] if k.isdigit() and 1 <= int(k) <= len(DOMAINS) else None
            start_incident(ui, domain=domain)
        elif choice == "1":
            key = words[1] if len(words) > 1 else ""
            if not key:
                list_scenarios(ui, at_prompt=True)
                ui.set_completer([w for s in sc.load_all() for w in (s.code, s.id)], lambda: None)
                try:
                    typed = ui.ask(ui.t("\nLab code or id (blank to go back): ")).split()
                    # the whole command is what the docs and the list outside the menu show, so take that too
                    while typed and typed[0].lower() in ("greenray", "lab"):
                        typed.pop(0)
                    key = " ".join(typed)
                except KeyboardInterrupt:
                    ui.out("")
                    key = ""
            if key:
                try:
                    run_lab(ui, sc.find(key))
                except KeyError:
                    ui.out(ui.red(ui.t("No scenario '{0}'. Use a code such as tsh-1 or an id from the list.", key)))
        elif choice == "2":
            run_mock(ui)
        elif choice == "3":
            run_exam(ui)
        elif choice == "4":
            for i, d in enumerate(DOMAINS, 1):
                ui.out(f"  {i}) {ui.t(d)}")
            k = ui.ask("> ").strip()
            if k.isdigit() and 1 <= int(k) <= len(DOMAINS):
                run_exam(ui, n=20, minutes=40, domain=DOMAINS[int(k) - 1])
        elif choice == "5":
            run_lab(ui, None)
        elif choice == "6":
            show_progress(ui)
        elif choice == "7":
            show_next(ui)
        elif choice == "8":
            show_plan(ui)
        elif choice == "q":
            return
        elif choice:
            ui.out(ui.red(ui.t("Unknown choice '{0}'. Enter a number from the menu, or help.", raw)))


def start_incident(ui: UI, domain: str | None = None, tag: str | None = None, sid: str | None = None) -> int:
    """Incident mode. A random pick hides the id and title; ``--id`` is for a deliberate retry."""
    if sid:
        run_lab(ui, sc.find(sid), incident=True, hide_identity=False)
        return 0
    s = pick_incident(domain=domain, tag=tag)
    if s is None:
        ui.out(
            ui.red(
                ui.t(
                    "No scenario matches that domain/topic. Topics are scenario tags, e.g. slurm, kubernetes, bcm, mig."
                )
            )
        )
        return 1
    run_lab(ui, s, incident=True, hide_identity=True)
    return 0


def doctor(ui: UI) -> int:
    """Environment report to paste into bug reports."""
    import platform
    import shutil
    import sys

    from .commands.editor import _external_editor
    from .content import scenarios as sc

    editor = _external_editor("nano")
    origin = solutions.source()
    terminal = ui.t(
        "{0}, colour {1}, {2} columns",
        ui.t("interactive" if ui.interactive else "not a tty"),
        ui.t("on" if ui.color else "off"),
        shutil.get_terminal_size((80, 24)).columns,
    )
    rows = [
        ("GreenRay AIO", __version__),
        ("Python", f"{platform.python_version()} ({sys.executable})"),
        ("OS", platform.platform()),
        ("Terminal", terminal),
        ("Editor", " ".join(editor) if editor else ui.t("none found (inline editor will be used)")),
        ("Solutions", ui.t(origin) if origin in ("none", "bundled") else origin),
        ("Progress", str(config.home() / "progress.json")),
        ("Scenarios", str(len(sc.load_all()))),
    ]
    for k, v in rows:
        ui.out(f"{ui.t(k):<13} {v}")
    return 0


def validate(ui: UI) -> int:
    problems = structural_problems()
    for p in problems:
        ui.out(ui.red(ui.t("BAD {0}", p if not ui.locale.chinese else ui.t("Content validation failed."))))
    if not solutions.available():
        ui.out(
            ui.yellow(ui.t("Solutions not available: skipped replaying reference solutions.\n"))
            + ui.locale.missing_solutions()
        )
    else:
        for s in sc.load_all():
            err = check_scenario(s) if s.has_solution else "no reference solution in the solutions repo"
            ui.out(
                f"{ui.red(ui.t('BAD')) if err else ui.green(ui.t('ok '))} {s.id}"
                + (ui.t(": {0}", err if not ui.locale.chinese else ui.t("Reference replay failed.")) if err else "")
            )
            problems += [err] if err else []
        for leak in hint_leaks():
            ui.out(
                ui.red(ui.t("BAD {0}", leak if not ui.locale.chinese else ui.t("A hint reveals a reference command.")))
            )
            problems.append(leak)
    ui.out(ui.t("\n{0} scenarios, {1} problems", len(sc.load_all()), ui.t("no") if not problems else len(problems)))
    return 1 if problems else 0


class ChineseParser(argparse.ArgumentParser):
    locale = Locale("zh")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._positionals.title = self.locale.text("positional arguments")
        self._optionals.title = self.locale.text("options")
        for action in self._actions:
            if isinstance(action, argparse._HelpAction):
                action.help = self.locale.text("Show this help message and exit.")

    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", self.locale.text("Usage: "), 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", self.locale.text("Usage: "), 1)

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}：{self.locale.text('Invalid or incomplete arguments. Use --help for usage.')}\n")


def build_parser(lang: str = "en") -> argparse.ArgumentParser:
    t = Locale(lang).text
    parser = ChineseParser if lang == "zh" else argparse.ArgumentParser
    p = parser(prog="greenray", description=t("NCP-AIO hands-on practice lab"))
    p.add_argument("--lang", choices=("en", "zh", "zh-CN"), help=t("display language (en or zh)"))
    p.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help=t("show program's version number and exit"),
    )
    p.add_argument("--no-color", action="store_true", help=t("plain output (also honours NO_COLOR)"))
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("list", help=t("list scenarios by domain"))
    lab = sub.add_parser("lab", help=t("start a hands-on scenario"))
    lab.add_argument("id", help=t("scenario code (tsh-1) or id; greenray list shows both"))
    lab.add_argument("--variant", type=int, metavar="N", help=t("pick variant N of a scenario that has several"))
    inc = sub.add_parser("incident", help=t("investigate a random incident; root cause, id and title stay hidden"))
    inc.add_argument("-d", "--domain", choices=DOMAINS)
    inc.add_argument("-t", "--topic", help=t("scenario tag, e.g. slurm, kubernetes, bcm, mig, infiniband"))
    inc.add_argument("--id", help=t("retry a specific scenario (code or id) as an incident; objectives stay hidden"))
    mock = sub.add_parser("mock", help=t("full mock exam: 35 questions, then 3 labs, in 120 minutes"))
    mock.add_argument("--labs-only", action="store_true", help=t("the 3 labs alone in 40 minutes (exam-day pacing)"))
    ex = sub.add_parser("exam", help=t("timed question drill"))
    ex.add_argument("-n", type=_positive, default=60, help=t("number of questions (default 60)"))
    ex.add_argument("-m", type=_positive, default=120, help=t("minutes (default 120)"))
    ex.add_argument("-d", "--domain", choices=DOMAINS)
    sub.add_parser("sandbox", help=t("healthy cluster, nothing graded"))
    sub.add_parser("progress", help=t("your scores and weakest domain"))
    sub.add_parser("next", help=t("what to practise next"))
    sub.add_parser("plan", help=t("a four-week study schedule covering every scenario"))
    sub.add_parser("validate", help=t("check scenarios and questions"))
    sub.add_parser("doctor", help=t("show version, environment and where solutions come from"))
    return p


def main(argv: list[str] | None = None) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    # Parse the global language option first so help and parser errors use the selected language.
    selector = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    selector.add_argument("--lang", choices=("en", "zh", "zh-CN"), default="en")
    requested, rest = selector.parse_known_args(words)
    lang = "zh" if requested.lang in ("zh", "zh-CN") else "en"
    args = build_parser(lang).parse_args(rest)
    ui = UI(color=not args.no_color, history_file=config.home() / "history", lang=lang)
    try:
        if args.cmd is None:
            menu(ui)
        elif args.cmd == "list":
            list_scenarios(ui)
        elif args.cmd == "incident":
            return start_incident(ui, domain=args.domain, tag=args.topic, sid=args.id)
        elif args.cmd == "lab":
            s = sc.find(args.id)
            if args.variant is not None:
                if not 1 <= args.variant <= max(1, len(s.variants)):
                    ui.out(ui.red(ui.t("{0} has {1} variant(s).", s.id, len(s.variants) or 1)))
                    return 1
                s = s.variant(args.variant - 1) if s.variants else s
            run_lab(ui, s)
        elif args.cmd == "mock":
            run_mock(ui, labs_only=args.labs_only)
        elif args.cmd == "exam":
            run_exam(ui, n=args.n, minutes=args.m, domain=args.domain)
        elif args.cmd == "sandbox":
            run_lab(ui, None)
        elif args.cmd == "progress":
            show_progress(ui)
        elif args.cmd == "next":
            show_next(ui)
        elif args.cmd == "plan":
            show_plan(ui)
        elif args.cmd == "validate":
            return validate(ui)
        elif args.cmd == "doctor":
            return doctor(ui)
    except KeyError as e:
        ui.out(ui.red(ui.t("Unknown scenario {0}. Run: greenray list", e)))
        return 1
    except KeyboardInterrupt:
        ui.out("")
    return 0


if __name__ == "__main__":
    sys.exit(main())
