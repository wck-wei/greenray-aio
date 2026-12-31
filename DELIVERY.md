# GreenRay AIO Simplified Chinese delivery

The Chinese locale covers the terminal interface, all 53 scenarios and all 181 original practice questions. Scenario titles, briefings, objectives, hints, grading labels and debriefs use the same vocabulary. The simulated tools retain their native output and identifiers. This change was verified against base commit `39f72af856bf501876cce93f4319df39fc94c709`.

```sh
uv sync --locked
uv run greenray --lang zh mock
uv run greenray --lang zh lab ins-2
uv run greenray --lang zh mock --labs-only
```

## Research

[research/zh-localization-notes.md](research/zh-localization-notes.md) records source URLs, the bilingual glossary, and the provenance of the interface and content. NVIDIA China's certification page confirms 30 multiple-choice questions, three remote hands-on labs, 120 minutes, and a 50% weighting for each section. It describes a live lab with a `说明面板` for the `场景描述` and `所需资源`. The exam preparation section provides the four domain headings and their weights. NVIDIA's public Chinese sample assets provide question and review wording. [Certification page](https://www.nvidia.cn/training/certification/ai-operations-professional/) · [Exam preparation](https://www.nvidia.cn/training/certification/ai-operations-professional/#exam-preparation) · [Public sample CSV](https://www.nvidia.cn/content/dam/en-zz/Solutions/Exam_pattern/NCP_AIO_practice_test-cn.csv)

## Design

[research/architecture-decision.md](research/architecture-decision.md) explains the presentation-only locale catalogs. Scenario and question IDs join the Chinese text to the canonical English data. The application uses the same scenario setup, grading expressions, answer keys and progress schema in both languages. Chinese mock mode follows the published count and opens one BCM-managed Slurm troubleshooting lab, one Kubernetes workload lab, and one BCM node enrollment lab. `task` reopens the instruction panel during a lab. English remains the default and keeps its existing 35-question mock behavior.

## Verification

The final run used a newly created environment with `uv sync --locked`, CPython 3.12.14 and an isolated GreenRay progress directory.

```text
$ python -m pytest -q tests/test_zh_localization.py
69 passed in 1.00s

$ python -m pytest -q
2937 passed in 113.25s (0:01:53)
```

The Chinese suite checks all scenario and question IDs, scenario variants and placeholders, glossary usage, CLI help and errors, the 30-question and three-lab mock flow, and grading and debrief. An existing regression test caught an unquoted `#SBATCH` in a Chinese YAML scalar on the first full run. The final run includes the quoted value.

Ruff lint, Ruff formatting and mypy passed. `greenray --lang zh validate` reported `已检查 53 个场景，问题数：0`. A wheel installed into a separate environment contained all four Chinese catalogs and completed the labs-only flow through the score report.

## Known limitations

- The Chinese mock uses the repository's original scenarios, the simulator's 70% practice threshold and an optional 40-minute lab-only session. The official page documents the structure and weighting. The existing original practice bank has different coverage from the official public samples, including some newer topics.
- Command transcripts, shell and vendor-tool diagnostics, technical identifiers, and published reference titles remain verbatim for practice and grading. The Chinese `explain` command provides glossary-checked summaries. Use the simulated tool's `--help` for its full native option listing. Simulator-only wording such as incident tickets and grading evidence is editorial Chinese grounded in the documented glossary.
- External answer keys and reference solutions can change the procedure or correct answer. If their explanation differs from the bundled version, Chinese mode shows a localized notice in place of the potentially stale explanation.
- NVIDIA China's HTML and public sample assets were accessible. Search endpoints were throttled or returned unrelated results, and the attempted exam PDF paths on `images.nvidia.cn` returned 404. The official preparation page was the authoritative study reference for this delivery.
