#!/usr/bin/env python3
"""Generate Lost Trades Bench Harbor task folders from volume annotations.

Examples:
    python scripts/export_harbor.py                 # write all datasets
    python scripts/export_harbor.py --check         # verify committed folders
    python scripts/export_harbor.py --self-test     # oracle / nop / garbage grading

The folders are generated. Do not edit them by hand; edit the annotations in
``volumes/<volume>/bench/`` and run this script again.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from volume2gym.harbor import grader  # noqa: E402
from volume2gym.harbor.export import Volume, export, tree_sha256  # noqa: E402

VOLUME_ID = "ac-repair-1959-v0"
TASKS = ROOT / "environments" / "ac_repair_1959" / "ac_repair_1959" / "data" / "tasks.jsonl"
BENCH = ROOT / "benchmarks" / "lost-trades"
# dataset folder -> export arguments
DATASETS: dict[str, dict] = {
    "ac1959": {"split": "test"},
    "ac1959-paraphrase": {"split": "test", "paraphrase": True},
    "ac1959-probe": {"split": None, "unit_ids": {"ac59-maint-03"}},
}

GARBAGE = (
    "",
    "not json",
    "[]",
    "{}",
    '{"answer_type": "choice"}',
    '{"answer_type": "ordered_steps", "ordered_steps": "A"}',
    '{"answer_type": "numeric", "numeric": {}}',
)


def build(out_root: Path) -> dict[str, dict]:
    volume = Volume.load(ROOT, VOLUME_ID, TASKS)
    return {
        name: export(volume, out_root / name, dataset=name, **arguments)
        for name, arguments in DATASETS.items()
    }


def self_test(bench: Path) -> list[str]:
    """Reference answers must pass; missing, empty and garbage answers must fail."""

    problems: list[str] = []
    for dataset in DATASETS:
        for folder in sorted(p for p in (bench / dataset).iterdir() if p.is_dir()):
            expected = json.loads((folder / "tests" / "expected.json").read_text("utf-8"))
            answer = (folder / "solution" / "answer.json").read_text("utf-8")
            if grader.grade(expected, answer)["reward"] != 1:
                problems.append(f"{folder.name}: reference answer does not pass")
            for bad in (None, *GARBAGE):
                if grader.grade(expected, bad)["reward"] != 0:
                    problems.append(f"{folder.name}: bad answer {bad!r} passes")
            for path in (folder / "instruction.md", *(folder / "environment").rglob("*")):
                if path.is_file() and path.suffix in {".md", ".txt", ""}:
                    text = path.read_text("utf-8")
                    if "ac59-" in text or "v2g-" in text:
                        problems.append(f"{path}: internal ID is visible to the agent")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="compare with committed folders")
    parser.add_argument("--self-test", action="store_true", help="grade oracle and bad answers")
    args = parser.parse_args()

    if args.check:
        with tempfile.TemporaryDirectory() as temp:
            build(Path(temp))
            stale = [
                name
                for name in DATASETS
                if not (BENCH / name).is_dir()
                or tree_sha256(Path(temp) / name) != tree_sha256(BENCH / name)
            ]
        if stale:
            print("stale Harbor datasets (run scripts/export_harbor.py):", ", ".join(stale))
            return 1
    else:
        for name, manifest in build(BENCH).items():
            skipped = len(manifest["skipped"])
            print(f"{name}: {manifest['task_count']} Harbor tasks, {skipped} skipped")

    if args.check or args.self_test:
        problems = self_test(BENCH)
        if problems:
            print("\n".join(problems))
            return 1
        print("Harbor datasets: reference answers pass, bad answers fail, no internal IDs visible")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
