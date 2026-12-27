#!/bin/bash
# One gated antt check of the combined mutant project (check/), cache off, then the receipt.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m6-memmodel; Q=$M/extras/axiom-coverage-mutants; R=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
cd $Q/check || exit 2
echo "command: GATE_TIMEOUT=${GATE_TIMEOUT:-1800} $W/tools/gate.sh antt $ANTT check -j 1 --no-cache src" > $R/extras_mutants_check.txt
$W/tools/gate.sh antt $ANTT check -j 1 --no-cache src >> $R/extras_mutants_check.txt 2>&1
echo "ANTT_CHECK_RC=$?" >> $R/extras_mutants_check.txt
python3 -I -B $Q/parse_mutants.py $R/extras_mutants_check.txt $R/extras_mutants.json
