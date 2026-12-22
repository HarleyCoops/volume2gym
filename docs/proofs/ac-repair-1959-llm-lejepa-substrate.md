# Small-Model LLM-LeJEPA + Substrate Quantization Proof (`ac-repair-1959-v0`)

Controlled overnight A100-SXM4-80GB ablation integrating **LLM-JEPA** (`arXiv:2509.14252`), **LeJEPA SIGReg** (`arXiv:2511.08544`), and **Substrate** custom inference/quantization telemetry (`HarleyCoops/Substrate`) on the public-domain 1959 U.S. Navy *Utilities Man 1 & C* (`NAVPERS 10657-B`) benchmark ([HarleyCooper/volume2gym-ac-repair-1959](https://huggingface.co/datasets/HarleyCooper/volume2gym-ac-repair-1959)).

## Provenance & Live Artifacts

- **Trainer**: `scripts/train_llm_lejepa_ac1959.py` (verifier: `ac_repair_1959.scoring` `v0.1.2`)
- **Hugging Face Jobs (`a100-large`)**:
  - `6b29c373b24e6835cb5e8a44` (`Qwen/Qwen3-0.6B` all 4 regimes + `Qwen/Qwen3.5-2B` `base_zero_shot` and `sft_only`)
  - `6b29d3de1ba84414f289d3cf` (`Qwen/Qwen3.5-2B` `llm_jepa` and `llm_lejepa_sigreg` with decoder-only hidden-state passes, non-reentrant gradient checkpointing, and token-weighted micro-batch accumulation)
- **Public Hub Model & Telemetry Repository**: https://huggingface.co/HarleyCooper/ac-repair-1959-llm-lejepa
- **Raw Metrics Artifact**: `results/llm_lejepa_substrate_ac1959.json`

## Architecture

```mermaid
flowchart LR
  symptom["Closed-book field prompt (View X)"] --> sft["Supervised next-token NLL (Substrate empty-think JSON)"]
  symptom --> predSlots["Append 4 learned PRED query offsets (decoder backbone only)"]
  manual["1959 NAVPERS 10657-B passage (View Z)"] --> targetEnc["Stop-grad target taps (0.5 frozen anchor + 0.5 online LoRA)"]
  predSlots --> taps["Consolidation taps (layer 19/20 + final RMSNorm)"]
  taps --> mlp["2-layer predictor MLP"]
  mlp --> jepaLoss["Cosine + Smooth-L1 latent loss"]
  targetEnc --> jepaLoss
  taps --> sigreg["Optional Epps-Pulley SIGReg (float32 quadrature)"]
  merged["Merged BF16 LoRA decoder (PRED & MLP dropped at inference)"] --> quant["Substrate imatrix + 32-elem Q8_0 & Q4_0_imatrix audit"]
```

## Measured Results (Held-Out Unseen `rule_family` Test Split, `n = 24`)

All trained regimes use `seed = 1959`, `6` epochs (`144` optimizer steps, effective `batch_size = 8`), LoRA `r = 16, alpha = 32`, and `lr = 2e-4`.

| Model | Regime | Val `BF16` | Test `BF16` | Test Ungated `BF16` | Test `Q4_0_imatrix` (`Substrate`) | `KL(BF16 \|\| Q8_0)` (nats) | `KL(BF16 \|\| Q4_0_imatrix)` (nats) | `top-1(BF16, Q4_0)` | Manual Cosine |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Qwen/Qwen3-0.6B` (751M dense) | `base_zero_shot` | 0.0517 | 0.0258 | 0.0566 | 0.0638 | 0.00253 | 0.14743 | 83.72% | 0.8267 |
| `Qwen/Qwen3-0.6B` (751M dense) | `sft_only` | 0.0965 | 0.0724 | 0.1518 | 0.0873 | 0.01533 | 0.94256 | 73.81% | 0.7386 |
| `Qwen/Qwen3-0.6B` (751M dense) | **`llm_jepa`** | **0.1087** | **0.0838** | **0.1703** | **0.1067** | 0.01554 | **0.80395** | **76.14%** | **0.7476** |
| `Qwen/Qwen3-0.6B` (751M dense) | `llm_lejepa_sigreg` | 0.0787 | 0.0832 | 0.1616 | 0.0518 | 0.01727 | 0.94558 | 72.59% | 0.7214 |
| `Qwen/Qwen3.5-2B` (2.27B hybrid 3:1 DeltaNet) | `base_zero_shot` | 0.0777 | 0.0629 | 0.1155 | 0.0532 | 0.00103 | 0.06590 | 89.34% | 0.7798 |
| `Qwen/Qwen3.5-2B` (2.27B hybrid 3:1 DeltaNet) | `sft_only` | **0.1432** | **0.1458** | **0.2701** | 0.1165 | 0.00419 | 0.35759 | 84.00% | 0.6093 |
| `Qwen/Qwen3.5-2B` (2.27B hybrid 3:1 DeltaNet) | **`llm_jepa`** | 0.1262 | 0.1129 | 0.2200 | **0.1255** | **0.00391** | **0.33115** | **84.98%** | 0.6209 |
| `Qwen/Qwen3.5-2B` (2.27B hybrid 3:1 DeltaNet) | `llm_lejepa_sigreg` | 0.1390 | 0.1131 | 0.2078 | 0.0590 | 0.00780 | 0.57204 | 79.89% | **0.6411** |

## Key Findings

1. **Sub-1B (`Qwen/Qwen3-0.6B`) gains in both `BF16` and 4-bit `Substrate Q4_0_imatrix`**: Adding multi-tap `LLM-JEPA` improved held-out unseen-`rule_family` `BF16` test score by **`+15.7%`** (`0.0724 -> 0.0838`, required safety-action recall `+31.9%` from `0.0609 -> 0.0803`), improved `Q4_0_imatrix` test score by **`+22.2%`** (`0.0873 -> 0.1067`), and reduced 4-bit quantization drift `KL(BF16 || Q4_0_imatrix)` by **`-14.7%`** (`0.94256 -> 0.80395` nats).
2. **4-bit quantization resilience on hybrid Gated-DeltaNet (`Qwen/Qwen3.5-2B`)**: While `sft_only` achieved higher raw `BF16` score (`0.1458`), it lost `20.1%` of its score under `Q4_0_imatrix` quantization (`0.1165`). `llm_jepa` achieved the highest 4-bit `Q4_0_imatrix` test score across all models and regimes (**`0.1255`**, `+7.7%` over `sft_only`), with lower `KL(BF16 || Q8_0)` (`0.00391`), lower `KL(BF16 || Q4_0_imatrix)` (`0.33115`), and higher `top-1(BF16, Q4_0)` agreement (`84.98%`).
3. **Why constant `lambda_sigreg = 0.05` hurts late-epoch SFT quantization**: Once `nll_loss` drops below `0.01` in epochs 4-6 on a 192-task LoRA run, an un-annealed `0.05 * SIGReg` term (`~0.10-0.15`) dominates the total gradient by `25x-100x`, perturbs converged LoRA weights with random-direction Gaussian slicing noise, and degrades 4-bit `Q4_0_imatrix` fidelity. Scaling `lambda_sigreg` proportionally to `nll_loss.detach()` or decaying it with the cosine learning-rate schedule is recommended for small-sample LLM fine-tuning.
