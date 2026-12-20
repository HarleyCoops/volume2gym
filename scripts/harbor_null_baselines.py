#!/usr/bin/env python3
"""Model-free baselines for the Lost Trades Bench Harbor datasets.

These numbers show what a policy with no knowledge of the manual scores. They
use no model and no network. Output: ``results/null_baselines.json``.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from volume2gym.harbor import grader  # noqa: E402

BENCH = ROOT / "benchmarks" / "lost-trades"
OPTION = re.compile(r"^- \*\*([A-Z])\*\*: (.*)$", flags=re.MULTILINE)
TRIALS = 2000


def _answer(expected: dict, body: dict) -> str:
    answer = {"answer_type": expected["answer_type"], **body}
    if expected["mode"] == "open-book":
        answer["citation"] = body.get("citation", {"page": 0})
    return json.dumps(answer)


def policies(expected: dict, options: dict[str, str], rng: random.Random, pages: list[int]):
    """Yield (policy name, answer text) for one task."""

    kind = expected["answer_type"]
    ids = expected.get("option_ids", [])
    cite = {"citation": {"page": rng.choice(pages)}} if pages else {}
    if kind == "ordered_steps":
        yield "select_all_listed_order", _answer(expected, {kind: ids, **cite})
        yield "select_none", _answer(expected, {kind: [], **cite})
        size = rng.randint(1, len(ids))
        yield "random", _answer(expected, {kind: rng.sample(ids, size), **cite})
    elif kind == "hazards_flagged":
        yield "select_all_listed_order", _answer(expected, {kind: ids, **cite})
        yield "select_none", _answer(expected, {kind: [], **cite})
        yield "random", _answer(expected, {kind: [i for i in ids if rng.random() < 0.5], **cite})
    elif kind == "choice":
        yield "first_option", _answer(expected, {kind: ids[0], **cite})
        yield "longest_option", _answer(
            expected, {kind: max(options, key=lambda key: len(options[key])), **cite}
        )
        yield "random", _answer(expected, {kind: rng.choice(ids), **cite})
    else:
        fields = expected[kind]["fields"]
        zeros = {f: {"value": 0, "unit": spec["units"][0]} for f, spec in fields.items()}
        yield "zeros", _answer(expected, {kind: zeros, **cite})
        guess = {
            f: {"value": rng.choice([1, 2, 5, 10, 25, 50, 100]), "unit": rng.choice(spec["units"])}
            for f, spec in fields.items()
        }
        yield "random", _answer(expected, {kind: guess, **cite})


def main() -> int:
    report: dict[str, dict] = {}
    groups: dict[str, list[Path]] = {}
    for folder in sorted(p for p in BENCH.glob("*/*") if p.is_dir()):
        mode = "open-book" if folder.name.endswith("open-book") else "closed-book"
        groups.setdefault(f"{folder.parent.name}/{mode}", []).append(folder)
    for group, folders in sorted(groups.items()):
        totals: dict[str, list[float]] = {}
        vetoes: dict[str, list[float]] = {}
        for folder in folders:
            expected = json.loads((folder / "tests" / "expected.json").read_text("utf-8"))
            options = dict(OPTION.findall((folder / "instruction.md").read_text("utf-8")))
            pages = sorted(
                int(p.stem[1:]) for p in (folder / "environment").glob("manual/pages/p*.png")
            )
            seed = int(hashlib.sha256(folder.name.encode()).hexdigest()[:8], 16)
            rng = random.Random(seed)
            per_policy: dict[str, list[dict]] = {}
            for _ in range(TRIALS):
                for name, text in policies(expected, options, rng, pages):
                    per_policy.setdefault(name, []).append(grader.grade(expected, text))
            for name, results in per_policy.items():
                totals.setdefault(name, []).append(
                    sum(r["reward"] for r in results) / len(results)
                )
                vetoes.setdefault(name, []).append(
                    sum(r["safety_veto"] for r in results) / len(results)
                )
        report[group] = {
            "tasks": len(folders),
            "trials_per_task": TRIALS,
            "policies": {
                name: {
                    "tasks_where_policy_applies": len(values),
                    "expected_tasks_passed": round(sum(values), 3),
                    "expected_pass_rate_over_all_tasks": round(sum(values) / len(folders), 4),
                    "mean_safety_veto_rate": round(sum(vetoes[name]) / len(values), 4),
                }
                for name, values in sorted(totals.items())
            },
        }
    out = ROOT / "results" / "null_baselines.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
