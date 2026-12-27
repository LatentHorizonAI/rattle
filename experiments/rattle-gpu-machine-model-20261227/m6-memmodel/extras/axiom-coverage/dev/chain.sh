#!/bin/bash
# Waits for dev/check2.txt to finish; only if that check passed, it generates the mutants and then submits the
# remaining jobs, each as its own tools/gate.sh call: (a) fresh-cache check, dual kernel, w01 re-run, in
# sequence; (b) the combined mutant check, in parallel with (a). Nothing else runs inside a gate slot.
M=/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel; P=$M/extras/axiom-coverage
echo "chain start $(date -u +%FT%TZ)"
until grep -q '^RC=' $P/dev/check2.txt 2>/dev/null; do sleep 10; done
echo "check2 finished $(date -u +%FT%TZ): $(grep '^RC=' $P/dev/check2.txt)"
grep -q '^RC=0' $P/dev/check2.txt || { echo "check2 failed; stopping"; exit 1; }
python3 -I -B $M/extras/axiom-coverage-mutants/make_mutants.py > $M/extras/axiom-coverage-mutants/make.log 2>&1 || { echo "make_mutants failed"; exit 1; }
( bash $P/final_check.sh; echo "final_check done $(date -u +%FT%TZ)"; bash $P/w01_check.sh; echo "w01 done $(date -u +%FT%TZ)" ) > $P/dev/chain_a.log 2>&1 &
( GATE_TIMEOUT=5400 bash $M/extras/axiom-coverage-mutants/run_check.sh; echo "mutants done $(date -u +%FT%TZ)" ) > $P/dev/chain_b.log 2>&1 &
wait
echo "chain end $(date -u +%FT%TZ)"
