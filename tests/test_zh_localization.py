"""Simplified Chinese content and the installed CLI's learner-facing paths."""

from __future__ import annotations

import re
from collections import Counter
from functools import partial
from string import Formatter

import pytest

from greenray import cli
from greenray.app import mock, progress
from greenray.content import questions as qb
from greenray.content import scenarios as sc
from greenray.content.domains import DOMAINS
from greenray.content.localization import Locale, catalog

HAN = re.compile(r"[\u3400-\u9fff]")
# Diagnostic output and product names are literal, as explained in the glossary.
LITERAL_PHRASES = (
    "DOCA Telemetry Service",
    "GPU Feature Discovery",
    "NVIDIA Container Toolkit",
    "NVIDIA Network Operator",
    "NVIDIA NGC Helm",
    "NVIDIA Mission Control",
    "Research manager",
    "SW Power Cap",
    "Pending: Yes",
    "Pending: No",
    "Remapping Failure Occurred: No",
    "Remapping Failure Occurred: Yes",
)
ENGLISH_PROSE = re.compile(r"(?i)\b(?:the|your|which|should|after|before|from|with|that|these) +[a-z]{2,}\b")


def assert_chinese_prose(value: str) -> None:
    assert isinstance(value, str) and value.strip() and HAN.search(value), value
    prose = re.sub(r"`[^`\n]*`", "", value)
    for phrase in LITERAL_PHRASES:
        prose = prose.replace(phrase, "")
    assert not ENGLISH_PROSE.search(prose), value


@pytest.mark.parametrize("scenario", sc.load_all(), ids=lambda s: s.code)
def test_each_scenario_has_complete_chinese_content(scenario):
    entry = catalog("zh", "scenarios")[scenario.id]
    assert set(entry) == {
        "title",
        "briefing",
        "objectives",
        "hints",
        "checks",
        "resources",
        "explanation",
        "edge_cases",
    }
    expected_keys = set(scenario.variants[0]) if scenario.variants else set()
    for field, value in entry.items():
        if field in {"objectives", "hints", "checks"}:
            assert len(value) == len(getattr(scenario, field)), (scenario.id, field)
        for line in value if isinstance(value, list) else [value]:
            assert_chinese_prose(line)
            assert set(sc.PLACEHOLDER.findall(line)) <= expected_keys
    for variant in scenario.all_variants():
        for field, value in entry.items():
            rendered = Locale("zh").scenario(variant, field)
            assert not any(
                sc.PLACEHOLDER.search(line) for line in (rendered if isinstance(value, list) else [rendered])
            )


def test_catalog_coverage_and_question_choices():
    bank = {q["id"]: q for q in qb.load_bank()}
    localized = catalog("zh", "questions")
    assert set(catalog("zh", "scenarios")) == {s.id for s in sc.load_all()}
    assert set(localized) == set(bank)
    counts = Counter(bank[qid]["domain"] for qid in localized)
    assert set(counts) == set(DOMAINS)
    assert min(counts.values()) >= 20  # every domain can serve the CLI's 20-question drill
    for qid, zh in localized.items():
        q = bank[qid]
        assert set(zh) == {"question", "choices", "explanation"}
        assert len(zh["choices"]) == len(q["choices"])
        assert_chinese_prose(zh["question"])
        assert_chinese_prose(zh["explanation"])
        if len(q["answer"]) > 1:
            assert "请选择两项" in zh["question"], qid
        for english, chinese in zip(q["choices"], zh["choices"], strict=True):
            if HAN.search(chinese):
                assert_chinese_prose(chinese)
            else:
                # The only verbatim options are canonical commands, numbers or identifiers.
                assert chinese == english and not ENGLISH_PROSE.search(chinese), (qid, chinese)


def test_official_terminology_and_message_placeholders():
    messages = catalog("zh", "messages")
    labels = ("安装和部署", "管理", "工作负载管理", "故障排除和优化")
    assert [Locale("zh").text(domain) for domain in DOMAINS] == list(labels)
    assert messages["Instruction panel"] == "说明面板"
    assert messages["Scenario description"] == "场景描述"
    assert messages["Required resources"] == "所需资源"

    forbidden = (
        "安装与部署",
        "故障排查与优化",
        "故障排查和优化",
        "说明窗格",
        "描述面板",
        "远程实操题",
        "GPU 操作符",
        "GPU操作符",
        "容忍值",
        "无限带宽网络",
    )

    def strings(value):
        if isinstance(value, dict):
            for item in value.values():
                yield from strings(item)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)
        else:
            yield value

    for name in ("messages", "scenarios", "questions", "commands"):
        for value in strings(catalog("zh", name)):
            assert not any(term in value for term in forbidden), value
    for source, translation in messages.items():
        fields = [field for _, field, _, _ in Formatter().parse(source) if field is not None]
        if fields:
            rendered = translation.format(*range(max(map(int, fields)) + 1))
            assert "{" not in rendered and "}" not in rendered, source


