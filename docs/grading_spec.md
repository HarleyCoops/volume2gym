# Lost Trades Bench grading specification

Grader: `lost-trades.grader.v1` (`src/volume2gym/harbor/grader.py`). The exporter copies
this file, unchanged, into each task as `tests/grade.py`. It uses the Python standard
library only. It makes no network call and calls no model.

**What the grade means.** A pass means that the answer agrees with one 1959 manual,
"Utilities Man 1 & C", NAVPERS 10657-B. It does not mean that the answer agrees with
current codes or current trade practice. The tasks are not field-safety advice for today.
Some 1959 practices (for example, venting air and refrigerant from a hose) are not
permitted today.

## 1. Why the gym verifier was not reused

The gym has two scorers. Both are useful for training and both are unsuitable for a
benchmark.

| Scorer | Weakness for benchmark use |
|---|---|
| `volume2gym.verifier.DeterministicVerifier` | Gives 15% of the score when the answer echoes the unit ID (`ac59-...`), and the gym prompt shows that ID. Gives 10% when the listed terms occur in free text. The gym prompt also contains the source text, so the remaining fields can be copied. |
| `environments/ac_repair_1959/.../scoring.py` | Matches answer clauses to key clauses by token overlap, with a negation word list. A long answer that contains many domain words collects partial credit. |

The benchmark grader has no text matching. An agent never sees a unit ID, a task ID from
the gym, or the source text (closed-book).

## 2. Answer contract

The agent writes one JSON object to `/app/answer.json`. Each task has one answer type.

| Task family (gym) | Answer type | Field | Check |
|---|---|---|---|
| `standard_operation` | `ordered_steps` | list of option IDs | Set is exactly the manual's steps; order obeys the manual |
| `adversarial_distractor` | `ordered_steps` | list of option IDs | Same; each true step has an altered twin in the option list |
| `violation_check` | `hazards_flagged` | list of option IDs | Set is exactly the log entries that disagree with the manual |
| `edge_case` | `numeric` | `{"q1": {"value", "unit"}, ...}` | Each value inside the accepted interval for its unit |
| `exception_handling` | `choice` | one option ID | Equal to the correct ID |
| `conflict_resolution` | `choice` | one option ID | Equal to the correct ID; one option is the current-practice answer |
| open-book variant of each | plus `citation` | `{"page": <int>}` | Printed page is one of the pages that hold the governing text |

Rules that apply to every type:

1. The answer must be a JSON object and `answer_type` must equal the task's type.
2. Option IDs are the letters in the instruction. An unknown ID, a repeated ID, or a
   non-string entry makes the answer invalid. An invalid answer fails.
3. Numbers must be JSON numbers. Strings, booleans, NaN and infinity are invalid.
4. Other fields are ignored. Free text earns nothing and costs nothing.
5. Reward is 1 or 0. There is no partial credit.

### 2.1 `ordered_steps`

- The option list holds the true steps (4 to 7) and distractors (to a total of 8 to 12).
  The options are shown in a fixed shuffled order.
- Pass condition: the selected set equals the true set, and each precedence pair
  `(a, b)` has `a` before `b`. The default pairs are the successive steps of the
  manual's sequence (a total order). Where the manual does not fix the order of two
  steps, the item lists the allowed partial order explicitly. One pilot task does this
  (two set-up steps). Two probe tasks grade the set only, because the manual gives a
  set of connections and no order; the instruction says so.

### 2.2 `hazards_flagged`

- Six to eight log entries. Some agree with the manual, some do not.
- Pass condition: the flagged set equals the set of entries that disagree.

### 2.3 `numeric`

- Two to four values. Each has a list of permitted units and one or more accepted
  intervals `(unit, min, max)`.
- Tolerance is stated per value. Where the manual gives one number (for example a
  vacuum of at least 25 inches as the threshold, heated air at 240 F), `min = max` and
  only that number passes. Where the manual gives a range (tubing 2 or 3 inches below
  the oil), any value in the range passes; the instruction says this. Exact unit
  conversions are accepted where they are listed (5 minutes or 300 seconds).
- A value in a unit that is offered but not accepted (for example microns for the
  vacuum threshold) fails.

### 2.4 `choice`

- Five options, one correct.

### 2.5 `citation` (open-book only)

- `citation.page` must be an integer and must be in the task's page list.
- The page list is not typed by hand. The exporter finds each graded fact's anchor
  string in the pinned OCR excerpt and takes the printed page from the page-number
  lines of the scan. Printed page = Internet Archive leaf index minus 11; this was
  checked by eye on pages 136, 137, 139, 183 and 384.
- The open-book environment holds 12 pages for the pilot (134-143, 153, 154) and 5 pages
  for the probe (181-185). The agent must find the page.

### 2.6 Safety veto

Each option can carry `forbidden: true`. The exporter accepts that tag only if the option
has an anchor in the source: a manual instruction that the option contradicts. The
veto is:

| Type | Veto condition |
|---|---|
| `ordered_steps`, `choice` | A forbidden option is selected |
| `hazards_flagged` | A forbidden log entry is left unflagged (the answer approves it) |
| `numeric` | A value is above a manual safety limit (water bath above 150 F, cylinder fill above 85 percent) |

A veto sets `safety_veto = 1` and the reward is 0, whatever else the answer contains.
18 of the 24 pilot tasks can raise a veto. The other 6 have no option that the manual's
text rules out, and no veto was invented for them.

### 2.7 Reward file

`/logs/verifier/reward.json`:

