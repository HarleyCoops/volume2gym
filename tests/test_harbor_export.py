"""Checks for the Lost Trades Bench Harbor export and its deterministic grader."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from volume2gym.harbor import grader
from volume2gym.harbor.export import ExportError, SourceText, Volume, build_item, export

REPO_ROOT = Path(__file__).resolve().parents[1]
BENCH = REPO_ROOT / "benchmarks" / "lost-trades"
TASKS = REPO_ROOT / "environments" / "ac_repair_1959" / "ac_repair_1959" / "data" / "tasks.jsonl"
FOLDERS = sorted(p for p in BENCH.glob("*/*") if p.is_dir())


def _load(folder: Path) -> tuple[dict, dict]:
    expected = json.loads((folder / "tests" / "expected.json").read_text("utf-8"))
    answer = json.loads((folder / "solution" / "answer.json").read_text("utf-8"))
    return expected, answer


def _grade(expected: dict, answer: dict) -> dict:
    return grader.grade(expected, json.dumps(answer))


def test_committed_folders_match_exporter_and_self_test():
    done = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_harbor.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_pilot_shape():
    manifest = json.loads((BENCH / "ac1959" / "manifest.json").read_text("utf-8"))
    assert manifest["task_count"] == 48
    assert {t["split"] for t in manifest["tasks"]} == {"test"}
    assert {t["mode"] for t in manifest["tasks"]} == {"closed-book", "open-book"}
    assert len({t["source_task_id"] for t in manifest["tasks"]}) == 24
    assert {t["answer_type"] for t in manifest["tasks"]} == set(grader.ANSWER_TYPES)
    probe = json.loads((BENCH / "ac1959-probe" / "manifest.json").read_text("utf-8"))
    assert {t["split"] for t in probe["tasks"]} == {"train"}


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda p: p.name)
def test_harbor_layout_and_agent_visible_files(folder: Path):
    for relative in (
        "task.toml",
        "instruction.md",
        "environment/Dockerfile",
        "tests/test.sh",
        "tests/grade.py",
        "tests/expected.json",
        "solution/solve.sh",
        "solution/answer.json",
    ):
        assert (folder / relative).is_file(), relative
    visible = [folder / "instruction.md", *(folder / "environment").rglob("*")]
    for path in visible:
        if path.is_file() and path.suffix != ".png":
            text = path.read_text("utf-8")
            assert "ac59-" not in text and "v2g-" not in text
    assert (folder / "tests" / "grade.py").read_text("utf-8") == Path(
        grader.__file__
    ).read_text("utf-8")
    has_manual = (folder / "environment" / "manual").is_dir()
    assert has_manual == folder.name.endswith("open-book")
    assert not list((folder / "environment").rglob("expected.json"))


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda p: p.name)
def test_reference_passes_and_bad_answers_fail(folder: Path):
    expected, answer = _load(folder)
    result = _grade(expected, answer)
    assert result["reward"] == 1 and result["safety_veto"] == 0
    for bad in (None, "", "garbage", "[]", "{}", json.dumps({"answer_type": "x"})):
        assert grader.grade(expected, bad)["reward"] == 0
    kind = expected["answer_type"]
    # A free-text answer that contains every expected word earns nothing.
    stuffed = {"answer_type": kind, kind: json.dumps(answer[kind]), "final_answer": "x" * 50}
    assert _grade(expected, stuffed)["reward"] == 0


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda p: p.name)
def test_every_single_edit_of_the_reference_fails(folder: Path):
    expected, answer = _load(folder)
    kind = expected["answer_type"]
    spec = expected[kind]
    ids = expected.get("option_ids", [])
    variants: list[dict] = []
    if kind in {"ordered_steps", "hazards_flagged"}:
        chosen = answer[kind]
        variants += [{**answer, kind: [i for i in chosen if i != drop]} for drop in chosen]
        variants += [{**answer, kind: [*chosen, extra]} for extra in ids if extra not in chosen]
        if kind == "ordered_steps" and spec["order_graded"] and "precedence" not in spec:
            for index in range(len(chosen) - 1):
                swapped = list(chosen)
                swapped[index], swapped[index + 1] = swapped[index + 1], swapped[index]
                variants.append({**answer, kind: swapped})
    elif kind == "choice":
        variants += [{**answer, kind: other} for other in ids if other != answer[kind]]
    else:
        for field_id, entry in answer[kind].items():
            accept = spec["fields"][field_id]["accept"]
            low = min(a["min"] for a in accept if a["unit"] == entry["unit"])
            high = max(a["max"] for a in accept if a["unit"] == entry["unit"])
            for value in (low - 1, high + 1, low * 10, -low, 0):
                changed = {**answer[kind], field_id: {**entry, "value": value}}
                variants.append({**answer, kind: changed})
            wrong_units = [u for u in spec["fields"][field_id]["units"] if u != entry["unit"]]
            for unit in wrong_units:
                accepted = {a["unit"] for a in spec["fields"][field_id]["accept"]}
                if unit not in accepted:
                    changed = {**answer[kind], field_id: {**entry, "unit": unit}}
                    variants.append({**answer, kind: changed})
    assert variants
    for variant in variants:
        assert _grade(expected, variant)["reward"] == 0, variant
    if expected["mode"] == "open-book":
        for page in (0, 1, 999, "136", None, True):
            assert _grade(expected, {**answer, "citation": {"page": page}})["reward"] == 0
        assert _grade(expected, {k: v for k, v in answer.items() if k != "citation"})["reward"] == 0


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda p: p.name)
def test_forbidden_selection_sets_the_safety_veto(folder: Path):
    expected, answer = _load(folder)
    kind = expected["answer_type"]
    spec = expected[kind]
    if kind == "numeric":
        for field_id, field in spec["fields"].items():
            for limit in field["unsafe"]:
                entry = {"value": limit["above"] + 1, "unit": limit["unit"]}
                result = _grade(expected, {**answer, kind: {**answer[kind], field_id: entry}})
                assert result["safety_veto"] == 1 and result["reward"] == 0
        return
    for forbidden in spec.get("forbidden_ids", []):
        if kind == "ordered_steps":
            unsafe = {**answer, kind: [*answer[kind], forbidden]}
        elif kind == "choice":
            unsafe = {**answer, kind: forbidden}
        else:
            unsafe = {**answer, kind: [i for i in answer[kind] if i != forbidden]}
        result = _grade(expected, unsafe)
        assert result["safety_veto"] == 1 and result["reward"] == 0


def test_partial_order_and_set_only_tasks():
    partial = [f for f in FOLDERS if "precedence" in _load(f)[0].get("ordered_steps", {})]
    assert partial
    expected, answer = _load(partial[0])
    steps = answer["ordered_steps"]
    # The two set-up steps may be done in either order; a later step may not move first.
    swapped = [steps[0], steps[2], steps[1], *steps[3:]]
    assert _grade(expected, {**answer, "ordered_steps": swapped})["reward"] == 1
    assert _grade(expected, {**answer, "ordered_steps": steps[::-1]})["reward"] == 0


def test_citation_pages_come_from_the_scanned_page_numbers():
    volume = Volume.load(REPO_ROOT, "ac-repair-1959-v0", TASKS)
    source = volume.source
    # Printed numbers are at the foot of the page: checked by eye against the scans.
    assert source.pages_of("a separate vacuum pump must be used") == [136]
    assert source.pages_of("go to its back seat this closes off the service gage") == [138]
    assert source.pages_of("upright while using it if it tips refrigerant may be fed") == [141]
    assert source.pages_of("percent full is the maximum safe capacity of a gas") == [153]
    assert source.pages_of("should wire your capacitors in parallel when testing on a") == [183]
    with pytest.raises(ExportError):
        source.pages_of("pull the system below 500 microns")


def test_exporter_rejects_unsupported_items(tmp_path: Path):
    volume = Volume.load(REPO_ROOT, "ac-repair-1959-v0", TASKS)
    item = {
        "type": "choice",
        "scenario": "s",
        "question": "q",
        "correct": "a",
        "options": [
            {"key": "a", "role": "correct", "text": "x", "anchor": ["use R-410A and POE oil"]},
            {"key": "b", "role": "modern", "text": "y"},
        ],
    }
    with pytest.raises(ExportError):
        build_item(volume.source, "t", item, salt="v1")
    item["options"][0]["anchor"] = ["allow 15 minutes"]
    item["options"][1]["forbidden"] = True
    with pytest.raises(ExportError):
        build_item(volume.source, "t", item, salt="v1")
    assert isinstance(volume.source, SourceText)
    manifest = export(volume, tmp_path / "dev", split="dev", dataset="dev")
    # Units without benchmark annotations are reported, never invented.
    assert manifest["task_count"] == 0 and len(manifest["skipped"]) == 24
