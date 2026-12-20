# Harbor notes for Lost Trades Bench

Status: research notes, written 2026-12-20. Every statement has a source. Items that
could not be confirmed are marked **[CONFIRM]**.

## 1. Versions used

| Item | Value | Source |
|---|---|---|
| Harbor (upstream) | `harbor==0.30.0` from PyPI, `schema_version = "1.4"` | `https://pypi.org/project/harbor/`, repo `https://github.com/laude-institute/harbor` (the README now points to `harbor-framework/harbor`), commit `3e5af0ba5fa57b180c8b1b088aac24e4f3501958` (2026-12-18) |
| Harbor docs | `docs-mintlify/tasks/*.mdx` in that commit; site `https://harborframework.com/docs` | same commit |
| Harbor (Kaggle pin) | `harbor==0.15.0`, `schema_version = "1.3"` | `https://github.com/Kaggle/kaggle-benchmark-harbor-starter-template` (HEAD `b8447fd`) |
| Local runtime | Docker Engine 29.9.3, `-e docker` | this container |

The pilot tasks declare `schema_version = "1.3"` (the Kaggle template value). They were
run with the oracle agent under Harbor 0.30.0 (all tasks) and under Harbor 0.15.0 (one
task, as a compatibility check). Both versions accepted the folders.

## 2. Task format (Harbor spec)

A task is one folder (`docs-mintlify/tasks/overview.mdx`):

```text
<task>/
  instruction.md        required  markdown that is passed to the agent
  task.toml             required  configuration and metadata
  environment/          required  Dockerfile (or docker-compose.yaml, ...)
  tests/test.sh         required  verifier entry point
  solution/solve.sh     optional  reference script for the oracle agent
```

- **Instruction.** The text of `instruction.md` is passed to the agent as a string. It
  is not put in the container as a file. Harbor removes leading markdown comments, so a
  canary string can be put at the top (`tasks/instruction.mdx`).
- **Environment.** Harbor builds `environment/Dockerfile`. The agent sees only what the
  image contains. `tests/` and `solution/` are not in the image.
- **Tests.** After the agent stops, Harbor uploads `tests/` to `/tests/` and runs
  `tests/test.sh` in the task working directory. The script must write a number to
  `/logs/verifier/reward.txt`, or a JSON object of labeled numbers to
  `/logs/verifier/reward.json`. If both exist, Harbor uses `reward.json`
  (`tasks/verifier.mdx`). There is no pass/fail flag; a reward of 1 is a pass.
- **Solution.** The oracle agent copies `solution/` to `/solution` and runs
  `solve.sh` (`tasks/solution.mdx`).
- **Verifier sandbox.** If `verifier.environment_mode` and `[verifier.environment]` are
  omitted, the verifier runs in the agent container ("shared"). The pilot uses shared
  verification. `artifacts = ["/app/answer.json"]` is declared so that a separate
  verifier sandbox would also receive the answer.
- **Timeouts** (`tasks/configuration.mdx`): `verifier.timeout_sec` default 600,
  `agent.timeout_sec` default none, `environment.build_timeout_sec` default 600. The
  pilot sets 120 s (verifier), 900 s (agent), 600 s (build).
- **Resources.** `environment.cpus`, `memory_mb`, `storage_mb`. The pilot asks for 1 CPU,
  2048 MB, 4096 MB.
- **Network** (`tasks/network-policies.mdx`): `network_mode` is `public`, `no-network`
  or `allowlist`, and can be set for `[environment]`, `[agent]`, `[verifier]`. The
  `[agent]` value applies only while the agent runs, not while it is installed.
  Phase overrides need a provider with dynamic policy support; on Docker this needs
  nftables support in the kernel.

## 3. How to run locally

```bash
uv tool install harbor==0.30.0
harbor run --yes -p benchmarks/lost-trades/ac1959 -e docker --agent oracle -o jobs/oracle
harbor run --yes -p benchmarks/lost-trades/ac1959 -e docker --agent nop    -o jobs/nop
harbor run --yes -p benchmarks/lost-trades/ac1959 -e docker --agent claude-code -m <model> -o jobs/<name>
```

`-p` accepts one task folder or a folder of task folders. `--agent oracle` runs
`solution/solve.sh`; `--agent nop` does nothing. Kaggle's own flow is the same:
"oracle — all tests pass · score 1.0", "nop — all tests fail as expected · score 0.0"
(`https://www.kaggle.com/benchmarks/build`).

## 4. What Kaggle asks for

