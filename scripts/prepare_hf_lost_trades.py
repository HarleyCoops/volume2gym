#!/usr/bin/env python3
"""Assemble the Hugging Face dataset folder for the Lost Trades Bench pilot.

This script only copies files into ``build/hf/lost-trades-bench-ac1959-pilot``.
It does not upload anything. Publishing needs an explicit decision by the owner.

``--without-answers`` leaves out ``solution/`` and ``tests/expected.json`` (use
this if the answers must stay private).
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "HarleyCooper/lost-trades-bench-ac1959-pilot"
OUT = ROOT / "build" / "hf" / "lost-trades-bench-ac1959-pilot"
DOCS = ("grading_spec.md", "harbor_notes.md", "contamination_and_validity.md")
RESULTS = ("pilot_baselines.md", "pilot_baselines.json", "null_baselines.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--without-answers", action="store_true")
    args = parser.parse_args()

    if OUT.exists():
        shutil.rmtree(OUT)
    ignore = (
        shutil.ignore_patterns("solution", "expected.json") if args.without_answers else None
    )
    shutil.copytree(ROOT / "benchmarks" / "lost-trades", OUT / "tasks", ignore=ignore)
    card = ROOT / "cards" / "huggingface" / "lost-trades-bench-ac1959-pilot" / "README.md"
    shutil.copy2(card, OUT / "README.md")
    for name in DOCS:
        (OUT / "docs").mkdir(exist_ok=True)
        shutil.copy2(ROOT / "docs" / name, OUT / "docs" / name)
    for name in RESULTS:
        (OUT / "results").mkdir(exist_ok=True)
        shutil.copy2(ROOT / "results" / name, OUT / "results" / name)
    volume = ROOT / "volumes" / "ac-repair-1959-v0"
    shutil.copy2(volume / "RIGHTS.md", OUT / "RIGHTS.md")
    shutil.copy2(volume / "pages" / "pages.json", OUT / "pages.json")
    shutil.copy2(ROOT / "LICENSE", OUT / "LICENSE")

    files = [p for p in OUT.rglob("*") if p.is_file()]
    size = sum(p.stat().st_size for p in files) / 1e6
    print(f"prepared {len(files)} files, {size:.1f} MB at {OUT.relative_to(ROOT)}")
    print(f"target dataset (NOT uploaded): {REPO_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
