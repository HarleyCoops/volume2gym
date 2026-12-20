# Lost Trades Bench roadmap (plan only; nothing here is built)

Goal: more manuals, same pipeline. Every manual below is a Bureau of Naval Personnel
"Navy training course". A work that U.S. Navy personnel prepared as part of their duties
is a U.S. Government work and has no U.S. copyright (17 U.S.C. 105).

## 1. How the list was checked

- **IA** = Internet Archive. The metadata record `https://archive.org/metadata/<id>` was
  fetched on 2026-12-20. Each IA item below has a PDF, a `_djvu.txt` OCR file, creator
  "Bureau of Naval Personnel" and a Public Domain Mark license field, unless noted.
  Page counts are scan leaf counts.
- **HT** = HathiTrust. The catalog API record
  `https://catalog.hathitrust.org/api/volumes/full/recordnumber/<n>.json` was fetched.
  Rights are `pd` (full view) unless marked `pdus` (public domain in the U.S. only).
  HathiTrust page images and OCR were **not** opened (HTTP 403 from the test
  environment). Many HT copies are Google scans; bulk download terms are **[CONFIRM]**.
- **DTIC and Google Books were not searched.**
- "Verified" below means that the record exists and matches title, number and year. It
  does not mean that anyone has read the manual, checked the title page for a copyright
  notice, or checked OCR quality. Those are per-manual intake steps (section 4).

## 2. Verified candidates

Estimates: the pilot source gave 40 reviewed units from 96 pages (0.42 units per page).
The table assumes that about 60% of a manual is procedural text of the same density
(0.25 units per leaf), 6 tasks per unit. These are planning numbers, not measurements.

| Manual | NAVPERS | Year | Where | Leaves / pages | Est. units | Est. tasks |
|---|---|---|---|---:|---:|---:|
| Utilities Man 1 & C (pilot source) | 10657-B | 1959 | IA `UtilitiesMan1andC10657B`; HT 008546685 | 426 | 105 | 630 |
| Utilities Man 3 & 2 | 10656-C | 1957 | IA `UtilitiesMan3and210656C` | 412 | 100 | 600 |
| Machinist's Mate 3 | 10522 | 1958 | IA `MachinistsMate310522` | 664 | 165 | 990 |
| Machinist's Mate 2 | 10523 | 1958 | IA `MachinistsMate210523`; HT 006503069 | 422 | 105 | 630 |
| Machinist's Mate 1 & C | 10525 | 1955 | IA `MachinistsMate1andC105251955`; HT 006503068 | 709 | 175 | 1,050 |
| Electrician's Mate 3 & 2 | 10546 | 1959 | IA `ElectriciansMate3and210546`; HT 102821398 | 735 | 185 | 1,110 |
| Electrician's Mate 1 & C | 10547-A | 1965 | IA `ElectriciansMate1andC10547A`; HT 007924006 | 193 | 50 | 300 |
| Boilerman 3 & 2 | 10535-C | 1955/56 | IA `Boilerman3and210535C`; HT 006544563 | 458 | 115 | 690 |
| Boilerman 1 & C | 10536-B | 1956/57 | IA `Boilerman1andC10536B`; HT 006543540 | 651 | 160 | 960 |
| Engineman 3 | 10539 | 1957 | IA `Engineman310539`; HT 006544567 | 727 | 180 | 1,080 |
| Engineman 2 | 10540 | 1957 | IA `Engineman210540`; HT 006544566 | 655 | 165 | 990 |
| Construction Electrician 3 & 2 | 10636-C | 1960 | IA `ConstructionElectrician3and210636C`; HT 007924005 | 250 | 60 | 360 |
| Construction Electrician 1 & C | 10637-B | 1962 | IA `ConstructionElectrician1andC10637B`; HT 007924003 | 259 | 65 | 390 |
| I.C. Electrician 2 | 10556 | 1955 | IA `ICelectrician210556`; HT 006543202 | 579 | 145 | 870 |
| Instrumentman 3 & 2 | 10193-A | 1961 | IA `Instrumentman3and210193A` | 326 | 80 | 480 |
| Basic Electricity | 10086 | 1956 | IA `BasicElectricity10086`; HT 006544198 | 700 | 175 | 1,050 |
| Use of Tools | 10623-A | 1952 | IA `UseOfTools10623A`; HT 006543386 | 267 | 65 | 390 |
| Basic Machines | 10624 | 1946 | IA `BasicMachines10624`; HT 001613923 | 196 | 50 | 300 |