Sources: `https://www.kaggle.com/benchmarks/build`, the partnership form
`https://services.google.com/fb/forms/kagglebenchmarkpartnership/`, the starter template
above, `https://github.com/Kaggle/kaggle-sdk-python`
(`kagglesdk/benchmarks/types/benchmark_types.py`), and the Kaggle blog posts
`/blog/5m-kaggle-benchmark-fund/`, `/blog/rfb-a-request-for-benchmarks/`,
`/blog/why-your-startup-should-build-a-benchmark/`. Retrieved 2026-12-20 with a headless
browser.

- The product is in beta "before Q1 '27 GA launch"; "APIs, CLI workflows, and schemas are
  actively evolving".
- Step 1 is "Define your tasks in Harbor format": `instruction.md`, `environment/`,
  `tests/`, `solution/` (optional). "The tests decide pass/fail."
- Kaggle validation stages: NOP ("Passes when no attempt earns a reward"), ORACLE ("Passes
  when every attempt earns a reward of 1"), DEFAULT_CANDIDATE ("Passes when its run
  completes").
- Kaggle reads `cpus`, `memory_mb`, `storage_mb`, `gpus` and the agent and verifier
  network modes from `task.toml`.
- **Partnerships Track** ("For-Profit Collaborations"): funds "can include data/task
  collection, labeling, and infrastructure support". The form asks for exclusivity, prior
  exposure, data ownership, project maturity (Stage 1-4), task count, the public/private
  split, and whether tasks are "packaged in the Harbor container format". Stage 3 is
  "Some tasks run end to end and have been tested against at least one frontier model".
- **Hidden test set.** Kaggle recommends "exposing a small sample of your tasks and
  grading logic to the public while keeping the majority of your dataset private". The
  form asks: "Has any part of this benchmark (especially tasks planned for the private
  holdout split) been published on the public web ...?"
- LLM judges are permitted ("auxiliary" models). This benchmark does not use one.

**[CONFIRM]** with Kaggle: whether rewards must be binary; limits on image size, base
image, CPU, RAM and time; whether Kaggle enforces network isolation or follows
`task.toml`; whether Kaggle runs upstream Harbor or a fork; whether a canary is required.

## 5. Conflicts between the project brief and the spec

| Brief | Spec or finding | What was done |
|---|---|---|
| A task folder has `instruction.md`, `environment/`, `tests/`, `solution/` | Harbor also requires `task.toml` | `task.toml` is generated for each task |
| "tests decide pass/fail" | Harbor reads a numeric reward | `reward.json` has `reward` 0 or 1, plus labeled diagnostics |
| "Two variants per task" | Harbor has no variant concept | Each variant is a separate task folder: `<task-id>-closed-book`, `<task-id>-open-book` |
| "No network" for a deterministic test | `[verifier] network_mode = "no-network"` raised an error under Docker in this container (no nftables support) | The key is not set. The grader makes no network call by construction (standard library, no sockets). **[CONFIRM]** Kaggle sandbox isolation |
| Closed-book means that the agent cannot read the manual | A task cannot block web access for the agent without also blocking the agent's model API. `network_mode` stays `public`, as in Kaggle's template | Closed-book integrity depends on the runner (Kaggle states "Sandboxed runs with network isolation" and "Logged proxy calls"). This is an open item |
| Report the Fig. 5-9 capacitor task (`ac59-maint-03`) for each model | That unit is in the **train** split, not in the 24 held-out test tasks | It is exported as a separate 12-task probe set, `benchmarks/lost-trades/ac1959-probe/`, and is not counted in the pilot score |
| "Hold out test answers privately if Kaggle needs a hidden test set" | Kaggle recommends a private majority and asks about prior exposure | See the recommendation below |

## 6. Recommendation: public and private split

1. Treat the 24-task pilot (48 Harbor tasks) as the **public sample**: tasks, grader,
   reference answers. Its job is to show the format and the grading.
2. Build the scored benchmark from **new items that are never published**, and give them
   to Kaggle only as a private dataset. Do not publish their `tests/expected.json` or
   `solution/`.
3. Tell Kaggle about prior exposure. The older dataset
   `HarleyCooper/volume2gym-ac-repair-1959` is public and holds the knowledge units and
   the prose answer keys for all 240 gym tasks, including the units behind this pilot.
   The structured items, distractors and keys of this pilot are new and are not in that
   dataset, but the facts are. Decide before the application whether that dataset stays
   public. **[CONFIRM]**
4. Pushing this branch to a public GitHub repository also publishes the pilot answers.
   That agrees with point 1 only if the pilot stays the public sample.
