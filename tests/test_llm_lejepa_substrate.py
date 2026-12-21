"""Unit tests for the small-model LLM-LeJEPA + Substrate quantization trainer."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import torch

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "train_llm_lejepa_ac1959.py"
_SPEC = importlib.util.spec_from_file_location("train_llm_lejepa_ac1959", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def test_sigreg_prefers_isotropic_gaussian_over_collapsed() -> None:
    sigreg = _MOD.SIGReg(knots=17, directions=32, queue_size=64, proj_dim=16)
    gauss = []
    collapsed = []
    for seed in range(5):
        torch.manual_seed(seed)
        gauss.append(float(sigreg(torch.randn(2, 64, 16), use_queue=False)))
        collapsed.append(float(sigreg(torch.ones(2, 64, 16), use_queue=False)))
    assert sum(gauss) / len(gauss) < sum(collapsed) / len(collapsed)


def test_multitap_predictor_shapes_and_gradients() -> None:
    head = _MOD.MultiTapJEPAPredictor(hidden_size=64, num_taps=2, num_pred_tokens=4, sigreg_dim=32)
    fake_pred = torch.randn(8, 4, 64, requires_grad=True)
    pred_vec, iso_vec = head.predict_tap(0, fake_pred)
    assert pred_vec.shape == (8, 64)
    assert iso_vec.shape == (8, 32)
    loss = pred_vec.square().mean() + head.sigreg(iso_vec, use_queue=True)
    loss.backward()
    assert fake_pred.grad is not None


def test_substrate_q8_0_and_q4_0_imatrix_fidelity() -> None:
    torch.manual_seed(1959)
    weight = torch.randn(32, 128, dtype=torch.float32) * 0.05
    # Concentrate activation importance on channel 7 so imatrix Q4_0 protects channel 7.
    imp = torch.ones(128, dtype=torch.float32)
    imp[7] = 500.0

    q8 = _MOD.substrate_fake_quant_q8_0(weight)
    q4_plain = _MOD.substrate_fake_quant_q4_0(weight, imp=None)
    q4_imp = _MOD.substrate_fake_quant_q4_0(weight, imp=imp)

    assert q8.shape == weight.shape
    assert q4_imp.shape == weight.shape
    assert float((q8 - weight).abs().max()) < 0.003
    # Channel 7 reconstruction error must be lower under imatrix weighting than unweighted Q4_0.
    err_plain_ch7 = float((q4_plain[:, 7] - weight[:, 7]).square().mean())
    err_imp_ch7 = float((q4_imp[:, 7] - weight[:, 7]).square().mean())
    assert err_imp_ch7 <= err_plain_ch7


def test_consolidation_tap_selection_for_hybrid_and_dense() -> None:
    mid_q35, last_q35 = _MOD.select_consolidation_taps(24, "qwen3_5")
    assert (mid_q35 + 1) % 4 == 0
    assert last_q35 == 23

    mid_q3, last_q3 = _MOD.select_consolidation_taps(28, "qwen3")
    assert 16 <= mid_q3 < 27
    assert last_q3 == 27
