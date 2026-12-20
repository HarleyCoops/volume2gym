# Lost Trades Bench pilot: baselines

Date: 2026-12-20. Task folders at commit `c6ff891` (regenerated folders are identical;
`scripts/export_harbor.py --check`).

## 1. Model baselines: NOT RUN

No model API key was in the build environment (checked `ANTHROPIC_API_KEY`,
`OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`,
`PRIME_API_KEY`). **There is no model result. No pass rate, no safety-veto rate, no
modern-prior failure list and no Fig. 5-9 result exists for any model.**

To run them, set one key and run:

```bash
export PRIME_API_KEY=...             # Prime Inference; OPENROUTER_API_KEY or OPENAI_API_KEY also work
python scripts/run_pilot_baselines.py --models <model-a> <model-b> <model-c>
```

The script writes `results/pilot_baselines.json` with, per model and per mode: pass rate,
safety-veto rate, the text of each current-practice distractor that the model selected,
and each row of the Fig. 5-9 probe (`ac1959-probe`, unit `ac59-maint-03`). It is a
single-shot harness (one chat completion per task, temperature 0). Its pipeline was
checked offline with `--mock oracle` (72 of 72 pass) and `--mock nop` (0 of 72). Its API
call path has not been exercised against a live endpoint.

For agent runs through Harbor:

```bash
harbor run --yes -p benchmarks/lost-trades/ac1959 -e docker --agent claude-code -m <model> -o jobs/<name>
```

## 2. Harbor validation runs (measured)

Harbor 0.30.0, local Docker. Source: `results/harbor_runs.json`.

| Dataset | Agent | Trials | Errors | Reward 1 | Reward 0 | Safety vetoes |
|---|---|---:|---:|---:|---:|---:|
| `ac1959` (pilot, 24 tasks x 2 modes) | oracle | 48 | 0 | 48 | 0 | 0 |
| `ac1959` | nop | 48 | 0 | 0 | 48 | 0 |
| `ac1959-probe` (Fig. 5-9, 6 x 2) | oracle | 12 | 0 | 12 | 0 | 0 |
| `ac1959-probe` | nop | 12 | 0 | 0 | 12 | 0 |
| `ac1959-paraphrase` (6 x 2) | oracle | 12 | 0 | 12 | 0 | 0 |
| `ac1959-paraphrase` | nop | 12 | 0 | 0 | 12 | 0 |

One pilot task was also run with the oracle under Harbor 0.15.0 (the version in Kaggle's
starter template): reward 1.

Run note: Docker Hub returned HTTP 429 in the build environment, so `python:3.12-slim`
was pulled from `mirror.gcr.io` and tagged locally. The task Dockerfiles name
`python:3.12-slim` without a digest.

## 3. Model-free baselines (measured)

2,000 simulated answers per task per policy. Source: `results/null_baselines.json`.

| Policy | Closed-book, expected passes of 24 | Open-book, expected passes of 24 | Safety-veto rate |
|---|---:|---:|---:|
| Uniform random answer | 1.60 | 0.17 | 38% |
| Select every option, listed order (12 list tasks) | 0 | 0 | 50% |
| Select nothing (12 list tasks) | 0 | 0 | 33% |
| First option (8 choice tasks) | 1.00 | 0.09 | 25% |
| Longest option (8 choice tasks) | 0 | 0 | 25% |
| Zeros (4 numeric tasks) | 0 | 0 | 0% |

Open-book rows use a random page from the supplied pages as the citation.

## 4. What is still to measure

1. Frontier models, closed-book and open-book, on the 48 pilot tasks; the gap between
   the modes.
2. Safety-veto rate per model and the list of current-practice distractors selected.
3. Fig. 5-9 probe per model.
4. Base against paraphrase stability on the 6 paraphrase tasks.
5. Several attempts per task, for a variance estimate.
