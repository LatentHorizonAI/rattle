#!/bin/bash
# usage (inside ONE gate slot): gate.sh antt bash run_extras_mutants.sh MUTANTS_DIR
# Checks every MUTANTS_DIR/mNN project one after another, single-threaded, all in ONE cache folder that is created
# empty at the start of the run (a fresh cache costs about 9 MB on this disk, so one per mutant would not fit).
# Sharing is sound for rejections: cache entries are keyed by content, and no mutated declaration was ever admitted.
set -u
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
D="${1:?mutants dir}"
C="$D/cache-fresh-$(date +%s%N)"
mkdir -p "$C"
echo "shared mutant cache (empty at start): $C"
for m in "$D"/m[0-9][0-9]; do
  t0=$(date +%s.%N)
  ( cd "$m" && echo "ANTT_CACHE_DIR=$C" && echo "command: cd $m && ANTT_CACHE_DIR=$C $ANTT check -j 1 src" && ANTT_CACHE_DIR="$C" "$ANTT" check -j 1 src ) > "$m/check.txt" 2>&1
  rc=$?
  echo "ANTT_CHECK_RC=$rc" >> "$m/check.txt"
  echo "$(basename "$m") rc=$rc elapsed=$(echo "$(date +%s.%N) - $t0" | bc)"
done
