#!/bin/bash
# Runs INSIDE one gate slot (called by run_receipts.sh through tools/gate.sh): the statement mutants, then the
# refutation project with a fresh cache.
set -u
M=/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
cd $M/extras/exit-release-mutants && python3 -I make_and_run.py run
cd $M/extras/exit-release-refutations || exit 2
C=$PWD/cache-fresh-$(date +%s%N); mkdir -p "$C"
{ echo "# cd $PWD && ANTT_CACHE_DIR=$C $ANTT check -j 1 src   (inside the gate slot of run_receipts.sh)"
  echo "# theory copy: $(sha256sum src/GpuBarrier.antt)"
  echo "# lemmas copy: $(sha256sum src/ExitRelease.antt)"
  echo "# refutations: $(sha256sum src/Refutations.antt)"
  echo "ANTT_CACHE_DIR=$C"
  ANTT_CACHE_DIR="$C" $ANTT check -j 1 src 2>&1; echo "ANTT_CHECK_RC=$?"; } > $M/receipts/v2/refutations_check.txt
