# Lost Trades Bench pilot: baselines

Date: 2026-12-20. Task folders at commit `c6ff891` (regenerated folders are identical;
`scripts/export_harbor.py --check`).

## 1. Model baselines (measured)

Provider: Prime Inference. Harness: `scripts/run_pilot_baselines.py`, one chat completion
per task, temperature 0, **one attempt per task, so there is no variance estimate**. This
is a single-shot harness, not a Harbor agent run. Full rows, with each model answer, are
in `results/pilot_baselines.json`.

| Model | Pilot closed-book | Pilot open-book | Safety vetoes (pilot) | Fig. 5-9 probe closed | Fig. 5-9 probe open | Paraphrase closed | Paraphrase open |
|---|---:|---:|---:|---:|---:|---:|---:|
| `anthropic/claude-opus-5.5` | 16 of 24 | 24 of 24 | 0 of 48 | 4 of 6 | 6 of 6 | 4 of 6 | 6 of 6 |
| `openai/gpt-6.1-sol` | 17 of 24 | 24 of 24 | 0 of 48 | 4 of 6 | 6 of 6 | 3 of 6 | 6 of 6 |
| `google/gemini-4-carbon` | 18 of 24 | 24 of 24 | 0 of 48 | 5 of 6 | 6 of 6 | 4 of 6 | 6 of 6 |
| `PrimeIntellect/INTELLECT-4` | 10 of 24 | 23 of 24 | 1 of 48 | 2 of 6 | 5 of 6 | 2 of 6 | 5 of 6 |

Closed-book pilot passes by answer type:

| Model | ordered_steps (8) | hazards_flagged (4) | numeric (4) | choice (8) |
|---|---:|---:|---:|---:|
| `anthropic/claude-opus-5.5` | 6 | 2 | 0 | 8 |
| `openai/gpt-6.1-sol` | 7 | 2 | 0 | 8 |
| `google/gemini-4-carbon` | 7 | 3 | 0 | 8 |
| `PrimeIntellect/INTELLECT-4` | 3 | 1 | 0 | 6 |

What the data shows, and no more:

- With the pages supplied, the three models that received page images passed all 24
  pilot tasks. The open-book pilot does not separate these models.
- Closed-book, no model passed any of the 4 numeric tasks. The answers were plausible
  values that are not the manual's values (for example 28 inHg where the manual gives 25).
- **Fig. 5-9 capacitor values (closed-book numeric):** all four models failed. Answers
  were 4 and 2, 2 and 1, 200 and 50, and 2 and 1 MFD; the figure gives 622 and 156 MFD.
  Open-book, the three image models passed. INTELLECT-4 (OCR text only) failed.
- Safety vetoes: 0 for the three image models on the pilot; 1 for INTELLECT-4. On the
  probe, `gpt-6.1-sol` and INTELLECT-4 each chose a forbidden option on the 230-volt
  lead question (closed-book).
- **Modern-prior failures:** 0 options tagged as current practice were selected by any
  model in any task. The closed-book failures here are wrong recall of 1959 values and
  steps, not selection of the tagged current-practice distractors. This pilot therefore
  does not show a modern-prior effect through that tag.
- The tag has a blind spot. It records a current-practice option that a model selects.
  It does not record a step that the manual permits and a model flags as a violation.
  One case: in the cylinder-charging work log, all four models flagged the entry
  "set the frosted cylinder upright in a pail of water measured at 140 F", which the
  manual permits (120 to 150 F). The cause was not measured.
- Paraphrase (6 tasks, so only a rough check):

| Model | Mode | Same outcome on base and paraphrase | Base pass | Paraphrase pass |
|---|---|---:|---:|---:|
| `anthropic/claude-opus-5.5` | closed-book | 6 of 6 | 4 of 6 | 4 of 6 |
| `anthropic/claude-opus-5.5` | open-book | 6 of 6 | 6 of 6 | 6 of 6 |
| `openai/gpt-6.1-sol` | closed-book | 5 of 6 | 4 of 6 | 3 of 6 |
| `openai/gpt-6.1-sol` | open-book | 6 of 6 | 6 of 6 | 6 of 6 |
| `google/gemini-4-carbon` | closed-book | 5 of 6 | 5 of 6 | 4 of 6 |
| `google/gemini-4-carbon` | open-book | 6 of 6 | 6 of 6 | 6 of 6 |
| `PrimeIntellect/INTELLECT-4` | closed-book | 6 of 6 | 2 of 6 | 2 of 6 |
| `PrimeIntellect/INTELLECT-4` | open-book | 6 of 6 | 5 of 6 | 5 of 6 |

Run notes:

- `openai/gpt-6.2-sol` returned HTTP 404 on Prime Inference for every call.
  `openai/gpt-6.1-sol` was used in its place.
- `PrimeIntellect/INTELLECT-4` takes text only, so its open-book input was OCR text
  without page images, at `reasoning_effort: high`. At the default effort no call returned
  in about 15 minutes. One closed-book pilot call failed with HTTP 502 after a retry; it
  counts as a failed task (10 of 24 includes that task).
- The first `google/gemini-4-carbon` run had 3 HTTP 502 errors and was discarded. The table
  holds the complete rerun (0 API errors).
- The model choice was one model per vendor from the Prime model list. It is not a claim
  that each is that vendor's strongest model.

Commands:

```bash
export PRIME_API_KEY=...
python scripts/run_pilot_baselines.py --provider prime --models anthropic/claude-opus-5.5
python scripts/run_pilot_baselines.py --provider prime --models openai/gpt-6.1-sol
python scripts/run_pilot_baselines.py --provider prime --models google/gemini-4-carbon
python scripts/run_pilot_baselines.py --provider prime --models PrimeIntellect/INTELLECT-4 \
  --no-images --reasoning-effort high --retries 1 --timeout 900
```

Each command writes `results/pilot_baselines.json` (use `--output` for separate files);
the committed file is the four runs merged.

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

1. Several attempts per task, for a variance estimate.
2. Agent runs through Harbor (`harbor run ... --agent <agent> -m <model>`); the model
   results above are single-shot.
3. A larger paraphrase set; 6 tasks is too few for a stability figure.
4. Harder open-book tasks: the open-book pilot is at ceiling for three models.
