#!/usr/bin/env python3
"""Export compiled ac-repair-1959-v0 tasks into the Prime Model Factory verifiers.v1 package."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from volume2gym.exporters import reference_answer
from volume2gym.pipeline import compile_build, load_build


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    volume_dir = repo_root / "volumes" / "ac-repair-1959-v0"
    descriptor = json.loads((volume_dir / "volume.json").read_text(encoding="utf-8"))
    units_path = volume_dir / descriptor["corpus"]["units_path"]
    units_by_id = {u["unit_id"]: u for u in json.loads(units_path.read_text(encoding="utf-8"))}

    dest = repo_root / "environments" / "ac_repair_1959" / "ac_repair_1959" / "data" / "tasks.jsonl"
    dest.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="sync-ac-env-") as tmp:
        build_dir = Path(tmp) / "build"
        compile_build(
            volume_id="ac-repair-1959-v0",
            output_dir=build_dir,
            canonical_units_path=units_path,
            document_id=descriptor["document"]["document_id"],
            seed=int(descriptor["build"]["seed"]),
            group_by=descriptor["build"]["group_by"],
            source_revision=descriptor["document"]["source_revision"],
        )
        loaded = load_build(build_dir)

    lines: list[str] = []
    for task in loaded.tasks:
        uid = task.knowledge_unit_ids[0]
        unit = units_by_id[uid]
        gold = json.dumps(reference_answer(task).model_dump(mode="json"), sort_keys=True)
        record = {
            "task_id": task.task_id,
            "unit_id": uid,
            "title": unit["title"],
            "section": unit.get("section", ""),
            "conditions": unit.get("conditions", []),
            "rule_family": task.rule_family,
            "task_family": task.task_family.value,
            "split": task.split.value if task.split else "train",
            "prompt": task.prompt,
            "answer_key": task.answer_key.model_dump(mode="json"),
            "citations": [c.model_dump(mode="json") for c in task.citations],
            "gold_completion": gold,
        }
        lines.append(json.dumps(record, ensure_ascii=False, sort_keys=True))

    dest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Exported {len(lines)} tasks to {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
