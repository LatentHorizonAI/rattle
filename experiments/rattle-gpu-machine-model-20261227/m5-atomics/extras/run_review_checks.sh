#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Review checks of m5-atomics/extras, run inside ONE slot of the suite's gate (one wait at the shared gate):
#   /mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/gate.sh antt /mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics/extras/run_review_checks.sh
# 0. the copied theory must be byte-identical to the frozen GpuAtomics.antt
# 1. fresh-cache check:  cd extras/slots_census && ANTT_CACHE_DIR=<new dir> antt check -j 1 src
# 2. dual kernel:        antt-core --kernel both --allow-native-ext nat --hashes <that dir>
# 3. mutants:            python3 -I extras/slots_census-mutants/mutants_extras.py --make --run   (antt check -j 1 --no-cache src each)
# Steps 1 and 2 are the commands of the review task; the gate (nice 19, 1 thread, 12 GiB cap) wraps this whole script.
set -u
M=/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics
P=$M/extras/slots_census
R=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
mkdir -p "$R"
a=$(sha256sum "$M/GpuAtomics.antt" | cut -d' ' -f1); b=$(sha256sum "$P/src/GpuAtomics.antt" | cut -d' ' -f1)
{ echo "frozen  $a  m5-atomics/GpuAtomics.antt"; echo "copy    $b  m5-atomics/extras/slots_census/src/GpuAtomics.antt"
  if [ "$a" = "$b" ]; then echo "IDENTICAL"; else echo "DIFFERENT"; fi; date -u +%FT%TZ; } > "$R/theory_copy_sha256.txt"
[ "$a" = "$b" ] || exit 3
C="$P/cache-fresh-$(date +%s%N)"; mkdir -p "$C"
{ echo "command: cd $P && ANTT_CACHE_DIR=$C $ANTT check -j 1 src"; echo "(run inside tools/gate.sh antt extras/run_review_checks.sh; started $(date -u +%FT%TZ))"
  echo "ANTT_CACHE_DIR=$C"
  ( cd "$P" && ANTT_CACHE_DIR="$C" "$ANTT" check -j 1 src ); echo "ANTT_CHECK_RC=$?"; } > "$R/extras_check.txt" 2>&1
grep -q "^ANTT_CHECK_RC=0$" "$R/extras_check.txt" || { echo "check failed: see $R/extras_check.txt"; exit 1; }
{ echo "command: $CORE --kernel both --allow-native-ext nat --hashes $C"; echo "(run inside tools/gate.sh antt extras/run_review_checks.sh; started $(date -u +%FT%TZ))"
  "$CORE" --kernel both --allow-native-ext nat --hashes "$C"; echo "ANTT_CORE_DUAL_RC=$?"; } > "$R/extras_dual_kernel.txt" 2>&1
grep -q "^ANTT_CORE_DUAL_RC=0$" "$R/extras_dual_kernel.txt" || { echo "dual kernel failed: see $R/extras_dual_kernel.txt"; exit 2; }
( cd "$M/extras/slots_census-mutants" && python3 -I mutants_extras.py --make --run ) > "$R/extras_mutants_run.txt" 2>&1
mrc=$?; echo "MUTANTS_RC=$mrc" >> "$R/extras_mutants_run.txt"
echo "done: check ok, dual ok, mutants rc=$mrc"
exit $mrc
