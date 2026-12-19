#!/usr/bin/env bash
set -euo pipefail

# Offline, bounded completion gate for Prime Agent (INTELLECT-4) autonomous runs
# operating Source2Agent and Prime Model Factory environments.

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
python_bin="${PYTHON_BIN:-python}"

build_dir="$(mktemp -d /tmp/source2agent-gate.XXXXXX)"
trap 'rm -rf "$build_dir"' EXIT

"$python_bin" -m pytest
"$python_bin" -m ruff check .

"$python_bin" -m volume2gym compile \
  --volume-id lantern-ledger-demo \
  --units examples/lantern_ledger/units.json \
  --output "$build_dir/lantern" \
  --seed 7

"$python_bin" -m volume2gym validate "$build_dir/lantern"
"$python_bin" -m volume2gym reference-eval "$build_dir/lantern" \
  --output "$build_dir/lantern-eval" \
  --split test

"$python_bin" -m volume2gym compile \
  --volume-id ac-repair-1959-v0 \
  --units volumes/ac-repair-1959-v0/units.json \
  --output "$build_dir/ac-repair" \
  --seed 1959 \
  --group-by rule_family

"$python_bin" -m volume2gym validate "$build_dir/ac-repair"
"$python_bin" -m volume2gym inspect-artifacts "$build_dir/ac-repair"
"$python_bin" -m volume2gym reference-eval "$build_dir/ac-repair" \
  --output "$build_dir/ac-repair-eval" \
  --split test

test -s "$build_dir/lantern/manifest.json"
test -s "$build_dir/ac-repair/manifest.json"
test -s "$build_dir/ac-repair-eval/evaluation.json"

echo "Source2Agent + ac-repair-1959-v0 local quality gate: PASS"
