#!/usr/bin/env python3
"""Prime Agent (INTELLECT-4) <-> Prime Model Factory closed-loop experiment driver.

Bridges Prime Model Factory evaluation/training rollouts (`prime eval samples` /
`prime train rollouts` / `prime traces`) back into Source2Agent's deterministic
`RewardLedger`, `FailureCluster`, and `CurriculumRequest` artifacts so Prime Agent
(`PrimeIntellect-ai/prime-agent` running `PrimeIntellect/INTELLECT-4`) can inspect
held-out failures in its Python REPL, generate targeted next-cycle curriculum, and
persist verified harness lessons via `/refine`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from volume2gym.artifacts import ArtifactStore
from volume2gym.failures import build_curriculum, cluster_failures
from volume2gym.models import ModelResponse
from volume2gym.pipeline import compile_build, load_build
from volume2gym.verifier import DeterministicVerifier


def fetch_prime_traces_rollouts(run_id: str, dest_jsonl: Path, limit: int = 100) -> Path:
    """Download raw traces for a Prime Model Factory eval or training run via `prime traces`."""

    env = {**os.environ, "PRIME_DISABLE_VERSION_CHECK": "1"}
    list_cmd = [
        "prime",
        "--plain",
        "traces",
        "list",
        "--run-id",
        run_id,
        "--limit",
        str(limit),
        "-o",
        "json",
    ]
    listed = subprocess.run(
        list_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=True,
    )
    items = json.loads(listed.stdout).get("items") or []
    dest_jsonl.parent.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for item in items:
        trace_id = item.get("trace_id")
        if not trace_id:
            continue
        get_cmd = [
            "prime",
            "--plain",
            "traces",
            "get",
            str(trace_id),
            "--raw",
            "-o",
            "json",
        ]
        fetched = subprocess.run(
            get_cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=True,
        )
        doc = json.loads(fetched.stdout)
        task_data = (doc.get("task") or {}).get("data") or {}
        task_id = str(task_data.get("task_id") or task_data.get("id") or item.get("task_id") or "")
        rows.append(
            {
                "trace_id": trace_id,
                "run_id": run_id,
                "task_id": task_id,
                "completion": str(doc.get("last_reply") or ""),
                "prime_reward": doc.get("reward"),
                "prime_metrics": doc.get("metrics") or {},
            }
        )

    dest_jsonl.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else ""),
        encoding="utf-8",
    )
    return dest_jsonl


def ingest_rollouts(
    *,
    volume_dir: Path,
    rollouts_jsonl: Path,
    output_dir: Path,
    model_id: str,
) -> dict[str, Any]:
    descriptor = json.loads((volume_dir / "volume.json").read_text(encoding="utf-8"))
    units_path = volume_dir / descriptor["corpus"]["units_path"]
    build_dir = output_dir / "compiled_build"
    compile_build(
        volume_id=str(descriptor["volume_id"]),
        output_dir=build_dir,
        canonical_units_path=units_path,
        document_id=str(descriptor["document"]["document_id"]),
        seed=int(descriptor["build"]["seed"]),
        group_by=str(descriptor["build"]["group_by"]),
        source_revision=str(descriptor["document"]["source_revision"]),
    )
    loaded = load_build(build_dir)
    tasks_by_id = {task.task_id: task for task in loaded.tasks}

    raw_rows = [
        json.loads(line)
        for line in rollouts_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    verifier = DeterministicVerifier()
    responses: list[ModelResponse] = []
    ledgers = []

    for idx, row in enumerate(raw_rows):
        task_id = str(row.get("task_id") or row.get("example_id") or row.get("id") or "")
        task = tasks_by_id.get(task_id)
        if task is None:
            continue
        completion = str(
            row.get("completion")
            or row.get("raw_text")
            or row.get("reply")
            or row.get("response")
            or ""
        )
        resp = ModelResponse(
            response_id=f"{task_id}.rollout.{idx}",
            task_id=task_id,
            raw_text=completion,
            model_id=model_id,
        )
        ledger = verifier.verify(task, resp)
        responses.append(resp)
        ledgers.append(ledger)

    clusters = cluster_failures(ledgers, tasks=loaded.tasks)
    curriculum = build_curriculum(clusters, loaded.tasks)

    store = ArtifactStore(output_dir)
    store.write_jsonl("responses.jsonl", responses)
    store.write_jsonl("reward_ledgers.jsonl", ledgers)
    store.write_jsonl("failure_clusters.jsonl", clusters)
    store.write_jsonl("next_curriculum.jsonl", curriculum)

    mean_score = (
        sum(float(item.total_score or 0.0) for item in ledgers) / len(ledgers) if ledgers else 0.0
    )
    summary = {
        "volume_id": descriptor["volume_id"],
        "model_id": model_id,
        "evaluated_rollouts": len(ledgers),
        "mean_strict_verifier_score": round(mean_score, 4),
        "failure_cluster_count": len(clusters),
        "next_curriculum_request_count": len(curriculum),
        "top_failure_components": [
            {"component": c.component, "count": c.count, "severity": c.severity.value}
            for c in clusters[:5]
        ],
    }
    store.write_json("cycle_summary.json", summary)
    return summary


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--volume-dir",
        type=Path,
        default=repo_root / "volumes" / "ac-repair-1959-v0",
    )
    parser.add_argument(
        "--rollouts",
        type=Path,
        default=None,
        help="Local rollouts JSONL file (optional if --prime-run-id is provided).",
    )
    parser.add_argument(
        "--prime-run-id",
        default=None,
        help="Prime Model Factory eval_id or training run_id to pull directly from Prime Traces.",
    )
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model-id", default="PrimeIntellect/INTELLECT-4")
    args = parser.parse_args()

    if args.rollouts is None and not args.prime_run_id:
        parser.error("Provide either --rollouts <path> or --prime-run-id <id>.")

    rollouts_path = args.rollouts
    if args.prime_run_id:
        target = rollouts_path or (args.output / f"prime_traces_{args.prime_run_id}.jsonl")
        rollouts_path = fetch_prime_traces_rollouts(
            str(args.prime_run_id),
            target,
            limit=args.limit,
        )

    assert rollouts_path is not None
    summary = ingest_rollouts(
        volume_dir=args.volume_dir,
        rollouts_jsonl=rollouts_path,
        output_dir=args.output,
        model_id=args.model_id,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
