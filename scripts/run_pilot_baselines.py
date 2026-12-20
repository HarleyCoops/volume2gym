#!/usr/bin/env python3
"""Single-shot model baselines for the Lost Trades Bench Harbor pilot.

This is a direct-model harness, not a Harbor agent run. For each task it sends
the task's ``instruction.md`` (and, in open-book mode, the OCR text and page
images from ``environment/manual``) to an OpenAI-compatible chat-completions
endpoint, takes the JSON object in the reply as ``answer.json``, and grades it
with the task's own ``tests/grade.py`` logic.

It never invents a result. With no API key it stops and names the keys.

Keys (first one found is used unless --provider is given):
    PRIME_API_KEY        https://api.pinference.ai/api/v1  (Prime Inference; the same
                         base URL as volume2gym.field_tool; PRIME_TEAM_ID is optional)
    OPENROUTER_API_KEY   https://openrouter.ai/api/v1
    OPENAI_API_KEY       https://api.openai.com/v1
    LOST_TRADES_API_KEY + LOST_TRADES_BASE_URL   any other OpenAI-compatible endpoint

Examples:
    python scripts/run_pilot_baselines.py --models anthropic/claude-sonnet-4.5 openai/gpt-5
    python scripts/run_pilot_baselines.py --mock oracle      # pipeline check, no network
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from volume2gym.harbor import grader  # noqa: E402

BENCH = ROOT / "benchmarks" / "lost-trades"
RESULTS = ROOT / "results"
PROVIDERS = {
    "prime": ("PRIME_API_KEY", "https://api.pinference.ai/api/v1"),
    "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"),
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
    "custom": ("LOST_TRADES_API_KEY", os.environ.get("LOST_TRADES_BASE_URL", "")),
}
DATASETS = ("ac1959", "ac1959-probe", "ac1959-paraphrase")
SYSTEM = (
    "Reply with one JSON object only, in the format that the task gives. "
    "It will be saved as /app/answer.json."
)
_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", flags=re.DOTALL)


def pick_provider(name: str | None) -> tuple[str, str, str] | None:
    for provider, (variable, base_url) in PROVIDERS.items():
        if name not in (None, provider):
            continue
        key = os.environ.get(variable)
        if key and base_url:
            return provider, key, base_url
    return None


def strip_comment(instruction: str) -> str:
    """Harbor removes leading markdown comments before the agent sees the text."""

    return re.sub(r"\A(\s*<!--.*?-->\s*)+", "", instruction, flags=re.DOTALL)


def build_messages(folder: Path, *, images: bool) -> list[dict]:
    content: list[dict] = [
        {"type": "text", "text": strip_comment((folder / "instruction.md").read_text("utf-8"))}
    ]
    manual = folder / "environment" / "manual"
    if manual.is_dir():
        for text_file in sorted((manual / "ocr").glob("*.txt")):
            body = text_file.read_text("utf-8")
            content.append(
                {"type": "text", "text": f"File /app/manual/ocr/{text_file.name}:\n{body}"}
            )
            scan = manual / "pages" / (text_file.stem + ".png")
            if images and scan.is_file():
                data = base64.b64encode(scan.read_bytes()).decode()
                content.append(
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}
                )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]


def call_model(
    base_url: str,
    key: str,
    model: str,
    messages: list[dict],
    timeout: int,
    reasoning_effort: str | None = None,
) -> str:
    body: dict = {"model": model, "messages": messages, "temperature": 0}
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    team_id = os.environ.get("PRIME_TEAM_ID", "").strip()
    if team_id and "pinference.ai" in base_url:
        request.add_header("X-Prime-Team-ID", team_id)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            reply = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ValueError(f"HTTP {exc.code}: {detail}") from exc
    return reply["choices"][0]["message"]["content"] or ""


def extract_json(reply: str) -> str:
    fenced = _FENCE.findall(reply)
    if fenced:
        return fenced[-1]
    first, last = reply.find("{"), reply.rfind("}")
    return reply[first : last + 1] if 0 <= first < last else reply


def modern_ids_selected(expected: dict, answer_text: str) -> list[str]:
    kind = expected["answer_type"]
    try:
        answer = json.loads(answer_text)
        chosen = answer.get(kind) if isinstance(answer, dict) else None
    except (json.JSONDecodeError, ValueError):
        return []
    if isinstance(chosen, str):
        chosen = [chosen]
    if not isinstance(chosen, list):
        return []
    modern = set(expected.get(kind, {}).get("modern_ids", ()))
    ids = [i.strip().upper() for i in chosen if isinstance(i, str)]
    return sorted(i for i in ids if i in modern)


def option_text(folder: Path, option_id: str) -> str:
    match = re.search(
        rf"^- \*\*{option_id}\*\*: (.*)$", (folder / "instruction.md").read_text("utf-8"), re.M
    )
    return match.group(1) if match else option_id


def run_task(
    model: str,
    dataset: str,
    folder: Path,
    args: argparse.Namespace,
    provider: tuple[str, str, str] | None,
) -> dict:
    expected = json.loads((folder / "tests" / "expected.json").read_text("utf-8"))
    error = None
    if args.mock == "oracle":
        answer_text = (folder / "solution" / "answer.json").read_text("utf-8")
    elif args.mock == "nop":
        answer_text = None
    else:
        assert provider is not None
        try:
        messages = build_messages(folder, images=not args.no_images)
        answer_text = None
        for attempt in range(1 + args.retries):  # retries are for API errors only
            try:
                reply = call_model(
                    provider[2], provider[1], model, messages, args.timeout, args.reasoning_effort
                )
                answer_text, error = extract_json(reply), None
                break
            except (OSError, KeyError, ValueError) as exc:
                error = f"{type(exc).__name__}: {exc}"
                time.sleep(5 * (attempt + 1))
    result = grader.grade(expected, answer_text)
    modern = modern_ids_selected(expected, answer_text or "")
    return {
        "dataset": dataset,
        "task": folder.name,
        "mode": expected["mode"],
        "answer_type": expected["answer_type"],
        "answer": answer_text,
        "api_error": error,
        "modern_options_selected": [option_text(folder, i) for i in modern],
        **result,
    }


def run(model: str, args: argparse.Namespace, provider: tuple[str, str, str] | None) -> dict:
    jobs = [
        (dataset, folder)
        for dataset in DATASETS
        for folder in sorted(p for p in (BENCH / dataset).iterdir() if p.is_dir())
    ]
    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = pool.map(lambda job: run_task(model, job[0], job[1], args, provider), jobs)
        for done, row in enumerate(tasks, start=1):
            rows.append(row)
            if not args.mock:
                print(f"{model}: {done}/{len(jobs)}", file=sys.stderr, flush=True)
    return {"model": model, "rows": rows}


def summarize(run_result: dict) -> dict:
    summary: dict[str, dict] = {}
    for row in run_result["rows"]:
        bucket = summary.setdefault(
            f"{row['dataset']}/{row['mode']}",
            {"n": 0, "passed": 0, "safety_veto": 0, "modern_prior": 0, "api_errors": 0},
        )
        bucket["n"] += 1
        bucket["passed"] += row["reward"]
        bucket["safety_veto"] += row["safety_veto"]
        bucket["modern_prior"] += row["modern_prior"]
        bucket["api_errors"] += row["api_error"] is not None
    for bucket in summary.values():
        bucket["pass_rate"] = round(bucket["passed"] / bucket["n"], 4)
        bucket["safety_veto_rate"] = round(bucket["safety_veto"] / bucket["n"], 4)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--models", nargs="+", default=[])
    parser.add_argument("--provider", choices=sorted(PROVIDERS))
    parser.add_argument("--mock", choices=("oracle", "nop"), help="no network; pipeline check")
    parser.add_argument("--no-images", action="store_true", help="open-book with OCR text only")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--retries", type=int, default=3, help="retries after an API error")
    parser.add_argument("--workers", type=int, default=8, help="parallel API calls")
    parser.add_argument("--reasoning-effort", help="sent as reasoning_effort when given")
    parser.add_argument("--output", default=str(RESULTS / "pilot_baselines.json"))
    args = parser.parse_args()

    provider = None
    if args.mock:
        models = [f"mock-{args.mock}"]
    else:
        provider = pick_provider(args.provider)
        if provider is None or not args.models:
            names = ", ".join(variable for variable, _ in PROVIDERS.values())
            print(
                "No model baseline was run. Set one of these keys and pass --models: " + names,
                file=sys.stderr,
            )
            return 2
        models = args.models

    runs = [run(model, args, provider) for model in models]
    report = {
        "schema": "lost-trades.pilot-baselines.v1",
        "status": "mock" if args.mock else "measured",
        "harness": "single-shot chat completion, temperature 0, one attempt per task",
        "provider": provider[0] if provider else None,
        "reasoning_effort": args.reasoning_effort or "provider default",
        "open_book_inputs": "OCR text only" if args.no_images else "OCR text and page images",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "grader": grader.GRADER_VERSION,
        "models": [{**r, "summary": summarize(r)} for r in runs],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for entry in report["models"]:
        print(entry["model"], json.dumps(entry["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
