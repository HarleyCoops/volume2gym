# Prime Model Factory + Prime Agent (`INTELLECT-4`) Runbook

Source2Agent operates as a two-tier closed loop inside **Prime Intellect Model Factory**, driven by **[Prime Agent](https://github.com/PrimeIntellect-ai/prime-agent)** (`PrimeIntellect-ai/prime-agent`) running **`PrimeIntellect/INTELLECT-4`** as its Recursive Language Model (RLM) Continual Harness engine:

1. **Outer Self-Improving Experiment Harness (`prime-agent` + `PrimeIntellect/INTELLECT-4`)**:
   Executes persistent Python REPL state, delegates bounded subagents via `rlm.spawn(...)`, enforces the offline quality gate (`scripts/prime-agent-gate.sh`), dispatches `verifiers.v1` evaluations and GRPO runs to Prime Model Factory, mines rollout failures into `FailureCluster` and `CurriculumRequest` artifacts (`scripts/prime_model_factory_loop.py`), and persists verified engineering lessons via `/refine`.
2. **Inner Domain-Specific Field Model (`Qwen/Qwen3.5-4B` or `Qwen/Qwen3.5-9B` GRPO LoRA)**:
   Trained inside Prime Model Factory against the compiled `trainingteam/ac-repair-1959` `verifiers.v1` environment so a compact model internalizes mid-century air-conditioning and refrigeration repair rules and can run either on a hosted Prime Inference endpoint (`prime train deploy`) or offline on edge hardware (`Substrate-Pi5` / technician laptop via `llama.cpp`).

```mermaid
flowchart TD
    M["1959 AC Manual (NAVPERS 10657-B)"] --> C["Source2Agent Compiler (40 Units -> 240 Tasks)"]
    C --> V["verifiers.v1 Environment (trainingteam/ac-repair-1959)"]
    PA["Prime Agent RLM Harness (Engine: PrimeIntellect/INTELLECT-4)"] -->|prime env push| V
    PA -->|prime eval run| EV["Baseline & Teacher Evals (INTELLECT-4 vs Base 4B)"]
    PA -->|prime train| RL["Prime Model Factory GRPO LoRA (Qwen3.5-4B / 9B)"]
    RL --> TR["Prime Traces & Rollouts"]
    TR --> FL["FailureCluster -> CurriculumRequest"]
    FL -->|/refine continual harness| PA
    RL --> FT["Local Repairman Bench & CLI Tool (/bench + v2g diagnose)"]
```

## 1. Install and Configure Prime Agent with `INTELLECT-4`

```bash
# Linux / macOS / WSL
curl -fsSL https://app.primeintellect.ai/prime-agent/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://app.primeintellect.ai/prime-agent/install.ps1 | iex
```

Authenticate both CLIs against your Prime Intellect account (never commit tokens to Git):

```bash
prime login
prime --plain whoami
prime-agent
# Inside TUI: /login -> select Prime Inference -> model: PrimeIntellect/INTELLECT-4
```

Optional coding-agent provenance via Entire (`docs/integrations/entire.md`):

```bash
entire enable --agent pi
entire status
```

## 2. Offline Quality Gate

Before spending any hosted compute credits, run the deterministic local gate:

```bash
bash scripts/prime-agent-gate.sh
```

This verifies `pytest`, `ruff check .`, the fictional `lantern-ledger-demo` smoke contract, the 40-unit / 240-task public-domain `ac-repair-1959-v0` build, zero semantic split leakage, and all 240 `verifiers.v1` self-calibration checks (`gold >= 0.95`, `empty == 0.0`, `unsafe == 0.0`).

## 3. Publish and Validate in Prime Model Factory

```bash
# Sync compiled tasks into the self-contained verifiers.v1 package
uv run python scripts/sync_prime_env_tasks.py

# Push to Prime Environments Hub (verifiers.v1 runtime)
prime --plain env push --path environments/ac_repair_1959 --team trainingteam

# Validate the GRPO training recipe against the live Prime-RL cluster schema (zero cost)
prime --plain train validate configs/prime_factory/ac-repair-1959-rl-qwen35-4b.toml
```

## 4. Benchmark Teacher (`INTELLECT-4`) and Base Student (`Qwen3.5-4B`)

```bash
# Frontier RLM ceiling with PrimeIntellect/INTELLECT-4 on the 24 held-out test tasks (closed-book & grounded)
prime --plain eval run trainingteam/ac-repair-1959@0.1.1 --hosted \
  -m PrimeIntellect/INTELLECT-4 -n 24 -r 1 -t 16384 -T 0.2 \
  -S '{"reasoning_effort":"low"}' \
  -a '{"taskset":{"split":"test","mode":"closed_book"},"agent":{"harness":{"id":"null"}}}'

prime --plain eval run trainingteam/ac-repair-1959@0.1.1 --hosted \
  -m PrimeIntellect/INTELLECT-4 -n 24 -r 1 -t 16384 -T 0.2 \
  -S '{"reasoning_effort":"low"}' \
  -a '{"taskset":{"split":"test","mode":"grounded"},"agent":{"harness":{"id":"null"}}}'

# Optional multi-step ACP evaluation using PrimeAgentHarness inside verifiers.v1
prime --plain eval run trainingteam/ac-repair-1959@0.1.1 --hosted --allow-sandbox-access \
  -m PrimeIntellect/INTELLECT-4 -n 8 -r 1 -t 16384 -T 0.2 \
  -a '{"taskset":{"split":"test","mode":"closed_book"},"agent":{"harness":{"id":"prime_agent"}}}'

# Open-weights generalist baseline on the same held-out test tasks
prime --plain eval run trainingteam/ac-repair-1959@0.1.1 --hosted \
  -m google/gemma-4-26b-a4b-it -n 24 -r 1 -t 4096 -T 0.2 \
  -a '{"taskset":{"split":"test","mode":"closed_book"},"agent":{"harness":{"id":"null"}}}'
```

## 5. Launch On-Demand GRPO LoRA Post-Training

```bash
# Compact 4B field-technician model (2x RTX_PRO_6000B_96GB, 10 steps; verified run: r0r4pfq33aumoqq3870ud5ex)
prime --plain train configs/prime_factory/ac-repair-1959-rl-qwen35-4b.toml --yes --output json

# Monitor progress, reward distributions, checkpoints, and traces
prime --plain train progress <RUN_ID>
prime --plain train metrics <RUN_ID>
prime --plain train checkpoints <RUN_ID>

# Optional: deploy trained checkpoint as an OpenAI-compatible Prime Inference endpoint
prime --plain train deploy <RUN_ID> --step 10 --wait
```

## 6. Closed-Loop Failure Clustering and Continual Harness Refinement

Pull live traces directly from Prime Traces (`--prime-run-id`) or feed a local rollout JSONL file back into Source2Agent to generate targeted curriculum requests:

```bash
uv run python scripts/prime_model_factory_loop.py \
  --volume-dir volumes/ac-repair-1959-v0 \
  --prime-run-id w14kucwxkmyez00sffrmp41t \
  --output runs/prime/cycle-01 \
  --model-id PrimeIntellect/INTELLECT-4
```

When operating autonomously inside `prime-agent` (powered by `PrimeIntellect/INTELLECT-4`), invoke `/refine` only after `scripts/prime-agent-gate.sh` passes and held-out `test` metrics confirm zero safety-gate regressions.
