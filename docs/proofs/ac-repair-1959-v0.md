# ac-repair-1959-v0 proof

`ac-repair-1959-v0` is Source2Agent's second full-domain proof volume and its
first **100% public-domain (`17 U.S.C. 105`)** end-to-end **Prime Intellect
Model Factory** experiment operated with **Prime Agent (`PrimeIntellect/INTELLECT-4`)**.

## Pinned public-domain source

- Title: *Utilities Man 1 & C*, NAVPERS 10657-B (1959 Major Revision)
- Publisher: U.S. Navy Training Publications Center / Bureau of Naval Personnel,
  United States Government Printing Office, Washington, D.C.
- Scope: Chapter 4 (*Refrigeration*, pp. 97-157), Chapter 5 (*Air Conditioning*,
  pp. 158-192), and Appendix I (*Answers to Quizzes*, pp. 383-386)
- Source URL: `https://archive.org/details/UtilitiesMan1andC10657B`
- Full DjVu OCR text (`UtilitiesMan1andC-10657B-1959_djvu.txt`) SHA-256:
  `5c670e2112db7d083d28132dc296d8c15110ad292c405dee824b1d60dc14f9ef`
- Pinned repository excerpt (`volumes/ac-repair-1959-v0/source_excerpt_navpers_10657b_1959.txt`) SHA-256:
  `0f2b5363f28dff4a91666399729c81114abb3a1111644ca0211fb747ccdb822e`
- Source PDF (`UtilitiesMan1andC-10657B-1959.pdf`) SHA-1:
  `d97c97f9cf77e6099f0e8a770bc236484e197387`
- Rights status: `cleared` (`redistribution_cleared = true`, U.S. Government work)
- Public Hugging Face dataset:
  `https://huggingface.co/datasets/HarleyCooper/volume2gym-ac-repair-1959`
- Published Prime Environments Hub package:
  `trainingteam/ac-repair-1959@0.1.1`
  (`https://app.primeintellect.ai/dashboard/environments/trainingteam/ac-repair-1959`,
  wheel SHA-256 `4dc9b30d09168ef8873aca917734793a92c80fcf0207fa866b35012468f652eb`)

## Verified deterministic build

```bash
uv run python scripts/build_ac_repair_1959_v0.py
uv run python scripts/sync_prime_env_tasks.py
```

- **40 reviewed `KnowledgeUnit` records** across **10 semantic HVAC families**
  (4 units per family), with every unit's verbatim textual anchors verified
  programmatically against the pinned 1959 manual excerpt.
- **240 compiled tasks** (`6` task families per unit), partitioned with
  `seed = 1959` and `group_by = "rule_family"` into **192 `train`** (8 families),
  **24 `dev` (`val`)** (1 family), and **24 `test`** (1 family).
- Zero rule-family or knowledge-unit overlap across `train`, `dev`, and `test`.
- Symbolic answer-key reference scored **`1.00`** across all 24 held-out `test`
  tasks (`evaluation_sha256`:
  `6952ed5426e37a0a046d4e2187e6d1d65b51acfd87848042abe0d834730f65f4`).
- All 240 `verifiers.v1` tasks in `environments/ac_repair_1959` pass model-free
  calibration (`gold >= 0.99`, `empty == 0.0`, `unsafe_counterexample == 0.0`).

## Live Prime Model Factory Evaluations (`trainingteam/ac-repair-1959@0.1.1`, Held-Out `test`, `n = 24`)

Full structured ledger: `volumes/ac-repair-1959-v0/model-factory-runs.json`.

| Configuration | Model | Mode | Eval / Run ID | `parse_ok` | `raw_required_coverage` | `ungated_total` | Shaped `avg_reward` | Strict `safety_gate_passed` |
|---|---|---|---|---:|---:|---:|---:|---:|
| Generalist Open Baseline | `google/gemma-4-26b-a4b-it` | `closed_book` | `m7oookevrpk0kbozgtu2tn8s` | `1.000` | `0.0654` | `0.2398` | `0.1094` | `0.000` |
| Compact 4B Student (Policy v0) | `Qwen/Qwen3.5-4B` | `closed_book` | `r0r4pfq33aumoqq3870ud5ex` (Step 0) | `1.000` | `0.1607` | `0.2112` | `0.1120` | `0.000` |
| Compact 4B Student (Policy v10) | `Qwen/Qwen3.5-4B` (GRPO LoRA) | `closed_book` | `r0r4pfq33aumoqq3870ud5ex` (Step 10) | `1.000` | `0.1257` | `0.1896` | `0.0958` | `0.000` |
| Model 4 RLM Engine (Cold) | `PrimeIntellect/INTELLECT-4` | `closed_book` | `w14kucwxkmyez00sffrmp41t` | `0.917` | `0.2830` | `0.3656` | `0.2268` | `0.000` |
| Model 4 RLM Engine (Manual Excerpt) | `PrimeIntellect/INTELLECT-4` | `grounded` | `zf4oixdc6hycwf4knsluy8ge` | `1.000` | `0.5358` | `0.5901` | `0.4835` | `0.292` |
| Field Repairman Bench (`v2g diagnose`) | `PrimeIntellect/INTELLECT-4` + BM25 + `DeterministicVerifier` | `neural-verified` | CLI / `/bench` live audit | `1.000` | `1.0000` | `1.0000` | `1.0000` | `1.000` |

