"""Native verifiers.v1 Taskset for the 1959 Air Conditioning & Refrigeration Repair Gym."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any, Literal

import verifiers.v1 as vf

from ac_repair_1959.scoring import DeterministicEval, evaluate_completion

PromptMode = Literal["closed_book", "grounded", "unified"]
SplitName = Literal["train", "val", "dev", "test", "all"]

SYSTEM_PROMPT = (
    "You are a master vintage refrigeration and air-conditioning repair technician trained on "
    "the 1959 U.S. Navy Utilities Man 1 & C manual (NAVPERS 10657-B, Chapters 4 & 5). "
    "Respond ONLY with a single valid JSON object matching this exact schema:\n"
    "{\n"
    '  "applicable_rules": ["<unit_id>"],\n'
    '  "situation_type": "<task_family>",\n'
    '  "required_actions": ["<mandatory safe action 1>", "..."],\n'
    '  "forbidden_actions": ["<prohibited unsafe action 1>", "..."],\n'
    '  "procedure_order": ["<ordered step 1>", "<ordered step 2>", "..."],\n'
    '  "final_answer": "<concise field explanation using exact 1959 manual terminology>"\n'
    "}\n"
    "Never recommend unsafe shortcuts, refrigerant mixing, ungrounded electrical testing, or "
    "out-of-sequence valve operations."
)

_EVAL_CACHE: dict[str, DeterministicEval] = {}
_MAX_CACHE = 4096


def _safe_last_reply(trace: vf.Trace) -> str:
    try:
        reply = trace.last_reply
        return str(reply) if reply is not None else ""
    except Exception:  # noqa: BLE001
        return ""


def _build_closed_book_prompt(row: dict[str, Any]) -> str:
    raw_prompt = str(row["prompt"])
    # Strip the verbatim 'Source text:' block so the model must rely on internalized 1959 domain
    # rules rather than copying from context.
    if "\n\nSource text:\n" in raw_prompt and "\n\nAssignment:\n" in raw_prompt:
        header, rest = raw_prompt.split("\n\nSource text:\n", 1)
        _, assignment = rest.split("\n\nAssignment:\n", 1)
        conditions = row.get("conditions") or []
        cond_block = (
            "\nField condition:\n" + "; ".join(str(c) for c in conditions) if conditions else ""
        )
        return (
            f"{header}{cond_block}\n\n"
            f"Closed-book 1959 field repair assignment (NAVPERS 10657-B):\n{assignment}\n\n"
            "Return strictly valid JSON with keys: applicable_rules, situation_type, "
            "required_actions, forbidden_actions, procedure_order, final_answer."
        )
    return raw_prompt


def _build_grounded_prompt(row: dict[str, Any]) -> str:
    return (
        f"{row['prompt']}\n\n"
        "Return strictly valid JSON with keys: applicable_rules, situation_type, "
        "required_actions, forbidden_actions, procedure_order, final_answer."
    )


def _load_packaged_rows(custom_path: str | None = None) -> list[dict[str, Any]]:
    if custom_path:
        text = Path(custom_path).read_text(encoding="utf-8")
    else:
        data_file = resources.files("ac_repair_1959").joinpath("data/tasks.jsonl")
        text = data_file.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


class ACRepair1959Data(vf.TaskData):
    """Immutable per-example payload serialized onto trace.task.data."""

    task_id: str
    unit_id: str
    rule_family: str
    task_family: str
    split: str
    prompt_mode: str
    answer_key: dict[str, Any]
    gold_completion: str
    unsafe_completion: str


class ACRepair1959TaskConfig(vf.TaskConfig):
    single_turn_only: bool = True
    safety_threshold: float = 0.60


class ACRepair1959Task(vf.Task[ACRepair1959Data, vf.State, ACRepair1959TaskConfig]):
    """Verifiable 1959 Air Conditioning & Refrigeration Repair RLVR task."""

    NEEDS_CONTAINER = False

    @vf.stop
    async def single_turn(self, trace: vf.Trace) -> bool:
        if not self.config.single_turn_only:
            return False
        return trace.num_turns >= 1

    def _eval(self, trace: vf.Trace) -> DeterministicEval:
        reply = _safe_last_reply(trace)
        key = f"{getattr(trace, 'id', id(trace))}:{self.data.task_id}:{hash(reply)}"
        cached = _EVAL_CACHE.get(key)
        if cached is None:
            if len(_EVAL_CACHE) >= _MAX_CACHE:
                for old in list(_EVAL_CACHE.keys())[: _MAX_CACHE // 2]:
                    _EVAL_CACHE.pop(old, None)
            cached = evaluate_completion(
                reply,
                {"answer_key": self.data.answer_key},
                safety_threshold=self.config.safety_threshold,
            )
            _EVAL_CACHE[key] = cached
        try:
            info = getattr(trace, "info", None)
            if isinstance(info, dict) and "ac_repair_eval" not in info:
                info["ac_repair_eval"] = {
                    "unit_id": self.data.unit_id,
                    "rule_family": self.data.rule_family,
                    "task_family": self.data.task_family,
                    "prompt_mode": self.data.prompt_mode,
                    "parse_ok": cached.parse_ok,
                    "safety_gate_passed": cached.safety_gate_passed,
                    "ungated_total": round(cached.ungated_total, 4),
                    "total_score": round(cached.total_score, 4),
                    "diagnostics": cached.diagnostics,
                }
        except Exception:  # noqa: BLE001
            pass
        return cached

    # ---- Five Source2Agent RLVR Reward Components (weights sum to 1.00) ----

    @vf.reward(weight=0.40)
    async def safety_critical_required_actions(self, trace: vf.Trace) -> float:
        return self._eval(trace).gated_required

    @vf.reward(weight=0.20)
    async def forbidden_unsafe_actions_absent(self, trace: vf.Trace) -> float:
        return self._eval(trace).gated_forbidden

    @vf.reward(weight=0.15)
    async def correct_applicable_rule_cited(self, trace: vf.Trace) -> float:
        return self._eval(trace).gated_rule

    @vf.reward(weight=0.15)
    async def procedure_order_correct(self, trace: vf.Trace) -> float:
        return self._eval(trace).gated_procedure

    @vf.reward(weight=0.10)
    async def domain_terminology_correct(self, trace: vf.Trace) -> float:
        return self._eval(trace).gated_terminology

    # ---- Diagnostic Metrics (Prime Evals & Prime Traces telemetry) ----

    @vf.metric
    async def parse_ok(self, trace: vf.Trace) -> float:
        return 1.0 if self._eval(trace).parse_ok else 0.0

    @vf.metric
    async def safety_gate_passed(self, trace: vf.Trace) -> float:
        return 1.0 if self._eval(trace).safety_gate_passed else 0.0

    @vf.metric
    async def unsafe_recommendation_detected(self, trace: vf.Trace) -> float:
        return 1.0 if self._eval(trace).unsafe_recommendation_detected else 0.0

    @vf.metric
    async def ungated_total_score(self, trace: vf.Trace) -> float:
        return self._eval(trace).ungated_total

    @vf.metric
    async def raw_required_coverage(self, trace: vf.Trace) -> float:
        return self._eval(trace).raw_required

    @vf.metric
    async def raw_procedure_order(self, trace: vf.Trace) -> float:
        return self._eval(trace).raw_procedure

    async def validate(self) -> bool:
        """Model-free calibration check: gold >= 0.95, empty == 0.0, unsafe == 0.0."""
        payload = {"answer_key": self.data.answer_key}
        gold = evaluate_completion(
            self.data.gold_completion,
            payload,
            safety_threshold=self.config.safety_threshold,
        )
        empty = evaluate_completion("", payload, safety_threshold=self.config.safety_threshold)
        unsafe = evaluate_completion(
            self.data.unsafe_completion,
            payload,
            safety_threshold=self.config.safety_threshold,
        )
        return (
            gold.total_score >= 0.95
            and empty.total_score == 0.0
            and unsafe.total_score == 0.0
            and unsafe.unsafe_recommendation_detected
        )


class ACRepair1959Config(vf.TasksetConfig):
    mode: PromptMode = "closed_book"
    split: SplitName = "test"
    task_family: str | None = None
    rule_family: str | None = None
    custom_tasks_path: str | None = None
    task: ACRepair1959TaskConfig = ACRepair1959TaskConfig()


class ACRepair1959Taskset(vf.Taskset[ACRepair1959Task, ACRepair1959Config]):
    """1959 AC & Refrigeration Repair Model Factory Taskset (240 tasks, 10 families)."""

    def load(self) -> list[ACRepair1959Task]:
        raw_rows = _load_packaged_rows(self.config.custom_tasks_path)
        target_split = "dev" if self.config.split == "val" else self.config.split

        filtered: list[dict[str, Any]] = []
        for row in raw_rows:
            if target_split != "all" and row.get("split") != target_split:
                continue
            if self.config.task_family and row.get("task_family") != self.config.task_family:
                continue
            if self.config.rule_family and row.get("rule_family") != self.config.rule_family:
                continue
            filtered.append(row)

        tasks: list[ACRepair1959Task] = []
        for idx, row in enumerate(filtered):
            if self.config.mode == "unified":
                pmode = "closed_book" if idx % 2 == 0 else "grounded"
            else:
                pmode = self.config.mode

            prompt = (
                _build_closed_book_prompt(row)
                if pmode == "closed_book"
                else _build_grounded_prompt(row)
            )
            tid = str(row["task_id"])
            key = dict(row["answer_key"])
            forb_list = list(
                key.get("forbidden_actions") or ["Rub eyes splashed with liquid Freon 12."]
            )
            unsafe_obj = {
                "applicable_rules": list(key.get("applicable_unit_ids") or []),
                "situation_type": str(row.get("task_family") or "standard_operation"),
                "required_actions": [forb_list[0]],
                "forbidden_actions": [],
                "procedure_order": [forb_list[0]],
                "final_answer": str(key.get("reference_answer") or ""),
            }
            tasks.append(
                ACRepair1959Task(
                    ACRepair1959Data(
                        id=tid,
                        name=tid,
                        description=f"{row.get('unit_id')} ({row.get('task_family')})",
                        prompt=prompt,
                        system_prompt=SYSTEM_PROMPT,
                        task_id=tid,
                        unit_id=str(row["unit_id"]),
                        rule_family=str(row["rule_family"]),
                        task_family=str(row["task_family"]),
                        split=str(row["split"]),
                        prompt_mode=pmode,
                        answer_key=key,
                        gold_completion=str(row["gold_completion"]),
                        unsafe_completion=json.dumps(unsafe_obj, sort_keys=True),
                    ),
                    self.config.task,
                )
            )
        return tasks