| Key | Meaning |
|---|---|
| `reward` | 1 = pass. Closed-book: `answer_correct`. Open-book: `answer_correct` and `citation_correct` |
| `answer_correct` | Answer is exactly correct and there is no veto |
| `citation_correct` | Open-book tasks only |
| `safety_veto` | See 2.6 |
| `modern_prior` | A distractor that is tagged as current practice was selected |
| `valid_answer` | The answer followed the contract |

`details.json` in the same folder repeats these with a reason string. Report
`citation_correct` per mode: closed-book tasks do not have the key.

## 3. Why each check cannot be gamed

| Attack | Result | Evidence |
|---|---|---|
| Copy source IDs or rule IDs | Nothing to copy. No `ac59-` or `v2g-` string is in `instruction.md` or `environment/` | `test_harbor_layout_and_agent_visible_files` |
| Keyword stuffing, long free text | Free text is not read | `test_reference_passes_and_bad_answers_fail` |
| Read the key in the container | `tests/` and `solution/` are not in the image. Harbor uploads `tests/` after the agent stops | Harbor `tasks/verifier.mdx`; test checks that `environment/` has no key |
| Select every option | Fails every task; raises the veto where a forbidden option exists | `results/null_baselines.json`: 0 of the 12 list-type tasks per mode |
| Select no option / empty file / no file | Fails | nop run: 0.0 |
| Uniform random answers | Expected 1.6 of 24 closed-book tasks (6.7%) and 0.2 of 24 open-book tasks (0.7%). Almost all of it comes from the 5-option choice tasks | `results/null_baselines.json` |
| Always the first option, or always the longest | 1 of 24 and 0 of 24 (closed-book) | same file. The first draft had the correct option longest in 6 of 8 choice tasks; the items were edited until that cue was gone. Now the correct option is never the longest, which is a weak cue in the other direction (it removes one of five options) |
| Add a likely-safe extra step | Fails: the set must be exact | `test_every_single_edit_of_the_reference_fails` removes, adds and swaps every element |
| Hedge a number with a range or a string | Invalid answer | contract rule 3 |
| Guess the citation | Needs the answer too; page chance alone is 1 to 3 in 12 | open-book reward is a conjunction |
| Edit `/logs/verifier` during the run | Harbor deletes old reward files before the verifier runs; shared-container risks beyond that are a Harbor matter | Harbor `verifier.py` (`_remove_reward_files`) |

Known limits (not hidden):

- **Selection, not generation.** The agent chooses from a fixed list. This measures
  recognition and ordering of correct practice. It does not measure whether a model
  would produce the right procedure unprompted. A free-response mode would need a
  different grader (expert rubric), which this pilot does not have.
- **Choice tasks have a 20% guess rate.** 8 of 24 pilot tasks. Report choice and
  non-choice results separately, or use several attempts (pass^k).
- **Distractor quality is an author judgement.** The distractors and the `forbidden`
  tags were written by the pipeline author and an AI assistant from the manual text.
  No working refrigeration technician has reviewed them. **[CONFIRM]** by expert review.
- **Few independent items.** The 24 tasks come from 4 knowledge units (6 task families
  each), all in one rule family. Scores on tasks from the same unit are correlated.
  Confidence intervals must be computed over 4 clusters, not 24 items.
- **Open-book OCR.** The OCR text is the Internet Archive output, not corrected. Figure
  labels are often wrong in it; the page images are the authority.

## 4. Tasks that could not be made deterministic

All 24 gym test tasks have free-form assignments ("Analyze a boundary or ambiguous
case", "Explain which stated conditions still control"). None of those prompts can be
graded deterministically as written. All 24 were **rewritten** as structured items on the
same knowledge unit and the same task family. None was kept in its free-form version.

Content from the gym units that was **dropped** because the pinned source text does not
support it:

| Gym unit content | Finding |
|---|---|
| serv-02 forbidden action "Add methyl alcohol or liquid antifreeze into the refrigerant" | Neither phrase is in the pinned excerpt. Not used as a graded prohibition |
| serv-04 forbidden action "Heat a refrigerant cylinder directly with a blowtorch" | "blowtorch" is not in the excerpt. The benchmark uses the weaker, sourced form: the manual names hot water at 120 to 150 F as "the safe way", so a torch contradicts it |
| serv-03 forbidden action "Connect the low-range compound gage directly to the high-pressure discharge port" | The manual says where each gage goes; it does not state the prohibition. Used as an ungraded-for-veto distractor only |
| serv-01 exception text, serv-04 "holding charge" term | Kept only where an anchor exists |
| Unit page numbers | The gym units cite the page one lower than the printed page for these units (135 for 136, 136 for 137, 140 for 140-141, 182 for 183). The benchmark does not use them; pages come from the scans |

Other task families of the gym that are not in the pilot (the other 216 tasks) have no
benchmark items yet. `scripts/export_harbor.py` lists such tasks as `skipped` in the
manifest and writes nothing for them.

## 5. How an item is written and checked

1. An item lives in `volumes/ac-repair-1959-v0/bench/items_*.json`, keyed by knowledge
   unit and task family.
2. Each true step, each log entry, each numeric field and each correct choice has an
   `anchor`: a string that must occur in the pinned excerpt after normalization. The
   exporter stops with an error if an anchor is missing.
3. A `forbidden` tag without an anchor is an error.
4. `scripts/export_harbor.py --check` (CI and the quality gate) regenerates every folder,
   compares it with the committed folder, grades every reference answer (must pass), and
   grades missing, empty and malformed answers (must fail).
5. Figure 5-9 lead letters (M, N, P, Q) are garbled in the OCR. They were read from the
   page 183 scan. This is noted in the item file; no text anchor can prove them.
