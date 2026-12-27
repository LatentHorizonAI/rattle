#!/bin/bash
# Receipt runs for the M4 review additions (2026-12-27). Each step goes through the suite's gate.
#  1. fresh-cache AnTT check of extras/exit-release           -> receipts/v2/exit_release_check.txt
#  2. antt-core --kernel both over that cache                 -> receipts/v2/exit_release_dual_kernel.txt
#  3. the statement mutants and the refutation project, run one after the other inside ONE gate slot
#                                                             -> receipts/v2/extras_mutants.json, refutations_check.txt
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227
M=$W/m4-barrier
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
R=$M/receipts/v2
log=$M/extras/run_receipts.log
echo "start $(date -u +%FT%TZ)" >> $log
cd $M/extras/exit-release || exit 2
C=$PWD/cache-fresh-$(date +%s%N)
mkdir -p "$C"
{ echo "# cd $PWD && ANTT_CACHE_DIR=$C $W/tools/gate.sh antt $ANTT check -j 1 src"
  echo "# theory copy: $(sha256sum src/GpuBarrier.antt)"
  echo "# frozen theory: $(sha256sum $M/GpuBarrier.antt)"
  echo "# lemmas: $(sha256sum src/ExitRelease.antt)"
  echo "# started $(date -u +%FT%TZ)"
  echo "ANTT_CACHE_DIR=$C"
  ANTT_CACHE_DIR="$C" $W/tools/gate.sh antt $ANTT check -j 1 src 2>&1
  rc=$?; echo "ANTT_CHECK_RC=$rc"; echo "# finished $(date -u +%FT%TZ)"; } > $R/exit_release_check.txt
rc=$(grep -o 'ANTT_CHECK_RC=[0-9]*' $R/exit_release_check.txt | cut -d= -f2)
echo "check rc=$rc $(date -u +%FT%TZ)" >> $log
if [ "$rc" = "0" ]; then
  { echo "# $W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes $C"
    echo "# started $(date -u +%FT%TZ)"
    $W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes "$C" 2>&1
    drc=$?; echo "ANTT_CORE_DUAL_RC=$drc"; echo "# finished $(date -u +%FT%TZ)"; } > $R/exit_release_dual_kernel.txt
  echo "dual rc=$(grep -o 'ANTT_CORE_DUAL_RC=[0-9]*' $R/exit_release_dual_kernel.txt) $(date -u +%FT%TZ)" >> $log
fi
cd $M/extras/exit-release-mutants || exit 2
$W/tools/gate.sh antt bash $M/extras/run_mutants_and_refutations.sh >> $log 2>&1
echo "mutants+refutations rc=$? $(date -u +%FT%TZ)" >> $log
echo "end $(date -u +%FT%TZ)" >> $log
