#!/usr/bin/env python3
"""Small-Model Task-Specific LLM-LeJEPA + Substrate Quantization Trainer & Evaluator.

Integrates three mechanisms on the public-domain 1959 U.S. Navy Air Conditioning &
Refrigeration Repair benchmark (HarleyCooper/volume2gym-ac-repair-1959):

1. LLM-JEPA (Huang, LeCun, Balestriero, arXiv:2509.14252):
   Appends k learned [PRED] query slots to the closed-book field symptom prompt (View X)
   and trains a 2-layer predictor MLP at multi-layer consolidation taps to reconstruct the
   latent representation of the authoritative 1959 NAVPERS 10657-B manual passage (View Z).
   At inference, [PRED] slots and predictor heads are dropped for zero runtime overhead.

2. LeJEPA SIGReg (Balestriero & LeCun, arXiv:2511.08544; HarleyCoops/Jepa):
   Applies the Epps-Pulley isotropic Gaussian characteristic-function regularizer across
   64 random unit directions (17 quadrature knots on [0, 3.0] in float32, stabilized by a
   rolling FIFO embedding queue) to prevent anisotropic collapse and reduce activation
   kurtosis.

3. Substrate Custom Inference & Quantization Audit (HarleyCoops/Substrate):
   - Taps Full-Attention consolidation boundaries ((layer + 1) % 4 == 0 on Qwen3.5 hybrid
     3:1 Gated-DeltaNet + Full-Attention models, or 3/4-depth + final RMSNorm on dense Qwen3).
   - Formats completions with Substrate's Qwen3 empty-think prefix (<think>\\n\\n</think>\\n\\n)
     to eliminate cold-start reasoning truncation.
   - Collects domain activation energy imatrix (E[x_c^2]) and excess kurtosis on held-out
     validation sequences, then runs Substrate's exact 32-element row-split Q8_0 and
     23-point Q4_SEARCH_T_WIDE imatrix-weighted Q4_0 fake-quantization to measure
     KL(BF16 || Q8_0), KL(BF16 || Q4_0_imatrix), top-1 agreement, and post-Q4_0 held-out
     test verifier retention.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

# Ensure local volume2gym ac_repair_1959 scorer is importable when run from repo or standalone.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_ENV_PKG = _REPO_ROOT / "environments" / "ac_repair_1959"
if _ENV_PKG.exists() and str(_ENV_PKG) not in sys.path:
    sys.path.insert(0, str(_ENV_PKG))

from ac_repair_1959.scoring import evaluate_completion  # noqa: E402

DATASET_REPO_ID = "HarleyCooper/volume2gym-ac-repair-1959"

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

# Substrate Q4_0 wide scale search grid (HarleyCoops/Substrate scripts/export_weights.py:324).
Q4_SEARCH_T_WIDE: tuple[float, ...] = tuple(-8.0 + 0.1 * k for k in range(-9, 10)) + (
    7.0,
    7.25,
    7.5,
    6.75,
)

CANDIDATE_LINEAR_SUFFIXES: tuple[str, ...] = (
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
    "in_proj_qkv",
    "in_proj_z",
    "out_proj",
)


def l2_normalize(x: torch.Tensor, eps: float = 1e-6) -> torch.Tensor:
    """L2 normalization matching Substrate scripts/qwen35/ref_numpy.py:l2n."""
    return x * torch.rsqrt((x * x).sum(dim=-1, keepdim=True) + eps)


class SIGReg(nn.Module):
    """Epps-Pulley isotropic Gaussian regularizer from LeJEPA (HarleyCoops/Jepa jepa/lejepa.py).

    Computes quadrature strictly in float32 so characteristic-function trig evaluations remain
    accurate under bfloat16 mixed-precision training. Includes an optional detached FIFO queue
    so small microbatches estimate the empirical characteristic function with low variance.
    """

    def __init__(
        self,
        knots: int = 17,
        directions: int = 64,
        t_max: float = 3.0,
        queue_size: int = 64,
        proj_dim: int = 128,
    ) -> None:
        super().__init__()
        if knots < 2:
            raise ValueError("SIGReg requires at least 2 quadrature knots")
        positions = torch.linspace(0.0, t_max, knots, dtype=torch.float32)
        dt = t_max / float(knots - 1)
        weights = torch.full((knots,), 2.0 * dt, dtype=torch.float32)
        weights[0] = dt
        weights[-1] = dt
        window = torch.exp(-0.5 * positions.square())
        self.directions = directions
        self.queue_size = queue_size
        self.proj_dim = proj_dim
        self.register_buffer("t", positions)
        self.register_buffer("phi", window)
        self.register_buffer("weights", weights * window)
        self.register_buffer("_queue", torch.zeros(0, proj_dim, dtype=torch.float32), persistent=False)

    def reset_queue(self) -> None:
        self._queue = torch.zeros(0, self.proj_dim, dtype=torch.float32, device=self.t.device)

    def forward(self, embeddings: torch.Tensor, use_queue: bool = True) -> torch.Tensor:
        """embeddings: [taps, batch, dim] or [batch, dim]."""
        emb = embeddings.float()
        if emb.ndim == 2:
            emb = emb.unsqueeze(0)
        if emb.ndim != 3:
            raise ValueError(f"Expected 2D or 3D tensor, got {tuple(emb.shape)}")

        taps, batch, dim = emb.shape
        if use_queue and self._queue.numel() > 0 and self._queue.shape[-1] == dim:
            bank = self._queue.to(emb.device).unsqueeze(0).expand(taps, -1, -1)
            pooled = torch.cat([emb, bank], dim=1)
        else:
            pooled = emb

        n_samples = pooled.shape[1]
        dirs = torch.randn(dim, self.directions, device=emb.device, dtype=torch.float32)
        dirs = dirs / dirs.norm(dim=0).clamp_min(1e-6)
        projected = pooled @ dirs  # [taps, n_samples, directions]
        x_t = projected.unsqueeze(-1) * self.t.to(emb.device).view(1, 1, 1, -1)
        cos_mean = x_t.cos().mean(dim=1)
        sin_mean = x_t.sin().mean(dim=1)
        phi = self.phi.to(emb.device).view(1, 1, -1)
        error = (cos_mean - phi).square() + sin_mean.square()
        statistic = (error @ self.weights.to(emb.device)) * float(n_samples)

        if use_queue and self.training and dim == self.proj_dim:
            latest = emb[-1].detach()
            merged = (
                torch.cat([self._queue.to(emb.device), latest], dim=0)
                if self._queue.numel() > 0
                else latest
            )
            self._queue = merged[-max(0, self.queue_size - batch) :].detach()

        return statistic.mean()


class MultiTapJEPAPredictor(nn.Module):
    """Learnable [PRED] slot offsets + per-tap predictor MLPs + SIGReg whitening heads.

    Zero base-model vocabulary resizing is required; both this module and [PRED] queries are
    discarded after training so the exported causal LM has zero inference overhead.
    """

    def __init__(
        self,
        hidden_size: int,
        num_taps: int = 2,
        num_pred_tokens: int = 4,
        sigreg_dim: int = 128,
        sigreg_knots: int = 17,
        sigreg_directions: int = 64,
    ) -> None:
        super().__init__()
        self.hidden_size = hidden_size
        self.num_taps = num_taps
        self.num_pred_tokens = num_pred_tokens
        self.pred_slot_offsets = nn.Parameter(torch.randn(num_pred_tokens, hidden_size) * 0.02)
        self.predictors = nn.ModuleList(
            [
                nn.Sequential(
                    nn.LayerNorm(hidden_size, eps=1e-6),
                    nn.Linear(hidden_size, hidden_size),
                    nn.GELU(),
                    nn.Linear(hidden_size, hidden_size),
                )
                for _ in range(num_taps)
            ]
        )
        self.sigreg_projectors = nn.ModuleList(
            [
                nn.Sequential(
                    nn.LayerNorm(hidden_size, eps=1e-6),
                    nn.Linear(hidden_size, hidden_size // 2),
                    nn.GELU(),
                    nn.Linear(hidden_size // 2, sigreg_dim),
                )
                for _ in range(num_taps)
            ]
        )
        self.sigreg = SIGReg(
            knots=sigreg_knots,
            directions=sigreg_directions,
            queue_size=64,
            proj_dim=sigreg_dim,
        )

    def predict_tap(self, tap_idx: int, pred_hidden: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """pred_hidden: [batch, k_pred, hidden_size] -> (predicted_target [B, D], iso_vec [B, sigreg_dim])."""
        pooled = pred_hidden.float().mean(dim=1)
        predicted = self.predictors[tap_idx](pooled)
        iso_vec = self.sigreg_projectors[tap_idx](pooled)
        return predicted, iso_vec


# ---------------------------------------------------------------------------
# Dataset view construction (Closed-Book View X, Manual Passage View Z, JSON Y)
# ---------------------------------------------------------------------------


def build_closed_book_prompt(row: dict[str, Any]) -> str:
    """Exact closed-book prompt matching ac_repair_1959.taskset._build_closed_book_prompt."""
    raw_prompt = str(row["prompt"])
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
    # HF parquet preview sometimes collapses double newlines if normalized; handle single-space fallback too.
    if "Source text:" in raw_prompt and "Assignment:" in raw_prompt:
        header, rest = raw_prompt.split("Source text:", 1)
        _, assignment = rest.split("Assignment:", 1)
        conditions = row.get("conditions") or []
        cond_block = (
            "\nField condition:\n" + "; ".join(str(c) for c in conditions) if conditions else ""
        )
        return (
            f"{header.strip()}{cond_block}\n\n"
            f"Closed-book 1959 field repair assignment (NAVPERS 10657-B):\n{assignment.strip()}\n\n"
            "Return strictly valid JSON with keys: applicable_rules, situation_type, "
            "required_actions, forbidden_actions, procedure_order, final_answer."
        )
    return raw_prompt


def extract_manual_target_view(row: dict[str, Any]) -> str:
    """Authoritative 1959 NAVPERS 10657-B manual passage + safety invariants (View Z)."""
    raw_prompt = str(row["prompt"])
    source_text = ""
    if "Source text:" in raw_prompt and "Assignment:" in raw_prompt:
        _, rest = raw_prompt.split("Source text:", 1)
        source_text, _ = rest.split("Assignment:", 1)
        source_text = source_text.strip()

    key = row["answer_key"]
    quotes = [str(c.get("quote", "")).strip() for c in (row.get("citations") or []) if c.get("quote")]
    req = "; ".join(str(x) for x in (key.get("required_actions") or []))
    forb = "; ".join(str(x) for x in (key.get("forbidden_actions") or []))
    proc = " -> ".join(str(x) for x in (key.get("procedure_order") or []))
    terms = ", ".join(str(x) for x in (key.get("terms") or []))

    return (
        f"NAVPERS 10657-B Rule {row.get('unit_id')} ({row.get('section')} - {row.get('title')}):\n"
        f"Manual passage: {source_text}\n"
        f"Verbatim citation: {' '.join(quotes)}\n"
        f"Mandatory actions: {req}\n"
        f"Forbidden hazards: {forb}\n"
        f"Ordered procedure: {proc}\n"
        f"1959 terminology: {terms}"
    )


def canonicalize_gold_json(row: dict[str, Any]) -> str:
    """Compact deterministic JSON target matching StructuredSubmission contract."""
    parsed = json.loads(str(row["gold_completion"]))
    ordered = {
        "applicable_rules": parsed.get("applicable_rules", []),
        "situation_type": parsed.get("situation_type", row.get("task_family", "standard_operation")),
        "required_actions": parsed.get("required_actions", []),
        "forbidden_actions": parsed.get("forbidden_actions", []),
        "procedure_order": parsed.get("procedure_order", []),
        "final_answer": parsed.get("final_answer", ""),
    }
    return json.dumps(ordered, ensure_ascii=True)


def format_qwen_chat_prefix(user_prompt: str) -> str:
    """Substrate empty-think chat prompt prefix (scripts/make_imatrix.py:30-34)."""
    return (
        f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
        f"<|im_start|>user\n{user_prompt}<|im_end|>\n"
        f"<|im_start|>assistant\n<think>\n\n</think>\n\n"
    )


# ---------------------------------------------------------------------------
# Substrate Row-Split Q8_0 and imatrix-Weighted Q4_0 Fake Quantization (GPU/CPU)
# ---------------------------------------------------------------------------


@torch.no_grad()
def substrate_fake_quant_q8_0(weight: torch.Tensor) -> torch.Tensor:
    """Exact PyTorch port of Substrate export_weights.py:quantize_matrix_q8_0_row_split -> dequant."""
    orig_dtype = weight.dtype
    w = weight.detach().to(torch.float32)
    m_rows, k_cols = w.shape
    if k_cols % 32 != 0:
        return weight
    nb = k_cols // 32
    blocks = w.reshape(m_rows, nb, 32)
    amax = blocks.abs().amax(dim=2)
    scale_f32 = torch.where(amax > 0.0, amax / 127.0, torch.zeros_like(amax))
    scale_eff = scale_f32.to(torch.float16).to(torch.float32)
    inv_scale = torch.where(scale_eff > 0.0, 1.0 / scale_eff.clamp_min(1e-30), torch.zeros_like(scale_eff))
    q = torch.clamp(torch.round(blocks * inv_scale.unsqueeze(-1)), -127.0, 127.0)
    deq = (q * scale_eff.unsqueeze(-1)).reshape(m_rows, k_cols)
    return deq.to(orig_dtype)


@torch.no_grad()
def substrate_fake_quant_q4_0(weight: torch.Tensor, imp: torch.Tensor | None = None) -> torch.Tensor:
    """Exact PyTorch port of Substrate export_weights.py:_quantize_q4_0_rows -> dequantize_q4_0_rows."""
    orig_dtype = weight.dtype
    w = weight.detach().to(torch.float32)
    m_rows, k_cols = w.shape
    if k_cols % 64 != 0:
        return weight
    nb = k_cols // 32
    x = w.reshape(m_rows, nb, 32)
    idx = x.abs().argmax(dim=2, keepdim=True)
    max_signed = torch.gather(x, dim=2, index=idx)  # [M, nb, 1]
    safe_m = torch.where(max_signed == 0.0, torch.ones_like(max_signed), max_signed)

    if imp is not None:
        imp_clamped = imp.detach().to(device=w.device, dtype=torch.float32).clamp_min(1e-10)
        sigma2 = (x * x).mean(dim=(1, 2), keepdim=True)
        wts = imp_clamped.reshape(1, nb, 32) * torch.sqrt(sigma2 + x * x)
    else:
        wts = None

    best_d: torch.Tensor | None = None
    best_score: torch.Tensor | None = None
    for t_val in Q4_SEARCH_T_WIDE:
        q = torch.clamp(torch.round(x * (float(t_val) / safe_m)), -8.0, 7.0)
        wq = q if wts is None else (wts * q)
        sxq = (x * wq).sum(dim=2)
        sqq = (q * wq).sum(dim=2)
        pos = sqq > 0.0
        safe_sqq = torch.where(pos, sqq, torch.ones_like(sqq))
        d = torch.where(pos, sxq / safe_sqq, torch.zeros_like(sxq))
        score = torch.where(pos, (sxq * sxq) / safe_sqq, torch.zeros_like(sxq))
        if best_d is None or best_score is None:
            best_d, best_score = d, score
        else:
            better = score > best_score
            best_d = torch.where(better, d, best_d)
            best_score = torch.where(better, score, best_score)

    assert best_d is not None
    d16 = torch.where(max_signed.squeeze(-1) == 0.0, torch.zeros_like(best_d), best_d).to(torch.float16)
    d_eff = d16.to(torch.float32)
    nz = d_eff != 0.0
    inv = torch.where(nz, 1.0 / torch.where(nz, d_eff, torch.ones_like(d_eff)), torch.zeros_like(d_eff))
    q_final = torch.clamp(torch.round(x * inv.unsqueeze(-1)), -8.0, 7.0)
    deq = (q_final * d_eff.unsqueeze(-1)).reshape(m_rows, k_cols)
    return deq.to(orig_dtype)


def excess_kurtosis_per_channel(activations: torch.Tensor, eps: float = 1e-8) -> float:
    """Mean channel excess kurtosis E[(x - mu)^4] / (E[(x - mu)^2])^2 - 3 across hidden channels."""
    x = activations.detach().to(torch.float32)
    if x.ndim == 3:
        x = x.reshape(-1, x.shape[-1])
    centered = x - x.mean(dim=0, keepdim=True)
    var = (centered * centered).mean(dim=0).clamp_min(eps)
    m4 = (centered.square().square()).mean(dim=0)
    kurt = (m4 / (var * var)) - 3.0
    return float(kurt.mean().item())


def effective_rank(embeddings: torch.Tensor, eps: float = 1e-12) -> float:
    """Roy & Vetterli spectral entropy effective rank exp(H(sigma / ||sigma||_1))."""
    x = embeddings.detach().to(torch.float32)
    x = x - x.mean(dim=0, keepdim=True)
    singular_vals = torch.linalg.svdvals(x)
    probs = singular_vals / singular_vals.sum().clamp_min(eps)
    probs = probs.clamp_min(eps)
    entropy = -(probs * probs.log()).sum()
    return float(torch.exp(entropy).item())


# ---------------------------------------------------------------------------
# Model discovery & consolidation layer selection (Dense Qwen3 + Hybrid Qwen3.5)
# ---------------------------------------------------------------------------


def select_consolidation_taps(num_hidden_layers: int, model_type: str) -> tuple[int, int]:
    """Select mid-deep consolidation layer + final layer index (0-based decoder layer indices).

    On Qwen3.5 hybrid 3:1 Gated-DeltaNet + Full-Attention decoders, full-attention consolidation
    layers occur where (layer_idx + 1) % 4 == 0 (Substrate scripts/qwen35/ref_numpy.py:15).
    """
    final_layer = num_hidden_layers - 1
    target_mid = max(1, int(round(0.78 * num_hidden_layers)) - 1)
    if "qwen3_5" in model_type:
        full_attn_layers = [i for i in range(num_hidden_layers - 1) if (i + 1) % 4 == 0]
        if full_attn_layers:
            mid_layer = min(full_attn_layers, key=lambda idx: abs(idx - target_mid))
            return mid_layer, final_layer
    return min(target_mid, max(0, final_layer - 2)), final_layer


def discover_lora_targets(model: nn.Module) -> list[str]:
    found: set[str] = set()
    for name, module in model.named_modules():
        if isinstance(module, nn.Linear) and "lm_head" not in name and "visual" not in name:
            leaf = name.split(".")[-1]
            if leaf in CANDIDATE_LINEAR_SUFFIXES:
                found.add(leaf)
    if not found:
        raise RuntimeError("Could not discover decoder Linear projection modules for LoRA")
    return sorted(found)


def load_base_model_and_tokenizer(model_id: str, device: torch.device):
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_id)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"

    cfg = AutoConfig.from_pretrained(model_id)
    text_cfg = getattr(cfg, "text_config", cfg)
    model_type = str(getattr(cfg, "model_type", getattr(text_cfg, "model_type", "qwen3")))

    dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
    try:
        model = AutoModelForCausalLM.from_pretrained(model_id, dtype=dtype)
    except Exception:
        from transformers import AutoModelForImageTextToText

        model = AutoModelForImageTextToText.from_pretrained(model_id, dtype=dtype)
        # Drop unused vision tower on multimodal Qwen3.5 checkpoints for pure text training.
        inner = getattr(model, "model", None)
        if inner is not None and hasattr(inner, "visual"):
            inner.visual = None

    model.to(device)
    model.config.use_cache = False
    hidden_size = int(getattr(text_cfg, "hidden_size"))
    num_layers = int(getattr(text_cfg, "num_hidden_layers"))
    taps = select_consolidation_taps(num_layers, model_type)
    return model, tokenizer, {
        "model_id": model_id,
        "model_type": model_type,
        "hidden_size": hidden_size,
        "num_hidden_layers": num_layers,
        "consolidation_taps": list(taps),
    }


# ---------------------------------------------------------------------------
# Tokenization & Batching
# ---------------------------------------------------------------------------


def prepare_split_examples(rows: list[dict[str, Any]], tokenizer, max_seq_len: int = 1024) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    for row in rows:
        closed_prompt = build_closed_book_prompt(row)
        prefix_text = format_qwen_chat_prefix(closed_prompt)
        gold_json = canonicalize_gold_json(row)
        target_text = f"{gold_json}<|im_end|>\n"
        manual_view = extract_manual_target_view(row)

        prefix_ids = tokenizer.encode(prefix_text, add_special_tokens=False)
        target_ids = tokenizer.encode(target_text, add_special_tokens=False)
        full_ids = (prefix_ids + target_ids)[:max_seq_len]
        prompt_len = min(len(prefix_ids), len(full_ids))
        labels = [-100] * prompt_len + full_ids[prompt_len:]

        context_ids = prefix_ids[: max_seq_len - 8]
        manual_ids = tokenizer.encode(manual_view, add_special_tokens=False)[: max_seq_len - 8]

        examples.append(
            {
                "row": row,
                "unit_id": str(row["unit_id"]),
                "task_id": str(row["task_id"]),
                "rule_family": str(row["rule_family"]),
                "task_family": str(row["task_family"]),
                "prefix_text": prefix_text,
                "gold_json": gold_json,
                "manual_view": manual_view,
                "sft_ids": full_ids,
                "sft_labels": labels,
                "context_ids": context_ids,
                "manual_ids": manual_ids,
            }
        )
    return examples


def pad_right(seqs: list[list[int]], pad_val: int, device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
    max_len = max(len(s) for s in seqs)
    ids = torch.full((len(seqs), max_len), pad_val, dtype=torch.long, device=device)
    mask = torch.zeros((len(seqs), max_len), dtype=torch.long, device=device)
    for i, s in enumerate(seqs):
        n = len(s)
        ids[i, :n] = torch.tensor(s, dtype=torch.long, device=device)
        mask[i, :n] = 1
    return ids, mask


# ---------------------------------------------------------------------------
# Forward Helpers for Multi-Tap Latent Extraction
# ---------------------------------------------------------------------------


def decoder_backbone(model: nn.Module) -> nn.Module:
    """Return the transformer decoder without the LM head.

    Hidden-state-only passes ([PRED] queries and manual-passage targets) never need vocabulary
    logits. Calling the full causal LM there materializes a [batch, seq, vocab] tensor (about
    248k columns on Qwen3.5), which is what pushed Qwen3.5-2B past 80 GB in the llm_jepa regime.
    The returned module shares weights and LoRA layers with `model`, so adapters and
    `disable_adapter()` still apply, and its hidden_states tuple is identical to the causal LM's.
    """
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    inner = getattr(base, "model", None)
    return inner if isinstance(inner, nn.Module) else base


def token_weighted_nll_sum(logits: torch.Tensor, labels: torch.Tensor) -> tuple[torch.Tensor, int]:
    """Summed next-token NLL and supervised-token count, matching the HF causal-LM loss convention.

    Dividing each micro-batch's sum by the full batch's token count makes gradient accumulation
    reproduce the full-batch mean loss exactly (up to floating-point summation order).
    """
    shift_logits = logits[:, :-1, :].float()
    shift_labels = labels[:, 1:]
    loss_sum = F.cross_entropy(
        shift_logits.reshape(-1, shift_logits.shape[-1]),
        shift_labels.reshape(-1),
        ignore_index=-100,
        reduction="sum",
    )
    return loss_sum, int((shift_labels != -100).sum().item())


def extract_multi_tap_pred_states(
    model: nn.Module,
    predictor_head: MultiTapJEPAPredictor,
    context_seqs: list[list[int]],
    pad_token_id: int,
    taps: tuple[int, int],
    device: torch.device,
) -> list[torch.Tensor]:
    """Append k [PRED] query slots right after each sequence's last context token and return tap states.

    Uses a temporary forward hook on get_input_embeddings() while passing standard input_ids so both
    dense Qwen3ForCausalLM and hybrid/multimodal Qwen3_5 models compute position_ids natively.
    Runs the decoder backbone only, so no vocabulary logits are built.
    """
    k = predictor_head.num_pred_tokens
    augmented = [seq + [pad_token_id] * k for seq in context_seqs]
    input_ids, attn_mask = pad_right(augmented, pad_token_id, device)
    pred_positions = [len(seq) for seq in context_seqs]

    backbone = decoder_backbone(model)
    embed_layer = backbone.get_input_embeddings()

    def _inject_pred_offsets(_module, _inputs, output: torch.Tensor) -> torch.Tensor:
        patched = output.clone()
        offsets = predictor_head.pred_slot_offsets.to(dtype=patched.dtype, device=patched.device)
        for i, start in enumerate(pred_positions):
            patched[i, start : start + k, :] = patched[i, start : start + k, :] + offsets
        return patched

    handle = embed_layer.register_forward_hook(_inject_pred_offsets)
    try:
        outputs = backbone(
            input_ids=input_ids,
            attention_mask=attn_mask,
            output_hidden_states=True,
            use_cache=False,
        )
    finally:
        handle.remove()

    hidden_states = outputs.hidden_states
    tap_tensors: list[torch.Tensor] = []
    for layer_idx in taps:
        h_layer = hidden_states[layer_idx + 1]
        gathered = torch.stack(
            [h_layer[i, pos : pos + k, :] for i, pos in enumerate(pred_positions)],
            dim=0,
        )
        tap_tensors.append(gathered)
    return tap_tensors


@torch.no_grad()
def extract_target_manual_states(
    peft_model: nn.Module,
    manual_seqs: list[list[int]],
    pad_token_id: int,
    taps: tuple[int, int],
    device: torch.device,
    anchor_mix: float = 0.5,
) -> list[torch.Tensor]:
    """Stop-gradient target representations combining frozen pretrained anchor + online adapter EMA."""
    input_ids, attn_mask = pad_right(manual_seqs, pad_token_id, device)
    mask_f = attn_mask.unsqueeze(-1).to(torch.float32)
    denom = mask_f.sum(dim=1).clamp_min(1.0)

    was_training = peft_model.training
    peft_model.eval()
    backbone = decoder_backbone(peft_model)

    online_out = backbone(
        input_ids=input_ids,
        attention_mask=attn_mask,
        output_hidden_states=True,
        use_cache=False,
    )
    with peft_model.disable_adapter():
        base_out = backbone(
            input_ids=input_ids,
            attention_mask=attn_mask,
            output_hidden_states=True,
            use_cache=False,
        )

    if was_training:
        peft_model.train()

    targets: list[torch.Tensor] = []
    for layer_idx in taps:
        h_on = (online_out.hidden_states[layer_idx + 1].float() * mask_f).sum(dim=1) / denom
        h_ba = (base_out.hidden_states[layer_idx + 1].float() * mask_f).sum(dim=1) / denom
        blended = l2_normalize((1.0 - anchor_mix) * l2_normalize(h_on) + anchor_mix * l2_normalize(h_ba))
        targets.append(blended.detach())
    return targets


# ---------------------------------------------------------------------------
# Evaluation: volume2gym v0.1.2 Verifier + Latent Retrieval + Substrate Quant Audit
# ---------------------------------------------------------------------------


@torch.no_grad()
def evaluate_verifier_split(
    model: nn.Module,
    tokenizer,
    examples: list[dict[str, Any]],
    device: torch.device,
    gen_batch_size: int = 12,
    max_new_tokens: int = 512,
) -> dict[str, Any]:
    model.eval()
    orig_padding_side = tokenizer.padding_side
    tokenizer.padding_side = "left"

    im_end_id = tokenizer.convert_tokens_to_ids("<|im_end|>")
    raw_eos = tokenizer.eos_token_id
    eos_list = [raw_eos] if isinstance(raw_eos, int) else list(raw_eos or [])
    if isinstance(im_end_id, int) and im_end_id >= 0 and im_end_id not in eos_list:
        eos_list.append(im_end_id)

    evals = []
    sample_outputs: list[dict[str, Any]] = []
    for start in range(0, len(examples), gen_batch_size):
        chunk = examples[start : start + gen_batch_size]
        prompts = [ex["prefix_text"] for ex in chunk]
        enc = tokenizer(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(device)
        prompt_width = enc["input_ids"].shape[1]
        gen_ids = model.generate(
            **enc,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            temperature=None,
            top_p=None,
            top_k=None,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=eos_list if eos_list else tokenizer.eos_token_id,
            use_cache=True,
        )
        for idx, ex in enumerate(chunk):
            new_tokens = gen_ids[idx, prompt_width:]
            completion = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
            scored = evaluate_completion(completion, ex["row"], safety_threshold=0.60)
            evals.append(scored)
            if len(sample_outputs) < 3:
                sample_outputs.append(
                    {
                        "task_id": ex["task_id"],
                        "unit_id": ex["unit_id"],
                        "total_score": round(scored.total_score, 4),
                        "safety_gate_passed": scored.safety_gate_passed,
                        "completion_excerpt": completion[:320],
                    }
                )

    tokenizer.padding_side = orig_padding_side
    n = max(1, len(evals))
    return {
        "num_tasks": len(evals),
        "avg_total_score": float(sum(e.total_score for e in evals) / n),
        "avg_ungated_total": float(sum(e.ungated_total for e in evals) / n),
        "parse_ok_rate": float(sum(1.0 for e in evals if e.parse_ok) / n),
        "safety_gate_pass_rate": float(sum(1.0 for e in evals if e.safety_gate_passed) / n),
        "unsafe_recommendation_rate": float(
            sum(1.0 for e in evals if e.unsafe_recommendation_detected) / n
        ),
        "raw_required": float(sum(e.raw_required for e in evals) / n),
        "raw_forbidden": float(sum(e.raw_forbidden for e in evals) / n),
        "raw_procedure": float(sum(e.raw_procedure for e in evals) / n),
        "raw_rule": float(sum(e.raw_rule for e in evals) / n),
        "raw_terminology": float(sum(e.raw_terminology for e in evals) / n),
        "samples": sample_outputs,
    }


@torch.no_grad()
def evaluate_latent_retrieval_and_geometry(
    model: nn.Module,
    test_examples: list[dict[str, Any]],
    all_examples: list[dict[str, Any]],
    pad_token_id: int,
    taps: tuple[int, int],
    device: torch.device,
) -> dict[str, float]:
    """Zero-generation latent retrieval Recall@1/@3 against all 40 NAVPERS 10657-B manual units."""
    model.eval()
    sigreg_probe = SIGReg(knots=17, directions=64, queue_size=0, proj_dim=128).to(device)

    # Unique unit manual passages across train + val + test (all 40 KnowledgeUnits).
    unit_to_manual: dict[str, list[int]] = {}
    for ex in all_examples:
        if ex["unit_id"] not in unit_to_manual:
            unit_to_manual[ex["unit_id"]] = ex["manual_ids"]
    unit_ids = sorted(unit_to_manual.keys())

    def encode_mean(seq_list: list[list[int]]) -> tuple[torch.Tensor, torch.Tensor]:
        vecs = []
        raw_acts = []
        for s in range(0, len(seq_list), 16):
            ids, mask = pad_right(seq_list[s : s + 16], pad_token_id, device)
            out = model(input_ids=ids, attention_mask=mask, output_hidden_states=True, use_cache=False)
            h = out.hidden_states[taps[-1] + 1].float()
            mf = mask.unsqueeze(-1).float()
            pooled = (h * mf).sum(dim=1) / mf.sum(dim=1).clamp_min(1.0)
            vecs.append(pooled)
            valid_tokens = h[mask.bool()]
            raw_acts.append(valid_tokens[:2048])
        return torch.cat(vecs, dim=0), torch.cat(raw_acts, dim=0)

    gallery_vecs, _ = encode_mean([unit_to_manual[u] for u in unit_ids])
    query_vecs, query_token_acts = encode_mean([ex["context_ids"] for ex in test_examples])

    gallery_norm = l2_normalize(gallery_vecs)
    query_norm = l2_normalize(query_vecs)
    sims = query_norm @ gallery_norm.T  # [N_test, 40]

    r1 = 0
    r3 = 0
    gold_cos: list[float] = []
    for idx, ex in enumerate(test_examples):
        true_idx = unit_ids.index(ex["unit_id"])
        top3 = sims[idx].topk(min(3, len(unit_ids))).indices.tolist()
        if top3[0] == true_idx:
            r1 += 1
        if true_idx in top3:
            r3 += 1
        gold_cos.append(float(sims[idx, true_idx].item()))

    # Standardize query_vecs per dimension to score empirical isotropy against N(0, 1).
    z_std = (query_vecs - query_vecs.mean(dim=0, keepdim=True)) / query_vecs.std(
        dim=0, keepdim=True
    ).clamp_min(1e-5)
    iso_stat = float(sigreg_probe(z_std, use_queue=False).item())

    return {
        "num_gallery_units": len(unit_ids),
        "closed_book_to_manual_recall_at_1": float(r1 / max(1, len(test_examples))),
        "closed_book_to_manual_recall_at_3": float(r3 / max(1, len(test_examples))),
        "mean_true_manual_cosine": float(sum(gold_cos) / max(1, len(gold_cos))),
        "activation_excess_kurtosis": excess_kurtosis_per_channel(query_token_acts),
        "embedding_effective_rank": effective_rank(query_vecs),
        "sigreg_epps_pulley_stat": iso_stat,
    }


@torch.no_grad()
def run_substrate_quantization_audit(
    merged_model: nn.Module,
    tokenizer,
    calib_examples: list[dict[str, Any]],
    test_examples: list[dict[str, Any]],
    pad_token_id: int,
    device: torch.device,
) -> dict[str, Any]:
    """Run Substrate imatrix collection + Q8_0 and Q4_0_imatrix KL/top-1 + Q4_0 test verifier."""
    merged_model.eval()

    target_linears: dict[str, nn.Linear] = {}
    for name, mod in merged_model.named_modules():
        if isinstance(mod, nn.Linear) and "lm_head" not in name and "visual" not in name:
            leaf = name.split(".")[-1]
            if leaf in CANDIDATE_LINEAR_SUFFIXES and mod.in_features % 64 == 0:
                target_linears[name] = mod

    # 1. Collect Substrate imatrix: mean(x^2) per input channel across calibration tokens.
    sum_sq: dict[str, torch.Tensor] = {}
    tok_counts: dict[str, int] = {}
    kurtosis_samples: list[float] = []
    hooks = []

    def make_hook(layer_name: str):
        def _pre_hook(_module, args):
            if not args:
                return
            x = args[0].detach().to(torch.float32)
            x_flat = x.reshape(-1, x.shape[-1])
            sum_sq[layer_name] = sum_sq.get(
                layer_name, torch.zeros(x_flat.shape[-1], dtype=torch.float32, device=x.device)
            ) + (x_flat * x_flat).sum(dim=0)
            tok_counts[layer_name] = tok_counts.get(layer_name, 0) + int(x_flat.shape[0])
            if len(kurtosis_samples) < 64:
                kurtosis_samples.append(excess_kurtosis_per_channel(x_flat))

        return _pre_hook

    for name, mod in target_linears.items():
        hooks.append(mod.register_forward_pre_hook(make_hook(name)))

    for s in range(0, len(calib_examples), 8):
        seqs = [ex["sft_ids"] for ex in calib_examples[s : s + 8]]
        ids, mask = pad_right(seqs, pad_token_id, device)
        merged_model(input_ids=ids, attention_mask=mask, use_cache=False)

    for h in hooks:
        h.remove()

    imatrix = {
        name: (sq / float(max(1, tok_counts[name]))) for name, sq in sum_sq.items()
    }

    # Helper to compute next-token log-softmax distributions on held-out test SFT sequences.
    def collect_test_logprobs() -> tuple[list[torch.Tensor], list[torch.Tensor]]:
        lps: list[torch.Tensor] = []
        tgts: list[torch.Tensor] = []
        for ex in test_examples:
            ids = torch.tensor([ex["sft_ids"]], dtype=torch.long, device=device)
            logits = merged_model(input_ids=ids, use_cache=False).logits[0, :-1, :].float()
            lp = F.log_softmax(logits, dim=-1).cpu()
            tgt = torch.tensor(ex["sft_ids"][1:], dtype=torch.long)
            lps.append(lp)
            tgts.append(tgt)
        return lps, tgts

    def compare_against_ref(
        ref_lps: list[torch.Tensor],
        cand_lps: list[torch.Tensor],
        tgts: list[torch.Tensor],
    ) -> dict[str, float]:
        total_nll = 0.0
        total_kl = 0.0
        total_top1 = 0
        total_tokens = 0
        for lr, lp, tgt in zip(ref_lps, cand_lps, tgts):
            n = int(tgt.numel())
            pr = lr.exp()
            total_nll += float((-lp[torch.arange(n), tgt]).sum().item())
            total_kl += float((pr * (lr - lp)).sum().item())
            total_top1 += int((lp.argmax(dim=-1) == lr.argmax(dim=-1)).sum().item())
            total_tokens += n
        denom = float(max(1, total_tokens))
        return {
            "ppl": float(math.exp(min(20.0, total_nll / denom))),
            "kl_from_bf16_nats": float(total_kl / denom),
            "top1_match_bf16": float(total_top1 / denom),
            "evaluated_tokens": total_tokens,
        }

    bf16_lps, test_tgts = collect_test_logprobs()
    bf16_metrics = compare_against_ref(bf16_lps, bf16_lps, test_tgts)

    # Backup original BF16 weights on CPU (~0.9 GB for 0.6B, ~2.8 GB for 2B).
    saved_weights = {name: mod.weight.detach().cpu().clone() for name, mod in target_linears.items()}

    # 2. Substrate Q8_0 fake-quantization audit.
    for name, mod in target_linears.items():
        mod.weight.data.copy_(substrate_fake_quant_q8_0(saved_weights[name].to(device)))
    q8_lps, _ = collect_test_logprobs()
    q8_metrics = compare_against_ref(bf16_lps, q8_lps, test_tgts)

    # 3. Substrate Q4_0_imatrix fake-quantization audit + live closed-book test generation!
    for name, mod in target_linears.items():
        mod.weight.data.copy_(
            substrate_fake_quant_q4_0(saved_weights[name].to(device), imp=imatrix.get(name))
        )
    q4_lps, _ = collect_test_logprobs()
    q4_metrics = compare_against_ref(bf16_lps, q4_lps, test_tgts)
    q4_verifier = evaluate_verifier_split(merged_model, tokenizer, test_examples, device)

    # Restore exact BF16 weights.
    for name, mod in target_linears.items():
        mod.weight.data.copy_(saved_weights[name].to(device=device, dtype=mod.weight.dtype))

    return {
        "quantized_linear_layers": len(target_linears),
        "calib_mean_input_kurtosis": float(sum(kurtosis_samples) / max(1, len(kurtosis_samples))),
        "bf16_ref": bf16_metrics,
        "q8_0_row_split": q8_metrics,
        "q4_0_imatrix": q4_metrics,
        "q4_0_imatrix_test_verifier": q4_verifier,
    }


# ---------------------------------------------------------------------------
# Controlled Training Loop (sft_only vs llm_jepa vs llm_lejepa)
# ---------------------------------------------------------------------------


def train_and_evaluate_regime(
    regime_name: str,
    lam_jepa: float,
    lam_sigreg: float,
    model_id: str,
    train_rows: list[dict[str, Any]],
    val_rows: list[dict[str, Any]],
    test_rows: list[dict[str, Any]],
    epochs: int,
    batch_size: int,
    lr: float,
    lora_r: int,
    seed: int,
    device: torch.device,
    output_dir: Path,
    gradient_checkpointing: bool = False,
    sft_micro_batch_size: int = 0,
) -> dict[str, Any]:
    from peft import LoraConfig, get_peft_model

    memory_config = {
        "hidden_state_passes": "decoder_backbone_only",
        "gradient_checkpointing": bool(gradient_checkpointing),
        "sft_micro_batch_size": int(sft_micro_batch_size) if sft_micro_batch_size > 0 else int(batch_size),
        "effective_batch_size": int(batch_size),
    }

    torch.manual_seed(seed)
    np.random.seed(seed)

    base_model, tokenizer, arch_info = load_base_model_and_tokenizer(model_id, device)
    pad_id = int(tokenizer.pad_token_id)
    taps = tuple(arch_info["consolidation_taps"])

    train_ex = prepare_split_examples(train_rows, tokenizer)
    val_ex = prepare_split_examples(val_rows, tokenizer)
    test_ex = prepare_split_examples(test_rows, tokenizer)
    all_ex = train_ex + val_ex + test_ex

    if regime_name == "base_zero_shot":
        t0 = time.perf_counter()
        val_ver = evaluate_verifier_split(base_model, tokenizer, val_ex, device)
        test_ver = evaluate_verifier_split(base_model, tokenizer, test_ex, device)
        geom = evaluate_latent_retrieval_and_geometry(base_model, test_ex, all_ex, pad_id, taps, device)
        quant = run_substrate_quantization_audit(base_model, tokenizer, val_ex, test_ex, pad_id, device)
        bf16_score = max(1e-6, test_ver["avg_total_score"])
        q4_score = quant["q4_0_imatrix_test_verifier"]["avg_total_score"]
        return {
            "regime": regime_name,
            "lam_jepa": 0.0,
            "lam_sigreg": 0.0,
            "architecture": arch_info,
            "train_seconds": 0.0,
            "eval_seconds": time.perf_counter() - t0,
            "val_verifier_bf16": val_ver,
            "test_verifier_bf16": test_ver,
            "latent_geometry": geom,
            "substrate_quant_audit": quant,
            "memory_config": memory_config,
            "q4_0_score_retention_ratio": float(q4_score / bf16_score) if test_ver["avg_total_score"] > 0 else 0.0,
        }

    lora_targets = discover_lora_targets(base_model)
    lora_cfg = LoraConfig(
        r=lora_r,
        lora_alpha=lora_r * 2,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=lora_targets,
    )
    if gradient_checkpointing:
        # Non-reentrant checkpointing lets gradients reach the [PRED] embedding-hook offsets and the
        # LoRA adapters without enable_input_require_grads(), and restores dropout RNG on recompute.
        base_model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    peft_model = get_peft_model(base_model, lora_cfg)
    predictor_head = MultiTapJEPAPredictor(
        hidden_size=int(arch_info["hidden_size"]),
        num_taps=len(taps),
        num_pred_tokens=4,
        sigreg_dim=128,
    ).to(device)

    trainable_params = [p for p in peft_model.parameters() if p.requires_grad]
    if lam_jepa > 0.0 or lam_sigreg > 0.0:
        trainable_params += list(predictor_head.parameters())

    optimizer = torch.optim.AdamW(trainable_params, lr=lr, weight_decay=0.01)
    steps_per_epoch = math.ceil(len(train_ex) / batch_size)
    total_steps = epochs * steps_per_epoch
    warmup_steps = max(4, int(0.10 * total_steps))

    rng = torch.Generator().manual_seed(seed)
    loss_history: list[dict[str, float]] = []
    peft_model.train()
    predictor_head.train()
    t_train = time.perf_counter()
    global_step = 0

    for epoch in range(epochs):
        perm = torch.randperm(len(train_ex), generator=rng).tolist()
        for s in range(0, len(perm), batch_size):
            batch_items = [train_ex[idx] for idx in perm[s : s + batch_size]]
            if global_step < warmup_steps:
                cur_lr = lr * float(global_step + 1) / float(warmup_steps)
            else:
                progress = float(global_step - warmup_steps) / float(max(1, total_steps - warmup_steps))
                cur_lr = lr * 0.5 * (1.0 + math.cos(math.pi * progress))
            for group in optimizer.param_groups:
                group["lr"] = cur_lr

            optimizer.zero_grad(set_to_none=True)
            use_micro = 0 < sft_micro_batch_size < len(batch_items)

            if not use_micro:
                sft_ids, sft_mask = pad_right([b["sft_ids"] for b in batch_items], pad_id, device)
                sft_labels, _ = pad_right([b["sft_labels"] for b in batch_items], -100, device)
                out_sft = peft_model(
                    input_ids=sft_ids,
                    attention_mask=sft_mask,
                    labels=sft_labels,
                    use_cache=False,
                )
                nll_loss = out_sft.loss
            else:
                # Token-weighted gradient accumulation over SFT micro-batches. Each micro-batch's
                # graph (including its float32 vocabulary logits) is freed right after backward.
                total_tokens = sum(
                    sum(1 for tok in b["sft_labels"][1:] if tok != -100) for b in batch_items
                )
                total_tokens = max(1, total_tokens)
                nll_accum = 0.0
                for ms in range(0, len(batch_items), sft_micro_batch_size):
                    chunk = batch_items[ms : ms + sft_micro_batch_size]
                    m_ids, m_mask = pad_right([b["sft_ids"] for b in chunk], pad_id, device)
                    m_labels, _ = pad_right([b["sft_labels"] for b in chunk], -100, device)
                    m_out = peft_model(input_ids=m_ids, attention_mask=m_mask, use_cache=False)
                    m_sum, _m_tokens = token_weighted_nll_sum(m_out.logits, m_labels)
                    m_part = m_sum / float(total_tokens)
                    if not torch.isfinite(m_part):
                        raise RuntimeError(
                            f"Non-finite SFT micro-batch loss in {regime_name} at step {global_step}: {m_part}"
                        )
                    m_part.backward()
                    nll_accum += float(m_part.detach().item())
                    del m_out, m_sum, m_part
                nll_loss = torch.tensor(nll_accum, device=device, dtype=torch.float32)

            jepa_val = torch.zeros((), device=device, dtype=torch.float32)
            sigreg_val = torch.zeros((), device=device, dtype=torch.float32)

            if lam_jepa > 0.0 or lam_sigreg > 0.0:
                target_taps = extract_target_manual_states(
                    peft_model,
                    [b["manual_ids"] for b in batch_items],
                    pad_id,
                    taps,
                    device,
                    anchor_mix=0.5,
                )
                pred_taps = extract_multi_tap_pred_states(
                    peft_model,
                    predictor_head,
                    [b["context_ids"] for b in batch_items],
                    pad_id,
                    taps,
                    device,
                )
                tap_jepa_losses = []
                iso_stack = []
                for tap_i in range(len(taps)):
                    pred_vec, iso_vec = predictor_head.predict_tap(tap_i, pred_taps[tap_i])
                    pred_norm = l2_normalize(pred_vec)
                    tgt_norm = target_taps[tap_i]
                    cos_dist = 1.0 - (pred_norm * tgt_norm).sum(dim=-1).mean()
                    smooth_l1 = F.smooth_l1_loss(pred_norm, tgt_norm)
                    tap_jepa_losses.append(cos_dist + 0.5 * smooth_l1)
                    iso_stack.append(iso_vec)

                jepa_val = torch.stack(tap_jepa_losses).mean()
                if lam_sigreg > 0.0:
                    stacked_iso = torch.stack(iso_stack, dim=0)  # [num_taps, B, sigreg_dim]
                    # Center & scale per batch before SIGReg only up to global scalar rms so collapsed
                    # or heavy-tailed anisotropic slices incur full Epps-Pulley penalty.
                    rms = stacked_iso.square().mean().sqrt().clamp_min(1e-4)
                    sigreg_val = predictor_head.sigreg(stacked_iso / rms, use_queue=True)

            if not use_micro:
                total_loss = nll_loss.float() + lam_jepa * jepa_val + lam_sigreg * sigreg_val
                if not torch.isfinite(total_loss):
                    raise RuntimeError(f"Non-finite loss in {regime_name} at step {global_step}: {total_loss}")
                total_loss.backward()
            else:
                # SFT gradients are already accumulated; add the latent terms on the full batch so
                # SIGReg still sees all `batch_size` samples per step.
                aux_loss = lam_jepa * jepa_val + lam_sigreg * sigreg_val
                total_loss = nll_loss + aux_loss.detach()
                if not torch.isfinite(total_loss):
                    raise RuntimeError(f"Non-finite loss in {regime_name} at step {global_step}: {total_loss}")
                if aux_loss.requires_grad:
                    aux_loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable_params, 1.0)
            optimizer.step()

            if global_step % 12 == 0 or global_step == total_steps - 1:
                rec = {
                    "step": global_step,
                    "epoch": epoch + 1,
                    "total_loss": float(total_loss.detach().item()),
                    "nll_loss": float(nll_loss.detach().item()),
                    "jepa_loss": float(jepa_val.detach().item()),
                    "sigreg_loss": float(sigreg_val.detach().item()),
                    "lr": cur_lr,
                }
                loss_history.append(rec)
                print(
                    f"[{model_id} | {regime_name}] step {global_step + 1}/{total_steps} "
                    f"nll={rec['nll_loss']:.4f} jepa={rec['jepa_loss']:.4f} "
                    f"sigreg={rec['sigreg_loss']:.4f} lr={cur_lr:.6f}",
                    flush=True,
                )
            global_step += 1

    train_seconds = time.perf_counter() - t_train

    # Save lightweight LoRA adapter (predictor_head is intentionally dropped at inference!).
    adapter_dir = output_dir / model_id.replace("/", "__") / regime_name
    adapter_dir.mkdir(parents=True, exist_ok=True)
    peft_model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    # Merge LoRA weights into clean BF16 decoder for deterministic verifier + Substrate quant audit.
    t_eval = time.perf_counter()
    merged_model = peft_model.merge_and_unload()
    merged_model.eval()

    val_ver = evaluate_verifier_split(merged_model, tokenizer, val_ex, device)
    test_ver = evaluate_verifier_split(merged_model, tokenizer, test_ex, device)
    geom = evaluate_latent_retrieval_and_geometry(merged_model, test_ex, all_ex, pad_id, taps, device)
    quant = run_substrate_quantization_audit(merged_model, tokenizer, val_ex, test_ex, pad_id, device)
    eval_seconds = time.perf_counter() - t_eval

    bf16_score = test_ver["avg_total_score"]
    q4_score = quant["q4_0_imatrix_test_verifier"]["avg_total_score"]

    del merged_model, peft_model, base_model, predictor_head
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    return {
        "regime": regime_name,
        "lam_jepa": lam_jepa,
        "lam_sigreg": lam_sigreg,
        "lora_r": lora_r,
        "lora_targets": lora_targets,
        "memory_config": memory_config,
        "epochs": epochs,
        "steps": total_steps,
        "batch_size": batch_size,
        "lr": lr,
        "architecture": arch_info,
        "train_seconds": train_seconds,
        "eval_seconds": eval_seconds,
        "loss_first": loss_history[0] if loss_history else None,
        "loss_last": loss_history[-1] if loss_history else None,
        "loss_curve": loss_history,
        "adapter_dir": str(adapter_dir),
        "val_verifier_bf16": val_ver,
        "test_verifier_bf16": test_ver,
        "latent_geometry": geom,
        "substrate_quant_audit": quant,
        "q4_0_score_retention_ratio": float(q4_score / bf16_score) if bf16_score > 1e-6 else 0.0,
    }


def upload_to_hub(repo_id: str, local_files: list[tuple[Path, str]], message: str) -> None:
    token = os.environ.get("HF_TOKEN")
    if not token or not repo_id:
        return
    from huggingface_hub import CommitOperationAdd, HfApi

    api = HfApi(token=token)
    api.create_repo(repo_id=repo_id, repo_type="model", exist_ok=True)
    ops = [
        CommitOperationAdd(path_in_repo=dest, path_or_fileobj=str(src))
        for src, dest in local_files
        if src.exists()
    ]
    if ops:
        api.create_commit(repo_id=repo_id, repo_type="model", operations=ops, commit_message=message)
        print(f"[hub] uploaded {len(ops)} artifact(s) to {repo_id}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--models",
        nargs="+",
        default=["Qwen/Qwen3-0.6B", "Qwen/Qwen3.5-2B"],
        help="Small models to run controlled SFT vs LLM-JEPA vs LLM-LeJEPA + Substrate ablations on.",
    )
    parser.add_argument("--fallback-second-model", default="Qwen/Qwen3-1.7B")
    parser.add_argument("--dataset", default=DATASET_REPO_ID)
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lam-jepa", type=float, default=0.50)
    parser.add_argument("--lam-sigreg", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=1959)
    parser.add_argument("--output-dir", default="runs/llm_lejepa_ac1959")
    parser.add_argument("--results", default="results/llm_lejepa_substrate_ac1959.json")
    parser.add_argument("--hub-repo", default="")
    parser.add_argument(
        "--regimes",
        nargs="+",
        default=["base_zero_shot", "sft_only", "llm_jepa", "llm_lejepa_sigreg"],
        choices=["base_zero_shot", "sft_only", "llm_jepa", "llm_lejepa_sigreg"],
        help="Subset of regimes to run (used to resume a partially completed experiment).",
    )
    parser.add_argument(
        "--resume-results-url",
        default="",
        help="URL of an existing results JSON; completed regimes are kept and new ones merged in.",
    )
    parser.add_argument("--gradient-checkpointing", action="store_true")
    parser.add_argument(
        "--sft-micro-batch-size",
        type=int,
        default=0,
        help="Split each SFT batch into micro-batches of this size with gradient accumulation (0 = off).",
    )
    args = parser.parse_args()

    from datasets import load_dataset

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[env] device={device} cuda_name={torch.cuda.get_device_name(0) if device.type == 'cuda' else 'cpu'}", flush=True)

    ds = load_dataset(args.dataset)
    train_rows = [dict(r) for r in ds["train"]]
    val_rows = [dict(r) for r in ds["validation"]]
    test_rows = [dict(r) for r in ds["test"]]
    print(f"[data] loaded {args.dataset}: train={len(train_rows)} val={len(val_rows)} test={len(test_rows)}", flush=True)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = Path(args.results)
    results_path.parent.mkdir(parents=True, exist_ok=True)

    all_regimes = [
        ("base_zero_shot", 0.0, 0.0),
        ("sft_only", 0.0, 0.0),
        ("llm_jepa", args.lam_jepa, 0.0),
        ("llm_lejepa_sigreg", args.lam_jepa, args.lam_sigreg),
    ]
    regimes = [r for r in all_regimes if r[0] in set(args.regimes)]

    full_report: dict[str, Any] = {
        "experiment": "small_model_llm_lejepa_substrate_ac1959",
        "dataset": args.dataset,
        "splits": {"train": len(train_rows), "validation": len(val_rows), "test": len(test_rows)},
        "seed": args.seed,
        "device": str(device),
        "gpu_name": torch.cuda.get_device_name(0) if device.type == "cuda" else None,
        "models": {},
    }
    if args.resume_results_url:
        import urllib.request

        with urllib.request.urlopen(args.resume_results_url) as resp:
            prior = json.loads(resp.read().decode("utf-8"))
        if prior.get("seed") != args.seed or prior.get("dataset") != args.dataset:
            raise RuntimeError("Resume results were produced with a different seed or dataset")
        full_report = prior
        full_report.setdefault("models", {})
        kept = {m: sorted(r.keys()) for m, r in full_report["models"].items()}
        print(f"[resume] loaded prior results from {args.resume_results_url}: {kept}", flush=True)

    for model_idx, requested_model in enumerate(args.models):
        active_model = requested_model
        model_results: dict[str, Any] = dict(full_report["models"].get(active_model, {}))
        for r_idx, (regime_name, l_jepa, l_sigreg) in enumerate(regimes):
            print(f"\n=== RUNNING {active_model} :: {regime_name} (jepa={l_jepa}, sigreg={l_sigreg}) ===", flush=True)
            try:
                res = train_and_evaluate_regime(
                    regime_name=regime_name,
                    lam_jepa=l_jepa,
                    lam_sigreg=l_sigreg,
                    model_id=active_model,
                    train_rows=train_rows,
                    val_rows=val_rows,
                    test_rows=test_rows,
                    epochs=args.epochs,
                    batch_size=args.batch_size,
                    lr=args.lr,
                    lora_r=args.lora_r,
                    seed=args.seed,
                    device=device,
                    output_dir=out_dir,
                    gradient_checkpointing=args.gradient_checkpointing,
                    sft_micro_batch_size=args.sft_micro_batch_size,
                )
            except Exception as exc:
                if r_idx == 0 and model_idx > 0 and args.fallback_second_model and active_model != args.fallback_second_model:
                    print(
                        f"[warn] {active_model} failed on {regime_name} ({exc!r}); falling back to {args.fallback_second_model}",
                        flush=True,
                    )
                    active_model = args.fallback_second_model
                    res = train_and_evaluate_regime(
                        regime_name=regime_name,
                        lam_jepa=l_jepa,
                        lam_sigreg=l_sigreg,
                        model_id=active_model,
                        train_rows=train_rows,
                        val_rows=val_rows,
                        test_rows=test_rows,
                        epochs=args.epochs,
                        batch_size=args.batch_size,
                        lr=args.lr,
                        lora_r=args.lora_r,
                        seed=args.seed,
                        device=device,
                        output_dir=out_dir,
                        gradient_checkpointing=args.gradient_checkpointing,
                        sft_micro_batch_size=args.sft_micro_batch_size,
                    )
                else:
                    raise
            adapter_dir_str = res.pop("adapter_dir", None)
            model_results[regime_name] = res
            full_report["models"][active_model] = model_results
            results_path.write_text(json.dumps(full_report, indent=2) + "\n", encoding="utf-8")

            # Persist incremental progress + LoRA adapter to Hugging Face Hub after EVERY regime!
            upload_files: list[tuple[Path, str]] = [(results_path, f"results/{results_path.name}")]
            if adapter_dir_str:
                adir = Path(adapter_dir_str)
                slug = active_model.replace("/", "__")
                for fp in adir.glob("*"):
                    if fp.is_file():
                        upload_files.append((fp, f"adapters/{slug}/{regime_name}/{fp.name}"))
            if args.hub_repo:
                upload_to_hub(
                    args.hub_repo,
                    upload_files,
                    message=f"Update {active_model} {regime_name} metrics and adapter",
                )

    print("===LLM_LEJEPA_SUBSTRATE_SUMMARY_BEGIN===", flush=True)
    for mid, mres in full_report["models"].items():
        for rname, rdata in mres.items():
            tv = rdata["test_verifier_bf16"]
            qv = rdata["substrate_quant_audit"]["q4_0_imatrix_test_verifier"]
            q4m = rdata["substrate_quant_audit"]["q4_0_imatrix"]
            gm = rdata["latent_geometry"]
            print(
                json.dumps(
                    {
                        "model": mid,
                        "regime": rname,
                        "bf16_test_score": round(tv["avg_total_score"], 4),
                        "bf16_safety_pass": round(tv["safety_gate_pass_rate"], 4),
                        "q4_0_test_score": round(qv["avg_total_score"], 4),
                        "q4_0_safety_pass": round(qv["safety_gate_pass_rate"], 4),
                        "kl_bf16_q4_0": round(q4m["kl_from_bf16_nats"], 5),
                        "top1_bf16_q4_0": round(q4m["top1_match_bf16"], 4),
                        "manual_recall_at_1": round(gm["closed_book_to_manual_recall_at_1"], 4),
                        "kurtosis": round(gm["activation_excess_kurtosis"], 3),
                    }
                ),
                flush=True,
            )
    print("===LLM_LEJEPA_SUBSTRATE_SUMMARY_END===", flush=True)


if __name__ == "__main__":
    main()
