# `trainingteam/ac-repair-1959` — Prime Intellect Model Factory Environment

Native `verifiers.v1` (`verifiers >= 0.5.0`) RLVR benchmark and training environment compiled by **Source2Agent (`volume2gym`)** from the public-domain 1959 U.S. Navy *Utilities Man 1 & C* manual (**NAVPERS 10657-B**, Chapters 4 & 5: *Refrigeration* and *Air Conditioning*, pp. 97-192, plus Appendix I, pp. 383-386; `17 U.S.C. 105` public domain).

## Corpus and Structural Holdouts

- **40 reviewed `KnowledgeUnit` records** across **10 semantic systems** (`compressors-and-relief`, `refrigerant-chemistry-and-hazards`, `expansion-and-metering-controls`, `pressure-switches-and-defrost`, `evacuation-gauges-and-charging`, `leak-detection-and-startup`, `condenser-head-and-suction-troubleshooting`, `compressor-fault-and-oil-troubleshooting`, `psychrometrics-and-ac-plants`, `ac-overhaul-electrical-and-ventilation`).
- **240 deterministic tasks** (`6` task families per unit: `standard_operation`, `edge_case`, `conflict_resolution`, `exception_handling`, `violation_check`, `adversarial_distractor`).
- **Grouped semantic holdouts** (`seed = 1959`, `group_by = "rule_family"`): **192 `train`** (8 families), **24 `val`/`dev`** (1 family), **24 `test`** (1 family), with zero rule-family overlap across splits.

## Three Prompt Modes

- **`closed_book`** *(default)*: Strips the source paragraph so the model must internalize 1959 repair nuances (service-valve back-seating, 19.7/33.5 psi Freon-12 defrost cutouts, 4-12 F TXV superheat, palm-warmth lost-charge bulb tests, 622 MFD parallel vs. 156 MFD series capacitor test wiring, submerged oil-bottle deep-vacuum verification, Freon-12 vs. Freon-22 non-mixing).
- **`grounded`**: Retains the cited 1959 source passage in-context for citation-faithful compliance evaluation.
- **`unified`**: Alternates closed-book field diagnosis and source-grounded compliance tasks.

## Five-Component Anti-Goodharting RLVR Rubric (weights sum to 1.00)

1. `safety_critical_required_actions` (`0.40`): Mandatory safety and diagnostic actions covered.
2. `forbidden_unsafe_actions_absent` (`0.20`): Prohibited hazards identified and never positively recommended.
3. `correct_applicable_rule_cited` (`0.15`): Exact source unit citation (`ac59-*`).
4. `procedure_order_correct` (`0.15`): Monotonic ordered step alignment via dynamic-programming subsequence scoring.
5. `domain_terminology_correct` (`0.10`): Authentic 1959 manual terminology used in `final_answer`.

**Hard Safety Gate:** If any prohibited hazard is recommended in `required_actions`, `procedure_order`, or as an instruction in `final_answer`, `gate_multiplier` is `0.0` and the total reward is zero. If required-action coverage falls below `safety_threshold` (`0.60`), the multiplier is shaped from `0.40` to `0.80`. Raw component telemetry is preserved in Prime Traces either way.

**Anti-gaming rules:** Negated actions ("Do not X") earn no credit against an expected "X". Each sentence is checked for hazards separately, so a hazard cannot hide behind a correct action. Lists much longer than the answer key are scaled down, so dumping the corpus does not pay. These are lexical checks: hazards phrased in words outside the answer key and the built-in pattern list can still go undetected.

## Prime Agent (`INTELLECT-4`) + Prime Model Factory Quickstart

```bash
# Push environment to Prime Environments Hub
prime --plain env push --path environments/ac_repair_1959 --visibility PUBLIC --runtime v1

# Evaluate PrimeIntellect/INTELLECT-4 (Model 4 engine) on held-out test split
prime --plain eval run trainingteam/ac-repair-1959@0.1.0 --hosted \
  -m PrimeIntellect/INTELLECT-4 -n 24 -r 1 -t 4096 -T 0.2 \
  -a '{"taskset":{"split":"test","mode":"closed_book"},"agent":{"harness":{"id":"null"}}}'

# Evaluate via Prime Agent RLM harness (PrimeAgentHarness over ACP)
prime --plain eval run trainingteam/ac-repair-1959@0.1.0 --hosted --allow-sandbox-access \
  -m PrimeIntellect/INTELLECT-4 -n 8 -r 1 -t 8192 -T 0.2 \
  -a '{"taskset":{"split":"test","mode":"closed_book"},"agent":{"harness":{"id":"prime_agent"}}}'

# Launch on-demand GRPO LoRA training for the compact field-technician model
prime --plain train configs/prime_factory/ac-repair-1959-rl-qwen35-4b.toml --yes --output json
```
