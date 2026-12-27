#!/bin/bash
# check 3 (one gated antt check), then, only if it passed, the same continuation as chain.sh.
M=/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel; P=$M/extras/axiom-coverage
cd $P && ANTT_CACHE_DIR=$PWD/dev/cache-dev /mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/gate.sh antt /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src > dev/check3.txt 2>&1; echo RC=$? >> dev/check3.txt
echo "check3 finished $(date -u +%FT%TZ): $(grep '^RC=' $P/dev/check3.txt)"
grep -q '^RC=0' $P/dev/check3.txt || { echo "check3 failed; stopping"; exit 1; }
python3 -I -B $M/extras/axiom-coverage-mutants/make_mutants.py > $M/extras/axiom-coverage-mutants/make.log 2>&1 || { echo "make_mutants failed"; exit 1; }
( bash $P/final_check.sh; echo "final_check done $(date -u +%FT%TZ)"; bash $P/w01_check.sh; echo "w01 done $(date -u +%FT%TZ)" ) > $P/dev/chain_a.log 2>&1 &
( GATE_TIMEOUT=5400 bash $M/extras/axiom-coverage-mutants/run_check.sh; echo "mutants done $(date -u +%FT%TZ)" ) > $P/dev/chain_b.log 2>&1 &
wait
echo "chain end $(date -u +%FT%TZ)"
