#!/bin/bash
# Run inside ONE gate slot:  gate.sh antt bash run_extras_all_in_one_slot.sh
# (the gate gives nice 19, one thread, a 12 GiB cap and a timeout; one slot instead of three keeps the queue short)
#  1. sha256 of the theory copy against the frozen theory;
#  2. antt check -j 1 src of extras/corollaries in a brand-new cache;
#  3. antt-core --kernel both --allow-native-ext nat --hashes over that same cache;
#  4. the corollaries' mutants (run_extras_mutants.sh: one after another, in one cache that is empty at its start).
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m2-warp; P=$M/extras/corollaries; R=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
mkdir -p "$R"
echo "start $(date -u +%FT%TZ)"
{ sha256sum "$M/GpuWarp.antt" "$P/src/GpuWarp.antt"; cmp "$M/GpuWarp.antt" "$P/src/GpuWarp.antt" && echo "BYTE_IDENTICAL: extras/corollaries/src/GpuWarp.antt is a byte copy of the frozen GpuWarp.antt"; } > "$R/extras_theory_sha256.txt" 2>&1
C="$P/cache-fresh-$(date +%s%N)"
mkdir -p "$C"
{ echo "ANTT_CACHE_DIR=$C"; echo "command (inside one gate slot, $W/tools/gate.sh antt bash $M/extras/tools/run_extras_all_in_one_slot.sh): cd $P && ANTT_CACHE_DIR=$C $ANTT check -j 1 src"; \
  cd "$P" && ANTT_CACHE_DIR="$C" "$ANTT" check -j 1 src; echo "ANTT_CHECK_RC=$?"; } > "$R/extras_check.txt" 2>&1
echo "check done $(date -u +%FT%TZ): $(tail -1 "$R/extras_check.txt")"
if grep -q '^ANTT_CHECK_RC=0$' "$R/extras_check.txt"; then
  { cat "$R/extras_check.txt"; echo "command (same gate slot): $CORE --kernel both --allow-native-ext nat --hashes $C"; \
    "$CORE" --kernel both --allow-native-ext nat --hashes "$C"; echo "ANTT_CORE_DUAL_RC=$?"; } > "$R/extras_dual_kernel.txt" 2>&1
  echo "dual done $(date -u +%FT%TZ): $(tail -1 "$R/extras_dual_kernel.txt")"
fi
bash "$M/extras/tools/run_extras_mutants.sh" "$M/extras/corollaries-mutants" > "$M/extras/corollaries-mutants/run.log" 2>&1
echo "mutants done $(date -u +%FT%TZ): $(grep -c 'rc=1 ' "$M/extras/corollaries-mutants/run.log") of $(grep -c 'rc=' "$M/extras/corollaries-mutants/run.log") with rc=1"
