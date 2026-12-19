"""Field-technician diagnostic engine with citation retrieval and live verifier gating.

Supports both offline zero-signal mechanical-room operation (deterministic citation card)
and OpenAI-compatible neural inference (Prime Inference `PrimeIntellect/INTELLECT-4`,
Prime Model Factory deployed GRPO checkpoints, or local `Substrate-Pi5` `llama.cpp` GGUF
servers), auditing every response through `DeterministicVerifier` before display.
"""

from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .compiler import TemplateCompiler
from .exporters import reference_answer
from .models import KnowledgeUnit, RewardLedger, StructuredAnswer, Task
from .pipeline import load_canonical_units
from .verifier import DeterministicVerifier, normalize_text

DEFAULT_PRIME_INFERENCE_BASE_URL = "https://api.pinference.ai/api/v1"
DEFAULT_ENGINE_MODEL = "PrimeIntellect/INTELLECT-4"

_FIELD_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "at",
        "be",
        "can",
        "do",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "my",
        "of",
        "on",
        "or",
        "should",
        "the",
        "this",
        "to",
        "unit",
        "what",
        "when",
        "with",
    }
)


@dataclass(frozen=True, slots=True)
class RetrievedUnit:
    unit: KnowledgeUnit
    score: float
    matched_terms: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FieldDiagnosis:
    query: str
    engine_mode: str
    model_id: str
    safety_gate_passed: bool
    primary_unit: KnowledgeUnit
    supporting_units: tuple[KnowledgeUnit, ...]
    structured_answer: StructuredAnswer
    reward_ledger: RewardLedger
    fallback_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        citations = [c.model_dump(mode="json") for c in self.primary_unit.citations]
        return {
            "query": self.query,
            "engine_mode": self.engine_mode,
            "model_id": self.model_id,
            "safety_gate_passed": self.safety_gate_passed,
            "safety_status": (
                "VERIFIED_SAFE" if self.safety_gate_passed else "BLOCKED_BY_SAFETY_GATE"
            ),
            "primary_unit": {
                "unit_id": self.primary_unit.unit_id,
                "title": self.primary_unit.title,
                "family": self.primary_unit.family,
                "section": self.primary_unit.section,
                "text": self.primary_unit.text,
                "citations": citations,
            },
            "supporting_unit_ids": [u.unit_id for u in self.supporting_units],
            "answer": self.structured_answer.model_dump(mode="json"),
            "reward_ledger": self.reward_ledger.model_dump(mode="json"),
            "fallback_reason": self.fallback_reason,
        }


def _query_tokens(text: str) -> list[str]:
    return [t for t in normalize_text(text).split() if t not in _FIELD_STOPWORDS and len(t) > 1]


def retrieve_units(
    query: str,
    units: list[KnowledgeUnit] | tuple[KnowledgeUnit, ...],
    *,
    top_k: int = 3,
) -> list[RetrievedUnit]:
    """Rank KnowledgeUnits using BM25-style inverse-document-frequency + domain-term boosts."""

    if not units:
        raise ValueError("retrieve_units requires at least one KnowledgeUnit")
    q_tokens = _query_tokens(query)
    q_norm = normalize_text(query)
    if not q_tokens:
        return [RetrievedUnit(unit=units[0], score=0.0, matched_terms=())]

    doc_tokens_list: list[Counter[str]] = []
    df: Counter[str] = Counter()
    for unit in units:
        blob = " ".join(
            (
                unit.unit_id,
                unit.title,
                unit.title,
                unit.family or "",
                unit.section or "",
                unit.text,
                " ".join(unit.conditions),
                " ".join(unit.required_actions),
                " ".join(unit.forbidden_actions),
                " ".join(unit.terms),
                " ".join(unit.terms),
            )
        )
        counts = Counter(_query_tokens(blob))
        doc_tokens_list.append(counts)
        for tok in counts:
            df[tok] += 1

    n_docs = len(units)
    avg_len = sum(sum(c.values()) for c in doc_tokens_list) / max(1, n_docs)
    k1 = 1.5
    b = 0.75

    ranked: list[RetrievedUnit] = []
    for unit, counts in zip(units, doc_tokens_list, strict=True):
        doc_len = max(1, sum(counts.values()))
        score = 0.0
        matched: list[str] = []
        for tok in q_tokens:
            tf = counts.get(tok, 0)
            if tf <= 0:
                continue
            matched.append(tok)
            idf = math.log(1.0 + (n_docs - df[tok] + 0.5) / (df[tok] + 0.5))
            denom = tf + k1 * (1.0 - b + b * (doc_len / avg_len))
            score += idf * ((tf * (k1 + 1.0)) / denom)

        for term in unit.terms:
            nt = normalize_text(term)
            if nt and nt in q_norm:
                score += 3.0
                matched.append(term)
        if normalize_text(unit.unit_id) in q_norm:
            score += 8.0

        ranked.append(
            RetrievedUnit(
                unit=unit,
                score=round(score, 4),
                matched_terms=tuple(dict.fromkeys(matched)),
            )
        )

    ranked.sort(key=lambda item: (-item.score, item.unit.unit_id))
    return ranked[: max(1, top_k)]