@pytest.mark.parametrize(
    ("args", "inputs", "expected", "unexpected"),
    [
        (["--help"], [], ("用法", "考试主题", "显示版本并退出"), ("usage:", "show program")),
        (["list"], [], ("安装和部署", "采集 BCM 节点资产信息"), ("Installation and Deployment",)),
        (["doctor"], [], ("终端", "软件包", "场景数量"), ("not a tty", "bundled")),
        (["plan"], [], ("四周学习计划", "第 1 周", "第 1 天"), ("Four-week plan:", "Week 1:")),
        (["next"], [], ("后续练习", "安排依据"), ("Practise next", "Why:")),
        (["progress"], [], ("上机实验", "考试记录"), ("Hands-on scenarios", "Exams")),
        ([], ["help", "bogus", "q"], ("主菜单", "使用帮助", "无法识别"), ("Main menu", "Unknown choice")),
        (
            ["sandbox"],
            ["help", "explain nvidia-smi", "quit"],
            ("自由练习", "实验命令", "查询本机"),
            ("Sandbox", "What it does"),
        ),
        (["lab", "does-not-exist"], [], ("找不到场景", "greenray list"), ("Unknown scenario",)),
        (
            ["lab", "tsh-1", "--variant", "2"],
            ["hint", "check", "quit"],
            ("第 2/3 个变体", "提示", "诊断证据不足"),
            ("Objectives:", "Hint ", "{node}"),
        ),
        (
            ["incident", "--id", "tsh-1"],
            ["retry", "objectives", "y", "check", "quit"],
            ("故障工单", "第 2 次尝试", "引导练习"),
            ("Incident report", "Fresh attempt"),
        ),
    ],
)
def test_chinese_cli_feedback(monkeypatch, capsys, args, inputs, expected, unexpected):
    lines = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda prompt: (print(prompt, end=""), next(lines))[1])
    if args == ["--help"]:
        with pytest.raises(SystemExit, match="0"):
            cli.main(["--lang", "zh", *args])
    else:
        assert cli.main(["--lang", "zh", *args]) == (1 if "does-not-exist" in args else 0)
    output = capsys.readouterr().out
    assert all(word in output for word in expected), output
    assert all(word not in output for word in unexpected), output


def test_chinese_parser_error_and_locale_alias(capsys):
    with pytest.raises(SystemExit, match="2"):
        cli.main(["lab", "--lang=zh-CN"])
    assert "参数无效或不完整" in capsys.readouterr().err
    assert cli.main(["list", "--lang", "en"]) == 0
    assert "Installation and Deployment" in capsys.readouterr().out


def test_chinese_mock_runs_through_questions_three_labs_and_debrief(monkeypatch, capsys):
    seed = 7
    bank = qb.load_bank()
    picked = qb.pick(bank, mock.ZH_N_QUESTIONS, seed=seed)
    answers = [" ".join(qb.LETTERS[i] for i in q["answer"]) for q in picked]
    # Flag and answer all questions, then review the first answer before submitting.
    commands = [
        "q",
        "f",
        *answers,
        "n",
        "r",
        "1",
        "",
        "q",
        "s",
        "y",
        "q",
        "1",
        "help",
        "hint",
        "task",
        "back",
        "2",
        "back",
        "3",
        'cmsh -c "device; list"',
        "back",
        "f",
        "y",
        "y",
        "y",
        "y",
        "y",
    ]
    lines = iter(commands)
    monkeypatch.setattr(cli, "run_mock", partial(mock.run_mock, seed=seed))
    monkeypatch.setattr("builtins.input", lambda prompt: (print(prompt, end=""), next(lines))[1])
    assert cli.main(["--lang", "zh", "mock"]) == 0
    assert next(lines, None) is None
    result = progress.load()["exams"][-1]
    assert result["correct"] == result["total"] == 30
    assert len(result["labs"]) == 3
    output = capsys.readouterr().out
    assert output.count("=== 说明面板 ===") == 4
    for snippet in (
        "30 道多项选择题",
        "3 道远程上机实验题",
        "第 30 题，共 30 题",
        "已标记待检查",
        "提交前检查",
        "无法返回",
        "场景描述",
        "所需资源",
        "考试期间无法使用此命令",
        "分数报告",
        "正确答案",
        "参考解法",
        "解析",
    ):
        assert snippet in output, snippet
    for english in (
        "Question section",
        "Section 2 of 2",
        "Lab section",
        "Time is up",
        "Reference solution",
        "Success criteria",
        "not attempted",
        "No question is flagged",
        "Unknown scenario",
    ):
        assert english not in output, english
    assert not sc.PLACEHOLDER.search(output)


def test_chinese_guided_success_and_debrief(monkeypatch, capsys):
    scenario = sc.find("ins-2")
    lines = iter([*scenario.solution, "check", "y", "y", "已核对设备类别。", "", ""])
    monkeypatch.setattr("builtins.input", lambda prompt: (print(prompt, end=""), next(lines))[1])
    assert cli.main(["--lang", "zh", "lab", scenario.code]) == 0
    output = capsys.readouterr().out
    assert "修复成功" in output
    assert "参考解法和常见失误" in output
    assert "哪条证据能够确定故障原因" in output
    assert "All objectives met" not in output
    assert progress.load()["scenarios"][scenario.id]["passed"]
