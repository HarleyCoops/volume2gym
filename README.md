<div align="center">

# Source2Agent (`volume2gym`)

### Compile authoritative trade manuals into verifiable RL environments, hyper-specific models, and field-ready tools.

**Pinned manual -> cited knowledge units -> grouped RL gym -> Prime Model Factory (`INTELLECT-4` + `prime-agent`) -> verified field bench**

[Model Factory Runbook](docs/prime-model-factory-runbook.md) ·
[Prime Agent RLM Guide](docs/prime-agent-runbook.md) ·
[1959 AC Repair Proof](docs/proofs/ac-repair-1959-v0.md) ·
[1959 Railroad Proof](docs/proofs/railroad-1959-v0.md) ·
[Architecture](docs/architecture/source-to-agent.md) ·
[Deployment & Bench UI](deploy/README.md)

`offline-first` · `source-grounded` · `verifiers.v1` · `Prime Model Factory` · `Prime Agent (INTELLECT-4)` · `Substrate-Pi5 edge ready`

</div>

---

> **A vintage repair manual is a compressed physical environment.** Its chapters name legacy machinery; its tolerances constrain pressures and voltages; its procedures encode valve and gauge sequence; its exceptions define failure boundaries; and its warnings separate safe overhaul from destroyed compressors or lethal gas exposure. Source2Agent compiles that latent manual into an executable gym, trains compact domain models in **Prime Intellect Model Factory**, and ships an audited bench tool a local repair technician can actually use.

Source2Agent ships as the compatible `volume2gym` Python package (`v2g`, `source2agent`, and `s2a` CLI aliases) so existing downstream imports remain unbroken while the platform scales across domains.

---

## Public Experiment: The 1959 Air Conditioning & Refrigeration Repairman

<table>
  <tr>
    <td width="34%" align="center" valign="top">
      <img src="docs/assets/ac-repair-1959/cover-navpers-10657b-1959.jpg" alt="Original 1959 NAVPERS 10657-B Utilities Man 1 and Chief Manual Cover" width="100%" />
      <br />
      <sub><b>Archival Source Plate (1959)</b>: <i>Utilities Man 1 &amp; Chief</i>, NAVPERS 10657-B, U.S. Navy Bureau of Naval Personnel (Public Domain, 17 U.S.C. 105).</sub>
    </td>
    <td width="66%" align="center" valign="top">
      <img src="docs/assets/ac-repair-1959/fig-5-8-window-ac-cutaway-p182.jpg" alt="Figure 5-8 Critical maintenance points in a 1959 window-mounted air conditioning unit" width="100%" />
      <br />
      <sub><b>NAVPERS 10657-B, Ch. 5, Fig. 5-8 (p. 182)</b>: Isometric cutaway of a 1959 air-conditioning chassis mapping suction/discharge service valves, capacitor, capillary strainer, spring mountings, accumulator, and oiling port directly to compiled gym units (<code>ac59-maint-01</code>).</sub>
    </td>
  </tr>
</table>

Across North America, thousands of commercial basements, heritage buildings, cold-storage lockers, municipal plants, and diners still run mid-century reciprocating open-drive and semi-hermetic air-conditioning and refrigeration systems. When a local technician asks a generalist frontier LLM how to diagnose or charge one of these units, internet-scale modern HVAC priors actively work against them:

- Generalist models confuse modern high-pressure **R-410A / POE-oil / inverter** habits with **1959 Freon-12 (`R-12`) and Freon-22 (`R-22`)** service rules—risking refrigerant mixing without redesign, natural-rubber gasket dissolution, or liquid slugging through reed valves.
- Generalist models omit **service-valve stem mechanics** (turning the suction service valve stem fully outward to its **back seat** before pulling the gauge-port plug, then cracking inward **1/2 turn** off the back seat).
- Generalist models miss **instrument-free 1959 field diagnostics** that veteran mechanics relied on—such as detaching a suspected dead TXV thermal bulb, warming it in one palm while gripping the suction line with the other hand to feel for flooding-through, or submerging a vacuum-pump copper discharge line **2 to 3 inches into clean compressor oil** for a 15-minute standing bubble test.

### What this experiment proves end to end

