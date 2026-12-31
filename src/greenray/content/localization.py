"""Presentation catalogs. Domain keys and executable simulator data stay canonical."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from . import solutions

if TYPE_CHECKING:
    from .scenarios import Scenario

LOCALE_DIR = Path(__file__).resolve().parent.parent / "data" / "locales"


@cache
def catalog(language: str, name: str) -> dict:
    return yaml.safe_load((LOCALE_DIR / language / f"{name}.yaml").read_text(encoding="utf-8"))


class Locale:
    def __init__(self, language: str = "en") -> None:
        self.language = language

    @property
    def chinese(self) -> bool:
        return self.language == "zh"

    def text(self, message: str, *values: object) -> str:
        if self.chinese:
            message = self._entry("messages", message)
        return message.format(*values) if values else message

    def _entry(self, catalog_name: str, key: str):
        try:
            return catalog(self.language, catalog_name)[key]
        except KeyError:
            raise ValueError(f"Missing {self.language} translation in {catalog_name}: {key!r}") from None

    def missing_solutions(self) -> str:
        if not self.chinese:
            return solutions.missing_message()
        paths = [*solutions.candidates(), solutions.BUNDLED]
        return self.text("Solutions are unavailable.") + "\n" + "\n".join(f"  {path}" for path in paths)

    def scenario(self, scenario: Scenario, field: str):
        if not self.chinese:
            return getattr(scenario, field)
        from .scenarios import fill

        return fill(self._entry("scenarios", scenario.id)[field], scenario.params)

    def solution_prose(self, scenario: Scenario, field: str):
        source = getattr(scenario, field)
        if not self.chinese or not source:
            return source
        from .scenarios import fill

        bundled = bundled_yaml(f"scenarios/{scenario.id}.yaml")
        if source == fill(bundled.get(field), scenario.params):
            return self.scenario(scenario, field)
        # External solutions may change the procedure and make bundled prose misleading.
        notice = self.text("This external solution has no Chinese explanation.")
        return [notice] if isinstance(source, list) else notice

    def question(self, question: dict) -> dict:
        if not self.chinese:
            return question
        entry = self._entry("questions", question["id"])
        bundled = bundled_yaml(f"questions/{question['_file']}").get(question["id"], {})
        explanation = entry["explanation"]
        if any(question.get(key) != bundled.get(key) for key in ("answer", "explanation")):
            explanation = self.text("This external solution has no Chinese explanation.")
        return {**question, "question": entry["question"], "choices": entry["choices"], "explanation": explanation}


@cache
def bundled_yaml(relative: str) -> dict:
    path = solutions.BUNDLED / relative
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