Verified on HathiTrust only (no Internet Archive scan found; OCR access **[CONFIRM]**):

| Manual | NAVPERS | Year | HT record | Pages |
|---|---|---|---|---:|
| Engineman 1 & C | 10543-A | 1960 | 102465881 | 286 |
| Machinist's Mate 1 & C | 10525-A | 1960 | 102465882 | 361 |
| Machinery Repairman 3 & 2 | 10530-A | 1956 | 006543193 | 541 |
| Machinery Repairman 1 & C | 10531-A | 1959 | 006543203 | 444 |
| Shipfitter M 3 & 2 | 10565-C | 1958 | 006543183 | 725 |
| Damage Controlman 3 & 2 | 10571-D | 1960 | 102314345 | 272 |
| Fireman | 10520-A | 1954 | 006543331 | 355 |
| Aviation Machinist's Mate 3 | not shown in record | 1957 | 006503022 | 629 |
| Principles of Naval Engineering | 10788 | 1958 | 001624217 | 605 |

## 3. Flags and unverified items

- Machinist's Mate 2 (HT 006503069) is catalogued with imprint date "c1958". Check the
  title page for a copyright notice before use.
- IA `basicelectricity00unit` (1962) is a **commercial reprint** of Basic Electricity.
  Do not use it; use the Government Printing Office scan in the table.
- `pdus` items (for example Shipfitter 3 & 2 10595, 1962; Basic Machines 10624-A, 1965)
  are public domain in the U.S. only.
- **Unverified, do not list as available:** Machinist's Mate 3 & 2 combined volume
  (10524-A); Aviation Machinist's Mate NAVPERS numbers; "Tools and Their Uses" as
  NAVPERS 10085 (a 1954 "Basic hand tools skills" record matches by description only);
  Steelworker, Builder, Basic Hydraulics, Aircraft Engines, Blueprint Reading and
  Boilermaker items that appeared in search results but whose records were not fetched.
- Hull Maintenance Technician: the rating is later than the period. No candidate.

## 4. Pipeline for one new manual

| Step | Reuses | New work |
|---|---|---|
| 1. Pin the source: item ID, file hashes, rights note | `volumes/<id>/volume.json`, `RIGHTS.md` pattern | Read the title page and front matter for a copyright notice or contractor credit |
| 2. Pin the OCR excerpt and page map | `volume2gym.harbor.export.SourceText` (page split from printed page numbers, with checked overrides) | Check the leaf offset by eye; add overrides where the OCR lost a page number |
| 3. Extract knowledge units with verbatim anchors | `volume2gym.extraction`, `scripts/build_ac_repair_1959_v0.py` pattern | Human review of every unit |
| 4. Compile gym tasks and whole-family splits | `volume2gym.compiler`, `volume2gym.splitter` | none |
| 5. Write benchmark items (options, distractors, numbers, forbidden tags) with anchors | item schema in `volumes/ac-repair-1959-v0/bench/` | **Main cost.** About 6 items per unit. Needs a trade expert for distractors and forbidden tags |
| 6. Export Harbor folders | `scripts/export_harbor.py` (make the volume ID and task file arguments) | Small change: the script now names one volume |
| 7. Validate | `--check`, `tests/test_harbor_export.py`, `scripts/harbor_null_baselines.py`, Harbor oracle and nop | none |
| 8. Baselines | `scripts/run_pilot_baselines.py`, Harbor agents | API budget |

Known gaps to close before scale:

1. The other 36 units of `ac-repair-1959-v0` have no benchmark items (216 gym tasks).
2. The gym units for this volume contain some forbidden actions and page numbers that
   the source does not support (`docs/grading_spec.md`, section 4). Re-review the units
   against the scans before items are written from them.
3. Item writing is manual. A model can draft items, but the anchor check proves only
   that the true facts are in the source. It cannot prove that a distractor is wrong.
   Expert review is the control for that.
4. Private items: keep `bench/` files for scored items out of the public repository.

## 5. Suggested order

1. Finish `ac-repair-1959-v0`: 40 units, 240 items, expert-reviewed, private.
2. Utilities Man 3 & 2 (same rating, lower rate; shares vocabulary).
3. Machinist's Mate 3 and 2, Engineman 3 and 2, Boilerman 3 & 2 (propulsion and
   auxiliary machinery with strong safety content).
4. Electrician's Mate 3 & 2 and Basic Electricity (numeric and wiring items).
