# Prime Agent RLM Harness Guide

[Prime Agent](https://github.com/PrimeIntellect-ai/prime-agent) (`arXiv:2608.23552`) is the self-improving Recursive Language Model (RLM) and Continual Harness (`arXiv:2605.09998`) that operates Source2Agent experiments inside **Prime Intellect Model Factory**, using **`PrimeIntellect/INTELLECT-4`** as its engine.

For the complete end-to-end Model Factory workflow (`prime env push`, `prime eval run`, `prime train`, `prime traces`, and failure-driven curriculum refinement), read **[`docs/prime-model-factory-runbook.md`](prime-model-factory-runbook.md)**.

## Role Separation

| Component | Role in Source2Agent |
|---|---|
| `PrimeIntellect/INTELLECT-4` + `prime-agent` | Outer RLM experiment operator (persistent Python REPL, `rlm.spawn(...)` subagents, `/autonomous` quality-gated loops, `/refine` continual harness state) and held-out teacher benchmark |
| `trainingteam/ac-repair-1959` (`verifiers.v1`) | Deterministic 5-component RLVR taskset and hard safety gate hosted in Prime Model Factory |
| `Qwen/Qwen3.5-4B` / `Qwen/Qwen3.5-9B` LoRA | Compact hyper-specific student model post-trained via GRPO in Prime Model Factory for field deployment (`prime train deploy` or offline `Substrate-Pi5` GGUF) |
| Entire (`entire enable --agent pi`) | Git-native coding-agent session checkpoint layer (`docs/integrations/entire.md`) |

## Autonomous Quality-Gated Session

From a clean branch worktree with `PrimeIntellect/INTELLECT-4` selected as the Prime Inference model:

```bash
prime-agent \
  --provider prime-inference \
  --model PrimeIntellect/INTELLECT-4 \
  --goal "Operate the ac-repair-1959-v0 Model Factory cycle: verify the offline gate, audit held-out failure clusters, and propose curriculum or verifier refinements without weakening safety gates." \
  --autonomous \
  --autonomous-gate "bash scripts/prime-agent-gate.sh" \
  --autonomous-gate-retries 3 \
  --autonomous-max-turns 24 \
  --autonomous-timeout-ms 3600000
```

## Continual Harness Discipline (`/refine`)

1. Never weaken `DeterministicVerifier` or `ac_repair_1959.scoring` thresholds to inflate scores.
2. Never re-use `test` split rollouts as training examples; `rule_family` holdouts remain frozen across cycles.
3. Persist only verified operational lessons (e.g., recurring physical/safety failure modes, Prime CLI conventions, or schema invariants) via `/refine`, and review harness diffs like code.
