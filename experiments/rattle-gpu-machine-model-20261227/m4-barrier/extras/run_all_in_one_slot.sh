#!/bin/bash
# Runs INSIDE one slot of the suite's gate (started as: tools/gate.sh antt bash extras/run_all_in_one_slot.sh), so
# the receipt steps below share one wait for the gate instead of four (the gate was yielding to another project's
# job for up to 20 minutes per call). Same binaries, arguments and cache directories as the separate commands.
#  1. fresh-cache AnTT check of extras/exit-release        -> receipts/v2/exit_release_check.txt
#  2. antt-core --kernel both --allow-native-ext nat over that cache -> receipts/v2/exit_release_dual_kernel.txt
#  3. the statement mutants (make_and_run.py run)          -> receipts/v2/extras_mutants.json
#  4. fresh-cache AnTT check of the refutation project     -> receipts/v2/refutations_check.txt
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227
M=$W/m4-barrier
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
R=$M/receipts/v2
log=$M/extras/run_all.log
echo "slot opened $(date -u +%FT%TZ)" >> $log
cd $M/extras/exit-release || exit 2
C=$PWD/cache-fresh-$(date +%s%N); mkdir -p "$C"
{ echo "# command: cd $PWD && ANTT_CACHE_DIR=$C $ANTT check -j 1 src   (inside one gate slot, see extras/run_all_in_one_slot.sh)"
  echo "# theory copy:   $(sha256sum src/GpuBarrier.antt)"
  echo "# frozen theory: $(sha256sum $M/GpuBarrier.antt)"
  echo "# lemmas:        $(sha256sum src/ExitRelease.antt)"
  echo "# project file:  $(sha256sum antt-project.json)"
  echo "# started $(date -u +%FT%TZ)"
  echo "ANTT_CACHE_DIR=$C"
  ANTT_CACHE_DIR="$C" $ANTT check -j 1 src 2>&1
  echo "ANTT_CHECK_RC=$?"; echo "# finished $(date -u +%FT%TZ)"; } > $R/exit_release_check.txt
rc=$(grep -o 'ANTT_CHECK_RC=[0-9]*' $R/exit_release_check.txt | cut -d= -f2)
echo "check rc=$rc $(date -u +%FT%TZ)" >> $log
[ "$rc" = "0" ] || exit 1
{ echo "# command: $CORE --kernel both --allow-native-ext nat --hashes $C   (same gate slot)"
  echo "# started $(date -u +%FT%TZ)"
  $CORE --kernel both --allow-native-ext nat --hashes "$C" 2>&1
  echo "ANTT_CORE_DUAL_RC=$?"; echo "# finished $(date -u +%FT%TZ)"; } > $R/exit_release_dual_kernel.txt
echo "dual $(grep -o 'ANTT_CORE_DUAL_RC=[0-9]*' $R/exit_release_dual_kernel.txt) $(date -u +%FT%TZ)" >> $log
bash $M/extras/run_mutants_and_refutations.sh >> $log 2>&1
echo "refutations $(grep -o 'ANTT_CHECK_RC=[0-9]*' $R/refutations_check.txt) $(date -u +%FT%TZ)" >> $log
echo "slot closed $(date -u +%FT%TZ)" >> $log
