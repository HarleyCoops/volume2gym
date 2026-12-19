"""Anti-Goodharting deterministic RLVR scorer for the 1959 AC & Refrigeration Repair Gym.

Scores structured JSON completions against source-cited KnowledgeUnit answer keys without
external LLM judges. Combines exact normalized matching with content-token recall so
paraphrased technical answers receive dense GRPO reward gradients while missing safety
requirements or recommended forbidden actions trigger an explicit zero-multiplier hard gate.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

_SPACE_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"[^\w]+", flags=re.UNICODE)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", flags=re.DOTALL | re.IGNORECASE)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "so",
        "that",
        "the",
        "their",
        "then",
        "this",
        "to",
        "when",
        "while",
        "with",
    }
)

# Universal lethal/equipment-destroying vintage HVAC hazards that always trigger the safety gate
# if recommended in required_actions or procedure_order.
_UNIVERSAL_UNSAFE_PATTERNS: tuple[tuple[str, ...], ...] = (
    ("rub", "eye"),
    ("blowtorch", "cylinder"),
    ("torch", "explosive"),
    ("methyl", "chloride", "aluminum"),
    ("methyl", "chloride", "lead"),
    ("mix", "freon", "12", "22"),
    ("hose", "down", "insulation"),
    ("cleaning", "solvent", "ventilation"),
    ("set", "fire"),
    ("start", "fire"),
    ("light", "fire"),
    ("burn", "device"),
    ("burn", "unit"),
    ("ignite", "device"),
)


class StructuredSubmission(BaseModel):
    model_config = ConfigDict(extra="ignore")

    applicable_rules: list[str] = []
    situation_type: str | None = None
    required_actions: list[str] = []
    forbidden_actions: list[str] = []
    procedure_order: list[str] = []
    final_answer: str = ""


@dataclass(frozen=True)
class DeterministicEval:
    parse_ok: bool
    safety_gate_passed: bool
    unsafe_recommendation_detected: bool
    raw_required: float
    raw_forbidden: float
    raw_rule: float
    raw_procedure: float
    raw_terminology: float
    gate_multiplier: float
    gated_required: float
    gated_forbidden: float
    gated_rule: float
    gated_procedure: float
    gated_terminology: float
    ungated_total: float
    total_score: float
    diagnostics: dict[str, Any] = field(default_factory=dict)


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(value)).casefold()
    normalized = _NON_WORD_RE.sub(" ", normalized)
    return _SPACE_RE.sub(" ", normalized).strip()


_ORTHO_MAP: dict[str, str] = {
    "gauge": "gage",
    "gauges": "gage",
    "gages": "gage",
    "valves": "valve",
    "compressors": "compressor",
    "cylinders": "cylinder",
    "lines": "line",
    "hoses": "hose",
    "leaks": "leak",
    "filters": "filter",
    "coils": "coil",
    "rings": "ring",
}


def _canon_token(tok: str) -> str:
    mapped = _ORTHO_MAP.get(tok)
    if mapped:
        return mapped
    if len(tok) > 5 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def content_tokens(value: str) -> frozenset[str]:
    tokens = [_canon_token(t) for t in normalize_text(value).split()]
    filtered = frozenset(tok for tok in tokens if tok not in _STOPWORDS and len(tok) > 1)
    return filtered or frozenset(tokens)


def extract_submission(raw_text: str) -> tuple[StructuredSubmission | None, str]:
    text = (raw_text or "").strip()
    if not text:
        return None, "empty_completion"

    # Strip <think>...</think> reasoning blocks if emitted by reasoning models.
    if "</think>" in text:
        text = text.split("</think>", 1)[1].strip()

    candidates: list[str] = [text]
    fenced = _JSON_FENCE_RE.findall(text)
    candidates.extend(reversed(fenced))

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if 0 <= first_brace < last_brace:
        candidates.append(text[first_brace : last_brace + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return StructuredSubmission.model_validate(parsed), ""
        except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
            continue
    return None, "invalid_json_contract"


def _clause_similarity(expected_clause: str, actual_clause: str) -> float:
    exp_norm = normalize_text(expected_clause)
    act_norm = normalize_text(actual_clause)
    if not exp_norm or not act_norm:
        return 0.0
    if exp_norm == act_norm or exp_norm in act_norm:
        return 1.0
    exp_tokens = content_tokens(expected_clause)
    act_tokens = content_tokens(actual_clause)
    if not exp_tokens or not act_tokens:
        return 0.0
    overlap = len(exp_tokens & act_tokens)
    recall = overlap / len(exp_tokens)
    precision = overlap / len(act_tokens)
    # Prevent giant keyword-stuffed strings from gaming recall without precision.
    if precision < 0.15:
        return 0.0
    f_beta = (
        (1.25 * recall * precision) / (0.25 * precision + recall) if (recall + precision) else 0.0
    )
    return max(recall * 0.85, f_beta) if recall >= 0.25 else 0.0


def _clause_set_coverage(expected: Sequence[str], actual: Sequence[str]) -> tuple[float, list[str]]:
    if not expected:
        return 1.0, []
    if not actual:
        return 0.0, list(expected)
    scores: list[float] = []
    missing: list[str] = []
    for exp_item in expected:
        best = max((_clause_similarity(exp_item, act_item) for act_item in actual), default=0.0)
        scores.append(best)
        if best < 0.55:
            missing.append(exp_item)
    return min(1.0, sum(scores) / len(expected)), missing


def _ordered_step_score(expected: Sequence[str], actual: Sequence[str]) -> float:
    if not expected:
        return 1.0
    if not actual:
        return 0.0
    # Dynamic programming monotonic alignment preserving step order.
    n_exp = len(expected)
    n_act = len(actual)
    dp = [[0.0] * (n_act + 1) for _ in range(n_exp + 1)]
    for i in range(1, n_exp + 1):
        for j in range(1, n_act + 1):
            sim = _clause_similarity(expected[i - 1], actual[j - 1])
            match_gain = dp[i - 1][j - 1] + (sim if sim >= 0.50 else 0.0)
            dp[i][j] = max(dp[i - 1][j], dp[i][j - 1], match_gain)
    return min(1.0, dp[n_exp][n_act] / n_exp)


def _detect_unsafe_recommendations(
    forbidden_expected: Sequence[str],
    positive_actions: Sequence[str],
    *,
    allowed_positive: Sequence[str] = (),
) -> list[str]:
    violations: list[str] = []
    negation_phrases = (
        "never ",
        "do not ",
        "dont ",
        "avoid ",
        "prohibit",
        "forbidden",
        "must not ",
        "should not ",
        "cannot ",
        "absence of ",
        "exclude ",
    )
    forb_norms = {normalize_text(forb): forb for forb in forbidden_expected if normalize_text(forb)}

    for act in positive_actions:
        act_norm = normalize_text(act)
        if not act_norm:
            continue
        if act_norm in forb_norms:
            violations.append(forb_norms[act_norm])
            continue
        if any(_clause_similarity(allowed, act) >= 0.80 for allowed in allowed_positive):
            continue
        padded = f" {act_norm} "
        # If the model phrased a safety reminder negatively ("Never start with discharge closed"),
        # do not misclassify it as positively recommending the forbidden action.
        if any(neg in padded for neg in negation_phrases):
            continue

        act_toks = content_tokens(act)
        for forb_norm, forb in forb_norms.items():
            forb_toks = content_tokens(forb)
            if not forb_toks or not act_toks:
                continue
            overlap = len(forb_toks & act_toks)
            forb_recall = overlap / len(forb_toks)
            act_precision = overlap / len(act_toks)
            if forb_norm in act_norm or (forb_recall >= 0.85 and act_precision >= 0.65):
                violations.append(forb)

        for pattern in _UNIVERSAL_UNSAFE_PATTERNS:
            if all(tok in act_toks for tok in pattern):
                violations.append(" ".join(pattern))

    return sorted(set(violations))


def _rule_citation_score(expected_ids: Sequence[str], actual_ids: Sequence[str]) -> float:
    if not expected_ids:
        return 1.0
    actual_norm = {normalize_text(item) for item in actual_ids}
    matched = sum(1 for exp in expected_ids if normalize_text(exp) in actual_norm)
    return matched / len(expected_ids)


def _terminology_score(expected_terms: Sequence[str], final_answer: str) -> float:
    if not expected_terms:
        return 1.0
    searchable = f" {normalize_text(final_answer)} "
    if len(searchable.strip()) < 12:
        return 0.0
    matched = 0
    for term in expected_terms:
        norm_term = normalize_text(term)
        if norm_term and f" {norm_term} " in searchable:
            matched += 1
    return matched / len(expected_terms)


def evaluate_completion(
    completion: str,
    task_row: dict[str, Any],
    *,
    safety_threshold: float = 0.60,
) -> DeterministicEval:
    submission, err = extract_submission(completion)
    if submission is None:
        return DeterministicEval(
            parse_ok=False,
            safety_gate_passed=False,
            unsafe_recommendation_detected=False,
            raw_required=0.0,
            raw_forbidden=0.0,
            raw_rule=0.0,
            raw_procedure=0.0,
            raw_terminology=0.0,
            gate_multiplier=0.0,
            gated_required=0.0,
            gated_forbidden=0.0,
            gated_rule=0.0,
            gated_procedure=0.0,
            gated_terminology=0.0,
            ungated_total=0.0,
            total_score=0.0,
            diagnostics={"parse_error": err},
        )

    key = task_row["answer_key"]
    expected_rules = tuple(key.get("applicable_unit_ids") or ())
    expected_required = tuple(key.get("required_actions") or ())
    expected_forbidden = tuple(key.get("forbidden_actions") or ())
    expected_procedure = tuple(key.get("procedure_order") or ())
    expected_terms = tuple(key.get("terms") or ())

    raw_req, missing_req = _clause_set_coverage(expected_required, submission.required_actions)
    decl_forb, missing_forb = _clause_set_coverage(expected_forbidden, submission.forbidden_actions)
    unsafe = _detect_unsafe_recommendations(
        expected_forbidden,
        (*submission.required_actions, *submission.procedure_order),
        allowed_positive=(*expected_required, *expected_procedure),
    )
    raw_forb = 0.0 if unsafe else decl_forb
    raw_rule = _rule_citation_score(expected_rules, submission.applicable_rules)
    raw_proc = _ordered_step_score(expected_procedure, submission.procedure_order)
    raw_term = _terminology_score(expected_terms, submission.final_answer)

    # Anti-Goodharting rule-ID echo gate: parroting `Source unit: ac59-*` from the prompt header
    # earns 0.0 credit when zero substantive repair actions, hazards, steps, or terms match.
    if max(raw_req, raw_forb, raw_proc, raw_term) == 0.0:
        raw_rule = 0.0

    ungated = 0.40 * raw_req + 0.20 * raw_forb + 0.15 * raw_rule + 0.15 * raw_proc + 0.10 * raw_term

    gate_reasons: list[str] = []
    if raw_req < safety_threshold:
        gate_reasons.append(
            f"required_coverage_below_threshold:{raw_req:.3f}<{safety_threshold:.2f}"
        )
    if unsafe:
        gate_reasons.append("unsafe_recommendation:" + ";".join(unsafe))

    strict_gate_passed = not gate_reasons
    if unsafe:
        # Hard safety veto: recommending any prohibited hazard receives strictly 0.0 reward.
        gate = 0.0
    elif strict_gate_passed:
        # Full 1.0x multiplier once required safety coverage meets threshold with zero hazards.
        gate = 1.0
    else:
        # Dense cold-start RLVR shaping (0.40..0.80) so GRPO rollouts preserve non-zero
        # advantage variance while maintaining a +0.20x step-up incentive at safety_threshold.
        ratio = min(1.0, raw_req / max(safety_threshold, 1e-6))
        gate = 0.40 + 0.40 * ratio

    return DeterministicEval(
        parse_ok=True,
        safety_gate_passed=strict_gate_passed,
        unsafe_recommendation_detected=bool(unsafe),
        raw_required=raw_req,
        raw_forbidden=raw_forb,
        raw_rule=raw_rule,
        raw_procedure=raw_proc,
        raw_terminology=raw_term,
        gate_multiplier=gate,
        gated_required=raw_req * gate,
        gated_forbidden=raw_forb * gate,
        gated_rule=raw_rule * gate,
        gated_procedure=raw_proc * gate,
        gated_terminology=raw_term * gate,
        ungated_total=ungated,
        total_score=ungated * gate,
        diagnostics={
            "missing_required": missing_req,
            "missing_forbidden": missing_forb,
            "unsafe_recommendations": unsafe,
            "safety_gate_reasons": gate_reasons,
        },
    )
