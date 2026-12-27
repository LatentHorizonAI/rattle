#!/bin/bash
# Scratch driver (one gate slot): check p0 (= extras/slots_census) with --no-cache; if it passes, run the
# review receipts (extras/run_review_checks.sh); if not, check p1 (alternatives) for diagnosis.
M=/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics; W=$M/extras/work
echo "start $(date -u +%FT%TZ)"
$W/batch.sh $W/p0
if tail -1 $W/p0/check.log | grep -q "rc=0$"; then
  echo "p0 passed; running run_review_checks.sh $(date -u +%FT%TZ)"
  $M/extras/run_review_checks.sh; echo "final rc=$?"
else
  echo "p0 failed; checking p1 $(date -u +%FT%TZ)"
  $W/batch.sh $W/p1
fi
echo "end $(date -u +%FT%TZ)"