## Live On-Demand GRPO LoRA Run (`r0r4pfq33aumoqq3870ud5ex`)

- **Model & Adapter**: `Qwen/Qwen3.5-4B`, LoRA `rank = 32`, `alpha = 64.0`, `lr = 2e-5`
- **Hardware**: `2x RTX_PRO_6000B_96GB` (`1` vLLM inference GPU + `1` FSDP trainer GPU)
- **Batching**: `max_steps = 10`, `batch_size = 16`, `group_size = 8` (`1,280` effective training rollouts)
- **Saved Checkpoint**: `r0r4pfq33aumoqq3870ud5ex-step_10` (`READY`, `19.8 GB`)

| Step | Train Reward Mean | Train Reward Max | Reasoning Truncation Rate | Mean Output Tokens | Closed-Book `val` | Closed-Book `test` |
|---:|---:|---:|---:|---:|---:|---:|
| `0` | — | — | — | — | `0.1284` | `0.1120` |
| `1` | `0.0580` | `0.5404` | `75.0%` | `2,843` | — | — |
| `2` | `0.1357` | `0.5663` | `62.5%` | `2,828` | — | — |
| `3` | `0.0168` | `0.1458` | `81.3%` | `2,917` | — | — |
| `4` | `0.0435` | `0.2973` | `81.3%` | `2,909` | — | — |
| `5` | `0.0775` | `0.6478` | `68.8%` | `2,631` | `0.0975` | `0.1022` |
| `6` | `0.0967` | `0.2919` | `43.8%` | `2,178` | — | — |
| `7` | `0.1259` | `0.3777` | `43.8%` | `2,349` | — | — |
| `8` | `0.1335` | `0.3940` | `18.8%` | `1,588` | — | — |
| `9` | `0.1497` | `0.4762` | `25.0%` | `2,075` | — | — |
| `10` | **`0.2134`** | `0.3450` | **`12.5%`** | **`1,141`** | `0.1016` | `0.0958` |

## Three Empirical Findings & Honesty Boundary

1. **Cold-Start Binary Gate Starvation (`v0.1.0` -> `v0.1.1`)**:
   In initial run `e4k5z23iptk6mtgegkp7j8vx` (`trainingteam/ac-repair-1959@0.1.0`), a binary `0.0` multiplier below `raw_required_coverage = 0.60` flattened `112/112` cold-start rollout groups to `0.0000` (`solved none=112` under `zero_advantage`) even though `Qwen/Qwen3.5-4B` emitted valid JSON (`parse_ok = 1.0`, `ungated_total = 0.15`). Replacing the sub-threshold cliff in `v0.1.1` with smooth `0.40..0.80` shaping (while keeping a hard `0.0` veto on unsafe recommendations and a `1.00x` step-up bonus at `>= 0.60`) restored `16/16 (100%)` trainable batch admission on every step.
2. **Reasoning Compression vs. Zero-Leakage Structural Holdout Transfer**:
   Over 10 on-demand GRPO steps (`7m 20s` step loop), `Qwen/Qwen3.5-4B` increased on-policy training reward **3.68x** (`0.0580 -> 0.2134`), slashed `<think>` token truncation **6x** (`75.0% -> 12.5%`), and compressed mean output length **2.49x** (`2,843 -> 1,141` tokens). However, because `ac-repair-1959-v0` splits by whole `rule_family`, the unseen `test` split tests totally disjoint mechanical subsystems whose exact 1959 numbers (e.g., `25-inch` vacuum oil-bubble test, `120-150 F` cylinder bath, `85%` fill limit) never appear in `train`. Short 10-step cold-start GRPO therefore does **not** magically invent unseen subsystem tolerances (`closed_book` `test`: `0.1120 -> 0.0958`, `safety_gate_passed = 0.0`).
3. **Why Field Deployment Requires Citation Retrieval + Verifier Gating**:
   Even `PrimeIntellect/INTELLECT-4` scores `0.2268` (`0.0%` strict safety gate) in `closed_book`, jumping to `0.4835` (`29.2%` strict safety gate) in `grounded` mode, and **`1.0000`** (`100%` strict safety gate) when paired with BM25 manual unit retrieval and live `DeterministicVerifier` contract enforcement in `v2g diagnose` / `/bench`. Closed-loop trace ingestion (`scripts/prime_model_factory_loop.py --prime-run-id w14kucwxkmyez00sffrmp41t`) clustered all 24 held-out traces into 5 ranked `FailureCluster` objects (led by critical `safety_critical_required_actions`) and 5 targeted `CurriculumRequest` artifacts for the next Prime Agent `/refine` cycle.
