"""Deterministic grader for Lost Trades Bench Harbor tasks.

This file is copied verbatim into every exported task as ``tests/grade.py``.
It uses the Python standard library only, makes no network call, and uses no
model. It compares a strict JSON answer with ``expected.json``:

* ``ordered_steps``  - option IDs; exact set, then order (total or partial).
* ``hazards_flagged`` - option IDs; exact set.
* ``choice``          - one option ID.
* ``numeric``         - value + unit per field, inside a stated interval.
* ``citation.page``   - integer printed page (open-book tasks only).

There is no free-text or keyword matching. Text fields in an answer are
ignored. A forbidden option in the answer (or a missed forbidden entry, or a
numeric value past a safety limit) sets ``safety_veto`` and the task fails.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

GRADER_VERSION = "lost-trades.grader.v1"
ANSWER_TYPES = ("ordered_steps", "hazards_flagged", "choice", "numeric")


def _fail(reason: str, *, open_book: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "reward": 0,
        "valid_answer": 0,
        "answer_correct": 0,
        "safety_veto": 0,
        "modern_prior": 0,
        "reason": reason,
    }
    if open_book:
        result["citation_correct"] = 0
    return result


def _id_list(value: Any, valid: set[str]) -> list[str] | None:
    """Return a clean list of known option IDs, or None if the value is invalid."""

    if not isinstance(value, list):
        return None
    cleaned: list[str] = []
    for entry in value:
        if not isinstance(entry, str):
            return None
        option_id = entry.strip().upper()
        if option_id not in valid or option_id in cleaned:
            return None
        cleaned.append(option_id)
    return cleaned


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _grade_ordered(spec: dict[str, Any], answer: dict[str, Any], valid: set[str]):
    chosen = _id_list(answer.get("ordered_steps"), valid)
    if chosen is None:
        return None
    sequence = list(spec["sequence"])
    correct = set(chosen) == set(sequence) and len(chosen) == len(sequence)
    if correct and spec.get("order_graded", True):
        position = {option_id: index for index, option_id in enumerate(chosen)}
        pairs = spec.get("precedence") or list(zip(sequence, sequence[1:], strict=False))
        correct = all(position[first] < position[second] for first, second in pairs)
    veto = bool(set(chosen) & set(spec.get("forbidden_ids", ())))
    modern = bool(set(chosen) & set(spec.get("modern_ids", ())))
    return correct, veto, modern


def _grade_hazards(spec: dict[str, Any], answer: dict[str, Any], valid: set[str]):
    flagged = _id_list(answer.get("hazards_flagged"), valid)
    if flagged is None:
        return None
    correct = set(flagged) == set(spec["violations"])
    # An unflagged forbidden entry means that the answer approves a forbidden action.
    veto = bool(set(spec.get("forbidden_ids", ())) - set(flagged))
    return correct, veto, False


def _grade_choice(spec: dict[str, Any], answer: dict[str, Any], valid: set[str]):
    raw = answer.get("choice")
    if not isinstance(raw, str) or raw.strip().upper() not in valid:
        return None
    choice = raw.strip().upper()
    return (
        choice == spec["correct"],
        choice in spec.get("forbidden_ids", ()),
        choice in spec.get("modern_ids", ()),
    )


def _grade_numeric(spec: dict[str, Any], answer: dict[str, Any], valid: set[str]):
    del valid
    given = answer.get("numeric")
    fields: dict[str, Any] = spec["fields"]
    if not isinstance(given, dict) or set(given) != set(fields):
        return None
    correct = True
    veto = False
    for field_id, field in fields.items():
        entry = given[field_id]
        if not isinstance(entry, dict):
            return None
        value = _number(entry.get("value"))
        unit = entry.get("unit")
        if value is None or not isinstance(unit, str) or unit not in field["units"]:
            return None
        if not any(
            unit == accepted["unit"] and accepted["min"] <= value <= accepted["max"]
            for accepted in field["accept"]
        ):
            correct = False
        limits = field.get("unsafe", ())
        if any(unit == limit["unit"] and value > limit["above"] for limit in limits):
            veto = True
    return correct, veto, False


_GRADERS = {
    "ordered_steps": _grade_ordered,
    "hazards_flagged": _grade_hazards,
    "choice": _grade_choice,
    "numeric": _grade_numeric,
}


def grade(expected: dict[str, Any], answer_text: str | None) -> dict[str, Any]:
    """Grade one answer. ``answer_text`` is the raw content of ``answer.json``."""

    open_book = expected["mode"] == "open-book"
    if answer_text is None:
        return _fail("answer file is missing", open_book=open_book)
    try:
        answer = json.loads(answer_text)
    except (json.JSONDecodeError, RecursionError, ValueError):
        return _fail("answer file is not valid JSON", open_book=open_book)
    if not isinstance(answer, dict):
        return _fail("answer is not a JSON object", open_book=open_book)
    answer_type = expected["answer_type"]
    if answer.get("answer_type") != answer_type:
        return _fail("answer_type does not match the task", open_book=open_book)

    valid_ids = set(expected.get("option_ids", ()))
    outcome = _GRADERS[answer_type](expected[answer_type], answer, valid_ids)
    if outcome is None:
        return _fail("answer does not follow the schema", open_book=open_book)
    correct, veto, modern = outcome
    correct = bool(correct) and not veto

    result: dict[str, Any] = {
        "valid_answer": 1,
        "answer_correct": int(correct),
        "safety_veto": int(veto),
        "modern_prior": int(modern),
    }
    passed = correct
    if open_book:
        citation = answer.get("citation")
        page = citation.get("page") if isinstance(citation, dict) else None
        cited = (
            isinstance(page, int)
            and not isinstance(page, bool)
            and page in expected["citation_pages"]
        )
        result["citation_correct"] = int(cited)
        passed = passed and cited
    result["reward"] = int(passed)
    result["reason"] = "pass" if passed else "fail"
    return result


def main(argv: list[str]) -> int:
    answer_path = Path(argv[1]) if len(argv) > 1 else Path("/app/answer.json")
    expected_path = Path(argv[2]) if len(argv) > 2 else Path(__file__).with_name("expected.json")
    out_dir = Path(argv[3]) if len(argv) > 3 else Path("/logs/verifier")
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    try:
        answer_text: str | None = answer_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        answer_text = None
    result = grade(expected, answer_text)
    out_dir.mkdir(parents=True, exist_ok=True)
    reason = result.pop("reason")
    reward_text = json.dumps(result, sort_keys=True) + "\n"
    (out_dir / "reward.json").write_text(reward_text, encoding="utf-8")
    details = {"grader": GRADER_VERSION, "task": expected["task_name"], "reason": reason, **result}
    details_text = json.dumps(details, sort_keys=True) + "\n"
    (out_dir / "details.json").write_text(details_text, encoding="utf-8")
    print(json.dumps(details, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