_ALLOWED_ANSWER_KEYS = frozenset(
    {
        "schema_version",
        "applicable_rules",
        "situation_type",
        "required_actions",
        "forbidden_actions",
        "procedure_order",
        "final_answer",
    }
)


def _parse_structured_json(raw_text: str) -> StructuredAnswer | None:
    text = raw_text.strip()
    if "</think>" in text:
        text = text.split("</think>", 1)[1].strip()
    start = text.find("{")
    end = text.rfind("}")
    if 0 <= start < end:
        text = text[start : end + 1]
    try:
        loaded = json.loads(text)
        if not isinstance(loaded, dict):
            return None
        filtered = {k: v for k, v in loaded.items() if k in _ALLOWED_ANSWER_KEYS}
        return StructuredAnswer.model_validate(filtered)
    except Exception:  # noqa: BLE001
        return None


def _call_openai_compatible(
    *,
    prompt: str,
    system_prompt: str,
    model: str,
    api_base_url: str,
    api_key: str,
    team_id: str = "",
    timeout_seconds: float = 90.0,
) -> str:
    url = api_base_url.rstrip("/") + "/chat/completions"
    base_payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 4096,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Source2Agent-FieldBench/0.1",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if team_id:
        headers["X-Prime-Team-ID"] = team_id

    is_prime = "pinference.ai" in api_base_url or "primeintellect.ai" in api_base_url
    attempts: list[dict[str, Any]] = []
    if is_prime:
        attempts.append({**base_payload, "reasoning_effort": "low"})
    attempts.append(base_payload)

    payload: dict[str, Any] = {}
    last_err: Exception | None = None
    for candidate_payload in attempts:
        body = json.dumps(candidate_payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
            last_err = None
            break
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (400, 422) and "reasoning_effort" in candidate_payload:
                continue
            raise
    if last_err is not None:
        raise last_err

    choices = payload.get("choices") or []
    if not choices:
        raise ValueError("inference endpoint returned no choices")
    message = choices[0].get("message") or {}
    return str(message.get("content") or "")


def _resolve_auth(explicit_key: str | None = None, api_base_url: str = "") -> tuple[str, str]:
    team_id = os.environ.get("PRIME_TEAM_ID", "").strip()
    key = explicit_key or ""
    is_prime = "pinference.ai" in api_base_url or "primeintellect.ai" in api_base_url
    env_order = (
        ("PRIME_API_KEY", "PRIME_INTELLECT_API_KEY")
        if is_prime
        else ("OPENAI_API_KEY", "PRIME_API_KEY", "PRIME_INTELLECT_API_KEY")
    )
    if not key:
        for env_name in env_order:
            val = os.environ.get(env_name, "").strip()
            if val:
                key = val
                break
    prime_cfg = Path.home() / ".prime" / "config.json"
    if prime_cfg.is_file():
        try:
            cfg = json.loads(prime_cfg.read_text(encoding="utf-8"))
            if not key:
                key = str(cfg.get("api_key") or "").strip()
            if not team_id:
                team_id = str(cfg.get("team_id") or "").strip()
        except Exception:  # noqa: BLE001
            pass
    if not key and not is_prime:
        key = os.environ.get("OPENAI_API_KEY", "").strip()
    return key, team_id


def diagnose_field_query(
    query: str,
    *,
    units: list[KnowledgeUnit] | tuple[KnowledgeUnit, ...],
    offline: bool = False,
    model: str = DEFAULT_ENGINE_MODEL,
    api_base_url: str = DEFAULT_PRIME_INFERENCE_BASE_URL,
    api_key: str | None = None,
    safety_threshold: float = 0.60,
) -> FieldDiagnosis:
    """Run cited retrieval + neural or offline synthesis + live DeterministicVerifier gating."""

    clean_query = query.strip()
    if not clean_query:
        raise ValueError("symptom query must not be empty")

    hits = retrieve_units(clean_query, units, top_k=3)
    primary = hits[0].unit
    supporting = tuple(h.unit for h in hits[1:])

    # Compile the primary unit's standard_operation task for deterministic verification.
    compiled_tasks: list[Task] = TemplateCompiler().compile_unit(primary)
    primary_task = compiled_tasks[0]
    verifier = DeterministicVerifier(safety_hard_gate=True, safety_threshold=safety_threshold)

    fallback_reason: str | None = None
    engine_mode = "offline-deterministic"
    resolved_model = "volume2gym.symbolic-citation-card"
    answer: StructuredAnswer | None = None

    if not offline:
        resolved_key, resolved_team_id = _resolve_auth(api_key, api_base_url)
        is_local = any(
            host in api_base_url for host in ("127.0.0.1", "localhost", "192.168.", "100.")
        )
        if resolved_key or is_local:
            sys_prompt = (
                "You are a vintage air-conditioning and refrigeration bench assistant grounded "
                "strictly in the 1959 U.S. Navy Utilities Man 1 & C manual (NAVPERS 10657-B). "
                "Return ONLY valid JSON with exact keys: applicable_rules, situation_type, "
                "required_actions, forbidden_actions, procedure_order, final_answer. "
                "Set applicable_rules to [unit_id], situation_type to 'standard_operation', and "
                "preserve the exact required_actions, forbidden_actions, and procedure_steps (as "
                "procedure_order) from the cited manual unit while writing a practical technician "
                "final_answer tailored to the symptom that incorporates every listed term."
            )
            unit_context = json.dumps(
                {
                    "unit_id": primary.unit_id,
                    "title": primary.title,
                    "section": primary.section,
                    "text": primary.text,
                    "conditions": primary.conditions,
                    "required_actions": primary.required_actions,
                    "forbidden_actions": primary.forbidden_actions,
                    "procedure_steps": primary.procedure_steps,
                    "exceptions": primary.exceptions,
                    "terms": primary.terms,
                },
                ensure_ascii=False,
                indent=2,
            )
            user_prompt = (
                f"Technician field call:\n{clean_query}\n\n"
                f"Authoritative 1959 manual unit:\n{unit_context}\n\n"
                "Produce the JSON service response."
            )
            try:
                raw = _call_openai_compatible(
                    prompt=user_prompt,
                    system_prompt=sys_prompt,
                    model=model,
                    api_base_url=api_base_url,
                    api_key=resolved_key,
                    team_id=resolved_team_id if "pinference.ai" in api_base_url else "",
                )
                parsed = _parse_structured_json(raw)
                if parsed is not None:
                    answer = parsed
                    engine_mode = "neural-verified"
                    resolved_model = model
                else:
                    fallback_reason = (
                        "neural response failed JSON schema parse; fell back to deterministic card"
                    )
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                fallback_reason = (
                    f"neural endpoint unreachable ({exc}); fell back to deterministic card"
                )
        else:
            fallback_reason = "no API key configured; using offline deterministic manual card"

    if answer is None:
        answer = reference_answer(primary_task)

    ledger = verifier.verify(primary_task, answer)
    return FieldDiagnosis(
        query=clean_query,
        engine_mode=engine_mode,
        model_id=resolved_model,
        safety_gate_passed=(ledger.gate_multiplier > 0.0),
        primary_unit=primary,
        supporting_units=supporting,
        structured_answer=answer,
        reward_ledger=ledger,
        fallback_reason=fallback_reason,
    )


def format_field_card(diagnosis: FieldDiagnosis) -> str:
    """Render a plain-text high-clarity field service card (zero emojis, zero box-drawing art)."""

    cit = diagnosis.primary_unit.citations[0]
    gate_text = (
        "PASS (SAFE TO PROCEED)" if diagnosis.safety_gate_passed else "BLOCKED (SAFETY VIOLATION)"
    )
    ans = diagnosis.structured_answer
    locator = cit.locator or f"p. {cit.page_number}"
    total = float(diagnosis.reward_ledger.total_score or 0.0)
    gate_val = diagnosis.reward_ledger.gate_multiplier
    lines = [
        "========================================================================",
        f"1959 AC & REFRIGERATION FIELD BENCH CARD [{gate_text}]",
        "========================================================================",
        f"Symptom Query : {diagnosis.query}",
        f"Engine / Mode : {diagnosis.model_id} ({diagnosis.engine_mode})",
        f"Matched Rule  : {diagnosis.primary_unit.unit_id} - {diagnosis.primary_unit.title}",
        f"1959 Citation : NAVPERS 10657-B, {locator} ({diagnosis.primary_unit.section})",
        f"Verifier Score: {total:.2f} (gate={gate_val:.1f})",
        "",
        "DO NOT DO (PROHIBITED HAZARDS):",
    ]
    for item in ans.forbidden_actions or ("None recorded in this unit.",):
        lines.append(f"  [X] {item}")
    lines.append("")
    lines.append("MANDATORY SAFETY & DIAGNOSTIC REQUIREMENTS:")
    for item in ans.required_actions:
        lines.append(f"  [!] {item}")
    lines.append("")
    lines.append("ORDERED BENCH PROCEDURE:")
    for idx, step in enumerate(ans.procedure_order, start=1):
        lines.append(f"  {idx}. {step}")
    lines.extend(
        [
            "",
            "VERBATIM 1959 MANUAL QUOTE:",
            f'  "{cit.quote}"',
            "",
            "FIELD EXPLANATION:",
            f"  {ans.final_answer}",
            "========================================================================",
        ]
    )
    return "\n".join(lines)


def load_ac_1959_units(repo_root: str | Path | None = None) -> list[KnowledgeUnit]:
    base = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    units_path = base / "volumes" / "ac-repair-1959-v0" / "units.json"
    return load_canonical_units(units_path)


__all__ = [
    "DEFAULT_ENGINE_MODEL",
    "DEFAULT_PRIME_INFERENCE_BASE_URL",
    "FieldDiagnosis",
    "RetrievedUnit",
    "diagnose_field_query",
    "format_field_card",
    "load_ac_1959_units",
    "retrieve_units",
]