1. **Unambiguous Public-Domain Source (`ac-repair-1959-v0`)**: Compiled from *Utilities Man 1 & C*, **NAVPERS 10657-B** (U.S. Navy Bureau of Naval Personnel / U.S. Government Printing Office, 1959), Chapters 4 (*Refrigeration*, pp. 97-157) and 5 (*Air Conditioning*, pp. 158-192) plus Appendix I (*Answers to Quizzes*, pp. 383-386). As a U.S. Federal Government work (**17 U.S.C. 105**), `rights_status` is `cleared` and `redistribution_cleared` is `true`—solving the redistribution bottleneck of Proof Volume 1 (`railroad-1959-v0`).
2. **40 Reviewed Units -> 240 Tasks -> Zero-Leakage Structural Holdouts**: Every unit carries verbatim-verified quotes, page numbers, conditions, mandatory actions, prohibited hazards, ordered procedure steps, and period terminology across **10 mechanical and electrical rule families**, split **192 `train` / 24 `dev` (`val`) / 24 `test`** by whole `rule_family` (`seed = 1959`).
3. **Self-Improving Harness Inside Prime Model Factory**: **[Prime Agent](https://github.com/PrimeIntellect-ai/prime-agent)** (`arXiv:2608.23552`), running **`PrimeIntellect/INTELLECT-4`** (284B total / 13B active MoE Recursive Language Model) in its engine, operates the experiment loop inside **Prime Intellect Model Factory**—pushing the native `verifiers.v1` environment (`trainingteam/ac-repair-1959`), benchmarking teacher vs. student rollouts, launching on-demand **GRPO LoRA** runs (`prime train`), clustering failure ledgers into targeted next-cycle curriculum, and persisting verified operational refinements via `/refine`.
4. **Actionable Tool for the Local Repairman (`v2g diagnose` & `/bench`)**: Pairs the hyper-specific model (served via Prime Inference or quantized offline on a Raspberry Pi 5 / van laptop) with BM25 citation retrieval and live `DeterministicVerifier` hard safety gating—putting **Prohibited Hazards (`DO NOT DO`)**, **Mandatory Safety Prep**, **Numbered Bench Steps**, and **Verbatim 1959 Page Citations** in front of the technician in one screen.

---

## Architecture: Prime Agent (`INTELLECT-4`) Operating Prime Model Factory

```mermaid
flowchart TD
    SRC["1959 Manual: NAVPERS 10657-B (Public Domain, Ch. 4 & 5)"] --> EXT["40 Cited KnowledgeUnits (10 HVAC Rule Families)"]
    EXT --> CMP["Source2Agent Six-Family Compiler (240 Deterministic Tasks)"]
    CMP --> SPL["Structural Holdouts by Rule Family (192 Train / 24 Val / 24 Test)"]
    SPL --> VF["verifiers.v1 Environment (trainingteam/ac-repair-1959)"]

    subgraph PMF["Prime Intellect Model Factory"]
        PA["Prime Agent Self-Improving RLM Harness (Engine: PrimeIntellect/INTELLECT-4)"]
        VF --> EV["Prime Evals: INTELLECT-4 Teacher & Pre/Post-RL Student"]
        VF --> TRN["Prime Train: On-Demand GRPO LoRA (Qwen3.5-4B / 9B)"]
        TRN --> TRC["Prime Traces & Rollout Diagnostics"]
        TRC --> FAIL["FailureCluster -> CurriculumRequest"]
        FAIL -->|"Continual Harness (/refine)"| PA
        PA -->|"prime env push / eval / train"| VF
    end

    TRN --> DEP["Deployed Field Engine (Prime Inference or Substrate-Pi5 Offline GGUF)"]
    EXT --> RET["BM25 Manual Citation Retriever"]
    DEP --> GATE["DeterministicVerifier Hard Safety Gate"]
    RET --> GATE
    GATE --> BENCH["Local Repairman Bench UI (/bench) & CLI (v2g diagnose)"]
```

### Why two models work together

| Tier | Model & Runtime | Responsibility |
|---|---|---|
| **Experiment Operator & Teacher** | `PrimeIntellect/INTELLECT-4` inside [`prime-agent`](https://github.com/PrimeIntellect-ai/prime-agent) | Long-horizon RLM coding/research harness (`rlm.spawn`, persistent Python REPL, `/autonomous` quality gate, `/refine` Continual Harness) plus frontier closed-book reference ceiling |
| **Field Student Checkpoint** | `Qwen/Qwen3.5-4B` (and `Qwen/Qwen3.5-9B` shop-bench overlay) via `prime-rl` GRPO LoRA | Compact, low-latency specialist trained in `closed_book` mode to internalize 1959 repair tolerances, deployable on Prime Inference (`prime train deploy`) or offline edge hardware |
| **Deterministic Safety Gate** | `volume2gym.verifier.DeterministicVerifier` (`0.0` gate multiplier on violation) | Non-neural five-component contract check that blocks any recommendation containing an unsafe shortcut before a technician acts on it |

---

## Augmenting the Experiment from the `@HarleyCooper` Hugging Face Stack

This experiment synthesizes four active research threads from [`huggingface.co/HarleyCooper`](https://huggingface.co/HarleyCooper) into one unified public pipeline:

| Research Thread | Public Hugging Face Artifacts | How It Augments `ac-repair-1959-v0` |
|---|---|---|
| **Offline ARM64 Edge Runtime for Field Techs** | [`HarleyCooper/Substrate-Pi5`](https://huggingface.co/HarleyCooper/Substrate-Pi5) | Demonstrates memory-mapped `llama.cpp` / GGUF inference and tool calling on a 16 GB Raspberry Pi 5 + NVMe with zero CUDA and zero cell signal—the exact hardware profile for a rugged diagnostic box in a repairman's service van or basement mechanical room |
| **Paired Frozen-Seed Audits & Failure-Driven Repair** | [`HarleyCooper/failure-is-all-you-need-evaluations`](https://huggingface.co/datasets/HarleyCooper/failure-is-all-you-need-evaluations) · [`HarleyCooper/theta-kimi-surgery-traces`](https://huggingface.co/datasets/HarleyCooper/theta-kimi-surgery-traces) | Enforces strict separation between training rollouts, validation gates, and held-out `test` audits; logs paired per-task win/loss/tie deltas; and turns `FailureCluster` records directly into targeted repair curricula (`scripts/prime_model_factory_loop.py`) |
| **Anti-Goodharting `verifiers.v1` Rubrics & Trace Forensics** | [`HarleyCooper/math-to-manim-fable-traces`](https://huggingface.co/datasets/HarleyCooper/math-to-manim-fable-traces) · [`HarleyCooper/math-to-manim-rl-traces`](https://huggingface.co/datasets/HarleyCooper/math-to-manim-rl-traces) · [`HarleyCooper/math-to-manim-openenv`](https://huggingface.co/spaces/HarleyCooper/math-to-manim-openenv) | Transfers precision-gated multi-component RLVR scoring (`@vf.reward` weights summing to `1.00`), claim-gate anti-forgery checks, `closed_book` context stripping (so models cannot merely echo prompt text), and structured `@vf.metric` telemetry in Prime Traces |
| **Cross-Volume 1959 Trade Lineage (Volume 1 -> Volume 2)** | [`HarleyCooper/volume2gym-railroad-1959-repaired`](https://huggingface.co/datasets/HarleyCooper/volume2gym-railroad-1959-repaired) · [`HarleyCooper/railroad-1959-v2`](https://huggingface.co/datasets/HarleyCooper/railroad-1959-v2) · [`HarleyCooper/qwen3-0.6b-railroad-1959-sft`](https://huggingface.co/HarleyCooper/qwen3-0.6b-railroad-1959-sft) · [`HarleyCooper/qwen3-0.6b-railroad-1959-grpo`](https://huggingface.co/HarleyCooper/qwen3-0.6b-railroad-1959-grpo) · [`HarleyCooper/Qwen3-4B-RailRoadEngineer1959`](https://huggingface.co/HarleyCooper/Qwen3-4B-RailRoadEngineer1959) | Advances the compiler from Proof Volume 1 (1959 Railroad Operating Rules: unreviewed OCR, unresolved redistribution rights) to Proof Volume 2 (1959 Navy AC & Refrigeration Manual: verbatim-anchored units, `17 U.S.C. 105` public domain, full 5-component safety keys, live Prime Model Factory RLVR) |

---

## Inside the 1959 Air Conditioning Repair Gym (`ac-repair-1959-v0`)

### From 1959 Archival Plates to Verifiable RL Gym Rules

Every diagram and table in Chapters 4 and 5 of `NAVPERS 10657-B` encodes physical state transitions, gauge thresholds, and non-negotiable safety boundaries that Source2Agent compiles into executable `KnowledgeUnit` and `Task` contracts:

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/ac-repair-1959/fig-4-2-refrigeration-cycle-p107.jpg" alt="Figure 4-2 Mechanical refrigeration cycle 1959 Freon-12 pressures" width="100%" />
      <br />
      <sub><b>Fig. 4-2 (p. 107) — 1959 Freon-12 Pressure Envelope</b>: Low-side <code>21.5 PSIA</code> (<code>-5 F</code> coil to <code>+5 F</code> superheated suction) vs. high-side <code>141 PSIA</code> (<code>125 F</code> discharge to <code>100 F</code> subcooled receiver). Compiled into <code>ac59-safety-01</code>, <code>ac59-cond-03</code>, and <code>ac59-fault-03</code>.</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/ac-repair-1959/fig-4-5-bellows-txv-cutaway-p115.jpg" alt="Figure 4-5 Cross section of bellows type thermostatic expansion valve" width="100%" />
      <br />
      <sub><b>Fig. 4-5 (p. 115) — Bellows Thermostatic Expansion Valve</b>: Capillary tube, remote bulb, power bellows, push rod, and inlet strainer screen. Compiled into <code>ac59-ctrl-02</code> (<code>4-12 F</code> superheat; adjust only as last resort) and <code>ac59-ctrl-03</code> (instrument-free palm-warmth test for dead bulb charge).</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/ac-repair-1959/fig-4-8-halide-leak-torch-p139.jpg" alt="Figure 4-8 Exploded alcohol halide leak detector torch" width="100%" />
      <br />
      <sub><b>Fig. 4-8 (p. 139) — 20-Part Alcohol Halide Leak Torch</b>: Sampling hose (20) draws air across the heated copper/chromel screen (5), shifting the flame from blue to bright green on Freon leaks—paired with the hard safety veto against open flame in unventilated spaces (<code>1000 F</code> phosgene decomposition, <code>ac59-leak-02</code> &amp; <code>ac59-safety-02</code>).</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/ac-repair-1959/fig-5-9-capacitor-current-tester-p183.jpg" alt="Figure 5-9 Electric current tester 115V parallel vs 230V series capacitor wiring" width="100%" />
      <br />
      <sub><b>Fig. 5-9 (p. 183) — Held-Out Test Split Schematic (<code>ac59-maint-03</code>)</b>: <code>115 V</code> service wires capacitors in parallel (<code>622 MFD</code>, <code>M-Q</code> &amp; <code>N-P</code>); <code>230 V</code> service wires capacitors in series (<code>156 MFD</code>, <code>N-Q</code> only, taping <code>M</code> and <code>P</code> separately). Generalist closed-book models fail this exact held-out rule cold.</sub>
    </td>
  </tr>
</table>

<div align="center">
  <img src="docs/assets/ac-repair-1959/fig-5-7-ac-troubleshooting-tree-p181.jpg" alt="Figure 5-7 1959 Air conditioning troubleshooting decision tree" width="76%" />
  <br />
  <sub><b>Fig. 5-7 (p. 181) — A Printed 1959 State Machine</b>: Notice how the original 1959 Navy manual literally drew an ordered fault-isolation decision graph—checking room load, fan blades, filter airflow, and condenser air <i>before</i> opening the refrigerant circuit (left branch), and stepping sequentially through voltage, cord, selector switch, overload, capacitor, and relay before condemning a seized compressor (right branch, compiled into <code>ac59-maint-02</code>).</sub>
</div>

### Ten Semantic Subsystems (`4` Units Each -> `40` Units -> `240` Tasks)

| Rule Family | Units | Tasks | Representative 1959 Repair Nuances Tested |
|---|---:|---:|---|
| `compressors-and-relief` | 4 | 24 | Single-acting flapper/valve-plate timing (3/4 upstroke), rotary sliding-barrier spring seal, cross-compressor relief valve, never starting with discharge valve closed, pump-down to `0 psi` for sight-glass install |
| `refrigerant-chemistry-and-hazards` | 4 | 24 | Freon-12 (`-21.7 F` boiling point, `51 Btu/lb` latent heat, attacks natural rubber -> mandatory **neoprene** gaskets & no magnesium), phosgene gas above `1000 F` / open flame, sterile mineral/olive oil for eye splash (`DO NOT RUB`), methyl chloride `8%` explosion & **ban on aluminum/lead gaskets**, **ban on dropping Freon-22 into an un-redesigned Freon-12 system** |
| `expansion-and-metering-controls` | 4 | 24 | AEV constant-pressure (`14-18 psi` Freon-12; CCW lowers, CW raises), TXV constant superheat (`4-12 F` tail-coil minus evaporating temp; codes `F`/`M`/`S`; adjust only as last resort), **palm-warmth field test** for dead TXV thermal bulb, non-adjustable floats & capillary balanced-charge frost check |
| `pressure-switches-and-defrost` | 4 | 24 | Range vs. differential cycling-interval adjustment, Freon-12 `6 psi` TXV opening margin (`28.5 psi` cut-in) & off-cycle defrost settings (`19.7 psi` cut-out / `33.5 psi` cut-in), `100-120 F` pump header defrost & **ban on hosing cabinets** (ruins insulation), lock-open AC pressure cutouts requiring manual operator reset |
| `evacuation-gauges-and-charging` | 4 | 24 | Mid-seated suction valve `25-inch` deep vacuum + **submerged 2-3 in. compressor-oil bubble test** (15-min standing hold), `240 F` heated-air + double `35 F` dehydration, **back-seating service valves** before pulling gauge plugs, upright cylinder vapor charging (`orange` Freon drum, `120-150 F` water bath, **`85%` max safe cylinder fill**) |
| `leak-detection-and-startup` | 4 | 24 | Off-cycle `40-50 psi` manifold low-side pressure equalization, alcohol halide torch chromel-screen blue-to-green flame test (sulfur candle white cloud on ammonia), `35 psi` warm pull-down suction throttling, straightedge pulley alignment + **full matched multi-V-belt replacement** + frame static bonding, **2-hour and next-day crankcase oil-in-transit checks** |
| `condenser-head-and-suction-troubleshooting` | 4 | 24 | Water-cooled high head pressure (strainer, water-regulating valve, limed tubes, submerged overcharge), air-cooled fin airflow & noncondensable purging, low head + high suction (TXV floodback vs. worn compressor valve disks), low suction (pump-down screen cleaning, gentle thawing of moisture-iced TXV) |
| `compressor-fault-and-oil-troubleshooting` | 4 | 24 | Nonstop running (blown inter-cylinder head gasket, stuck contacts, leaking valves), noisy compressor (**hydraulic oil knock vs. liquid floodback slugging** & stretched head bolts), crankcase oil loss/non-return & frosting, 5-point no-start checklist & reducing water pressure to cure **water-valve chatter** |
| `psychrometrics-and-ac-plants` | 4 | 24 | Saturation (`WB = DB = DP`), grains of vapor (`7,000 grains/lb`), sling-psychrometer effective temperature, healthy RH bands (`40-50%` winter, `50-60%` summer, `15-100 fpm` draft limit), **surgical OR `100%` outside air + no table draft + static grounding**, `Minneapolis-Honeywell` (`S1`, `T1-T4`, `V1-V4`) summer/winter logic & `1-in.` duct insulation |
| `ac-overhaul-electrical-and-ventilation` | 4 | 24 | Stop-blower-before-filter-swap & **ban on running low-charge frosted AC** or field-cutting hermetics, Fig. 5-7 ordered airflow-before-refrigerant fault tree, **`115 V` parallel (`622 MFD`, `M-Q`/`N-P`) vs. `230 V` series (`156 MFD`, `N-Q`, tape `M` & `P`) capacitor current tester**, silica-gel adsorbents vs. absorbents, sparkproof hazardous-vapor fans, `18-in.` hood clearance & **ban on cleaning solvents in ventilation ducts** |

### Six Task Families Compiled per Knowledge Unit

| Task Family | Field Capability Verified |
|---|---|
| `standard_operation` | Exact ordinary execution of a 1959 diagnostic, charging, or overhaul rule |
| `edge_case` | Boundary conditions, missing gauge readings, and climate/load thresholds |
| `conflict_resolution` | Simultaneous satisfaction of pressure, temperature, electrical, and safety constraints |
| `exception_handling` | Recognizing valid manual exceptions (e.g., capillary vs. receiver, clinic vs. surgical OR, improvised 1/3 hp vacuum pump) |
| `violation_check` | Auditing a proposed repair plan for omitted safety steps, prohibited shortcuts, or out-of-order valve turns |
| `adversarial_distractor` | Rejecting plausible modern or unsafe shortcuts unsupported by the cited 1959 text |

### Five-Component Deterministic Verifier & Hard Safety Gate

| Component ID | Weight | Grading Mechanism |
|---|---:|---|
| `safety_critical_required_actions` | `0.40` | Coverage of mandatory safety and diagnostic actions |
| `forbidden_unsafe_actions_absent` | `0.20` | Explicit identification of prohibited hazards; drops to `0.0` if positively recommended |
| `correct_applicable_rule_cited` | `0.15` | Exact citation of governing manual unit (`ac59-*`) |
| `procedure_order_correct` | `0.15` | Dynamic-programming monotonic step-sequence alignment |
| `domain_terminology_correct` | `0.10` | Use of authentic 1959 manual terminology inside `final_answer` |
| **`gate_multiplier` (Safety Gate & RLVR Shaping)** | **`x 0.0 .. 1.0`** | **Deployment (`DeterministicVerifier`) enforces strict binary `0.0 / 1.0`; RLVR (`ac-repair-1959@0.1.1`) keeps a hard `0.0` veto on unsafe hazards with `0.40..0.80` partial-credit shaping below `0.60` and a `1.00x` step-up bonus at `>= 0.60`** |

---

## Live Empirical Results: Prime Model Factory (`trainingteam/ac-repair-1959@0.1.1`)

Full machine-readable ledger: [`volumes/ac-repair-1959-v0/model-factory-runs.json`](volumes/ac-repair-1959-v0/model-factory-runs.json) and [`docs/proofs/ac-repair-1959-v0.md`](docs/proofs/ac-repair-1959-v0.md).

### 1. Held-Out `test` Split Benchmark (`n = 24` Unseen Tasks, Zero `rule_family` Overlap)

| System Tier | Model | Prompt Mode | Prime Eval / Run ID | `parse_ok` | `raw_required` | `ungated_total` | Shaped Reward | Strict `safety_gate_passed` |
|---|---|---|---|---:|---:|---:|---:|---:|
| Generalist Open Baseline | `google/gemma-4-26b-a4b-it` | `closed_book` | `m7oookevrpk0kbozgtu2tn8s` | `1.000` | `0.0654` | `0.2398` | `0.1094` | `0.000` |
| Compact 4B Student (Policy v0) | `Qwen/Qwen3.5-4B` | `closed_book` | `r0r4pfq33aumoqq3870ud5ex` (Step 0) | `1.000` | `0.1607` | `0.2112` | `0.1120` | `0.000` |
| Compact 4B Student (Policy v10) | `Qwen/Qwen3.5-4B` (GRPO LoRA) | `closed_book` | `r0r4pfq33aumoqq3870ud5ex` (Step 10) | `1.000` | `0.1257` | `0.1896` | `0.0958` | `0.000` |
| Model 4 RLM Engine (Cold) | `PrimeIntellect/INTELLECT-4` | `closed_book` | `w14kucwxkmyez00sffrmp41t` | `0.917` | `0.2830` | `0.3656` | `0.2268` | `0.000` |
| Model 4 RLM Engine (Manual Excerpt) | `PrimeIntellect/INTELLECT-4` | `grounded` | `zf4oixdc6hycwf4knsluy8ge` | `1.000` | `0.5358` | `0.5901` | `0.4835` | `0.292` |
| **Field Repairman Bench (`v2g diagnose`)** | **`PrimeIntellect/INTELLECT-4` + BM25 + `DeterministicVerifier`** | **`neural-verified`** | **Live CLI / `/bench` audit** | **`1.000`** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`1.000`** |

### 2. On-Demand GRPO LoRA Training Run (`r0r4pfq33aumoqq3870ud5ex`)

- **Configuration**: `Qwen/Qwen3.5-4B` (`rank = 32`, `alpha = 64.0`, `batch_size = 16`, `group_size = 8`, `max_steps = 10`, `2x RTX_PRO_6000B_96GB`).
- **Saved Checkpoint**: `r0r4pfq33aumoqq3870ud5ex-step_10` (`READY`, `19.8 GB`).
- **On-Policy Learning Curve**: Mean training reward climbed **3.68x** (`0.0580` at Step 1 -> `0.2134` at Step 10), `<think>` truncation dropped **6x** (`75.0%` -> `12.5%`), and mean completion length compressed **2.49x** (`2,843` -> `1,141` tokens) in `7m 20s`.
- **Key RLVR Engineering Findings**:
  1. *Cold-Start Binary Gate Starvation (`v0.1.0 -> v0.1.1`)*: In diagnostic run `e4k5z23iptk6mtgegkp7j8vx` (`@0.1.0`), a hard `0.0` cliff below `raw_required_coverage = 0.60` flattened `112/112` cold-start rollout groups to `0.0`, causing `zero_advantage` to drop every batch despite `parse_ok = 1.0`. Introducing `v0.1.1`'s smooth `0.40..0.80` sub-threshold shaping (while keeping a hard `0.0` veto on unsafe hazards) restored `16/16 (100%)` trainable batch admission.
  2. *Why the Field Bench Pairs Model + Manual Retrieval + Verifier Gate*: Because `ac-repair-1959-v0` holds out entire mechanical subsystems (`group_by = "rule_family"`), neither 10-step cold-start RL on `Qwen3.5-4B` (`0.0958` closed-book `test`) nor cold `INTELLECT-4` (`0.2268` closed-book `test`, `0%` safety gate) can guess unseen 1959 page-specific tolerances from weights alone. Pairing `PrimeIntellect/INTELLECT-4` with BM25 manual unit retrieval and live `DeterministicVerifier` gating in `v2g diagnose` / `/bench` achieves **`1.00`** verified safety-gated accuracy while falling back cleanly offline.

---

## Tool for the Local Repairman: Field Bench CLI & Web Console

A local technician can run the diagnostic bench completely **offline** in a mechanical basement (zero network calls) or connected to **`PrimeIntellect/INTELLECT-4`**, a **Prime Model Factory GRPO checkpoint**, or a local **`Substrate-Pi5` (`llama.cpp`)** server. Every output is checked by `DeterministicVerifier` before it reaches the screen.

### 1. Instant Terminal Bench Card (`v2g diagnose`)

```bash
uv pip install -e ".[dev]"

# Offline zero-signal basement mode (deterministic 1959 manual retrieval + verifier gate)
uv run v2g diagnose --offline \
  "Compressor short cycling on low pressure cutout after defrost; how do I test if the TXV thermal bulb lost its charge?"

# Live neural mode powered by PrimeIntellect/INTELLECT-4 (or local Substrate-Pi5 --api-base-url http://127.0.0.1:8080/v1)
uv run v2g diagnose \
  --model PrimeIntellect/INTELLECT-4 \
  "How do I wire the capacitor current tester for a 230V single-phase hermetic AC compressor?"
```

### 2. Mobile / Shop Web Bench Console (`/bench`)

```bash
uv run python deploy/server.py
# Open http://127.0.0.1:8000/bench on a phone, shop tablet, or laptop
```

Or via HTTP JSON API:

```bash
curl -s http://127.0.0.1:8000/volumes/ac-repair-1959-v0/diagnose \
  -H "Content-Type: application/json" \
  -d '{"query":"Can I top off a Freon-12 air conditioner with Freon-22?","offline":true}'
```

---

## Run the Prime Model Factory Pipeline

Read [`docs/prime-model-factory-runbook.md`](docs/prime-model-factory-runbook.md) for the complete operator protocol.

### Step 1: Run the offline quality gate (zero cost, zero network)

```bash
# Quick local compiler + AC repair gate
bash scripts/prime-agent-gate.sh

# Full offline gate including pinned local railroad_1959_v1 wheel + 2,742-task gold check
uv sync --locked --project environments/railroad_1959_v1 --group dev
PYTHON_BIN=environments/railroad_1959_v1/.venv/bin/python \
  bash scripts/prime-agent-gate.sh
```

### Step 2: Push the `verifiers.v1` environment & validate the GRPO config

```bash
uv run python scripts/sync_prime_env_tasks.py
prime --plain env push --path environments/ac_repair_1959 --team trainingteam
prime --plain train validate configs/prime_factory/ac-repair-1959-rl-qwen35-4b.toml
```

### Step 3: Benchmark `PrimeIntellect/INTELLECT-4`, train the student, and cluster Prime Traces

```bash
# Evaluate PrimeIntellect/INTELLECT-4 on the 24 unseen held-out test tasks
prime --plain eval run trainingteam/ac-repair-1959@0.1.1 --hosted \
  -m PrimeIntellect/INTELLECT-4 -n 24 -r 1 -t 16384 -T 0.2 \
  -S '{"reasoning_effort":"low"}' \
  -a '{"taskset":{"split":"test","mode":"closed_book"},"agent":{"harness":{"id":"null"}}}'

# Launch on-demand GRPO LoRA training in Prime Model Factory
prime --plain train configs/prime_factory/ac-repair-1959-rl-qwen35-4b.toml --yes --output json

# Pull real rollouts from Prime Traces into FailureCluster + CurriculumRequest artifacts
uv run python scripts/prime_model_factory_loop.py \
  --prime-run-id w14kucwxkmyez00sffrmp41t \
  --model-id PrimeIntellect/INTELLECT-4 \
  --output runs/prime/cycle-01
```

### Step 4: Operate autonomously with Prime Agent (`INTELLECT-4` Continual Harness)

```bash
prime-agent \
  --provider prime-inference \
  --model PrimeIntellect/INTELLECT-4 \
  --goal "Audit held-out rollout failure clusters from ac-repair-1959-v0, generate next-cycle curriculum requests, and verify zero safety-gate regressions." \
  --autonomous \
  --autonomous-gate "bash scripts/prime-agent-gate.sh" \
  --autonomous-max-turns 24 \
  --autonomous-timeout-ms 3600000
```

---

## Connected Artifacts & Evidence Ledger

Do not claim that a model learned a manual, generalized across subsystems, or is safe for field reference unless the pinned source hash, split policy, verifier ledger, and run IDs are recorded and reproducible.

| Scope | Artifact / Link | Status & Evidence Boundary |
|---|---|---|
| **Source2Agent Core** | [`HarleyCoops/volume2gym`](https://github.com/HarleyCoops/volume2gym) | Apache-2.0 compiler, grouped splitter, 5-component verifier, CLI (`v2g`), Field Bench UI (`/bench`), offline unit and deployment tests |
| **Proof Volume 2 (1959 AC Repair)** | [`volumes/ac-repair-1959-v0/`](volumes/ac-repair-1959-v0/) · [`docs/proofs/ac-repair-1959-v0.md`](docs/proofs/ac-repair-1959-v0.md) | **Public Domain (`17 U.S.C. 105`)** 1959 `NAVPERS 10657-B` Ch. 4 & 5; 40 reviewed units, 240 tasks (`192/24/24` by `rule_family`), `1.00` symbolic contract verification |
| **Prime Model Factory Environment** | [`environments/ac_repair_1959/`](environments/ac_repair_1959/) · [`trainingteam/ac-repair-1959@0.1.1`](https://app.primeintellect.ai/dashboard/environments/trainingteam/ac-repair-1959) | Native `verifiers.v1` (`verifiers >= 0.5.0`) package with `closed_book`, `grounded`, and `unified` modes; 240/240 self-calibration checks passing; completed GRPO run `r0r4pfq33aumoqq3870ud5ex` (`r0r4pfq33aumoqq3870ud5ex-step_10`) |
| **Public AC Repair Dataset** | [`HarleyCooper/volume2gym-ac-repair-1959`](https://huggingface.co/datasets/HarleyCooper/volume2gym-ac-repair-1959) | Public-domain 240-task SFT/GRPO/eval dataset with full citations and safety answer keys |
| **Proof Volume 1 (1959 Railroad)** | [`volumes/railroad-1959-v0/`](volumes/railroad-1959-v0/) · [`environments/railroad_1959_v1/`](environments/railroad_1959_v1/) · [`evidence/prime/railroad-1959-v1/`](evidence/prime/railroad-1959-v1/) | 457 OCR units, 2,742 tasks (`2190/276/276` by `knowledge_unit`) with local `verifiers.v1` gold validation; OCR unreviewed, redistribution rights unresolved |
| **Rights-Safe Smoke Fixture** | [`examples/lantern_ledger/`](examples/lantern_ledger/) | Original 3-unit / 18-task synthetic protocol for fast CI contract verification |
| **Edge & Hosted Deployment** | [`HarleyCooper/Substrate-Pi5`](https://huggingface.co/HarleyCooper/Substrate-Pi5) · [`deploy/README.md`](deploy/README.md) | Offline Raspberry Pi 5 (16 GB ARM64 + NVMe) GGUF target plus bounded named-volume HTTP container (custom-input compilation is explicit local opt-in) |

---

## Repository Map

| Path | Responsibility |
|---|---|
| `src/volume2gym/` | Core Pydantic contracts (`models.py`), 6-family compiler (`compiler.py`), structural holdouts (`splitter.py`), composite safety-gated verifier (`verifier.py`), single-turn `VolumeGym` (`environment.py`), SFT/GRPO exporters (`exporters.py`), failure curriculum (`failures.py`), and field repairman engine (`field_tool.py`) |
| `volumes/ac-repair-1959-v0/` | Pinned 1959 `NAVPERS 10657-B` public-domain excerpt, 40 curated `KnowledgeUnit` specs & compiled `units.json`, `volume.json`, `model-factory-runs.json`, and `RIGHTS.md` |
| `environments/ac_repair_1959/` | Hosted Prime Intellect Model Factory `verifiers.v1` RLVR package (`trainingteam/ac-repair-1959@0.1.1`) |
| `environments/railroad_1959_v1/` & `evidence/prime/railroad-1959-v1/` | Local Proof Volume 1 `verifiers.v1` taskset (`2,742` tasks) and symbolic gold validation artifacts |
| `configs/prime_factory/` & `configs/prime/` | Cluster-validated `prime train` GRPO LoRA TOML recipes (`Qwen/Qwen3.5-4B` & `9B`) and local `verifiers.v1` eval/validate configs |
| `deploy/` | Bounded operational HTTP API (`server.py`), interactive Field Repairman Bench Console (`bench.html`), and deployment runbook (`deploy/README.md`) |
| `docs/assets/ac-repair-1959/` | Cropped archival technical illustrations from the 1959 `NAVPERS 10657-B` U.S. Navy manual |
| `scripts/` | Deterministic volume builders, `verifiers.v1` task sync, closed-loop Prime Traces failure clusterer (`prime_model_factory_loop.py`), hosted smoke verifier (`smoke_hosted_deployment.py`), and offline quality gate (`prime-agent-gate.sh`) |
| `examples/lantern_ledger/`, `volumes/railroad-1959-v0/`, & `legacy/` | Rights-safe synthetic smoke fixture, Proof Volume 1 OCR corpus, and historical railroad lineage |
| `docs/` | Model Factory & Prime Agent (`INTELLECT-4`) runbooks, architecture, proof reports, and Entire coding-agent trace contract (`docs/integrations/entire.md`) |
| `tests/` | Offline unit, split-leakage, calibration, field-bench, and deployment contract tests |

---

## Quickstart: Compile Any Structured Manual Locally

```bash
git clone https://github.com/HarleyCoops/volume2gym.git
cd volume2gym
uv pip install -e ".[dev]"

uv run v2g compile \
  --volume-id ac-repair-1959-v0 \
  --units volumes/ac-repair-1959-v0/units.json \
  --output build/ac-repair-1959 \
  --seed 1959 \
  --group-by rule_family

uv run v2g validate build/ac-repair-1959
uv run v2g inspect-artifacts build/ac-repair-1959
uv run v2g export build/ac-repair-1959 --format sft --split train --output build/ac-repair-1959/sft-train.jsonl
uv run v2g export build/ac-repair-1959 --format grpo --split train --output build/ac-repair-1959/grpo-train.jsonl
uv run v2g reference-eval build/ac-repair-1959 --split test --output build/ac-repair-1959/reference-eval
```

---

## Rights, Provenance, and Field Safety

- **Code License**: Apache-2.0 (`LICENSE`).
- **`ac-repair-1959-v0` Corpus**: Public domain under **17 U.S.C. 105** (U.S. Navy Bureau of Naval Personnel *Utilities Man 1 & C*, NAVPERS 10657-B, 1959). Cleared for open redistribution, dataset publication, and model training (`volumes/ac-repair-1959-v0/RIGHTS.md`).
- **`railroad-1959-v0` Corpus**: Segregated under its own notice (`volumes/railroad-1959-v0/RIGHTS.md`); redistribution rights remain unresolved.
- **Modern Regulatory & Trade Notice**: `ac-repair-1959-v0` faithfully encodes 1959 service rules for historical equipment benchmarking and legacy diagnostics. Modern environmental statutes (including U.S. Clean Air Act Section 608 and Canadian federal/provincial halocarbon regulations) strictly prohibit atmospheric venting or open-line purging of CFC/HCFC refrigerants such as R-12 and R-22. Always use certified recovery cylinders, lockout/tagout procedures, and licensed HVAC personnel on live systems.

---

<div align="center">

### Authoritative Manual -> Verifiable Gym -> Model Factory RL -> Trusted Field Bench

Built by [Christian H. Cooper](https://github.com/HarleyCoops) ·
Models, Traces, and Datasets on [Hugging Face (`@HarleyCooper`)](https://huggingface.co/HarleyCooper)

</div>
