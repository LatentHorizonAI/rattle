#!/bin/bash
# Re-run of the verifier's w01 theory (verify/mutants/w01/GpuMemoryModel.antt: Coherence replaced by a duplicate
# of Causality-fr in AxiomsM and in the checker) against the UNCHANGED extras modules. Project:
# extras/axiom-coverage-w01/ (new). One gated antt check, cache off; it must be REJECTED.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m6-memmodel; P=$M/extras/axiom-coverage; Q=$M/extras/axiom-coverage-w01; R=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
[ -e $Q ] && { echo "$Q exists; refusing to overwrite"; exit 2; }
mkdir -p $Q/src $R
cp $P/antt-project.json $Q/antt-project.json
cp $M/verify/mutants/w01/GpuMemoryModel.antt $Q/src/GpuMemoryModel.antt
for f in Lib.antt AxiomCoverage.antt ScplSubsumed.antt; do cp $P/src/$f $Q/src/$f; done
cd $Q || exit 2
{ echo "cwd=$Q"; for f in GpuMemoryModel.antt Lib.antt AxiomCoverage.antt ScplSubsumed.antt; do echo "src/$f: $(sha256sum < $Q/src/$f)"; done;
  echo "verify/mutants/w01/GpuMemoryModel.antt: $(sha256sum < $M/verify/mutants/w01/GpuMemoryModel.antt)";
  echo "command: $W/tools/gate.sh antt $ANTT check -j 1 --no-cache src"; } > $R/w01_extras_check.txt
$W/tools/gate.sh antt $ANTT check -j 1 --no-cache src >> $R/w01_extras_check.txt 2>&1
echo "ANTT_CHECK_RC=$?" >> $R/w01_extras_check.txt
