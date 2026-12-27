#!/bin/bash
# Re-assemble README.md once the queued review mutant m17 has run (its gate job writes run_m17.log).
M=/mnt/geth-vol1/cc-gpu-machine-model-20261227/m3-simt
L=$M/extras/review-mutants/run_m17.log
for i in $(seq 1 480); do
  if grep -q '"total"' "$L" 2>/dev/null || grep -q 'GATE\[' "$L" 2>/dev/null; then break; fi
  sleep 10
done
cd $M && python3 extras/_work/readme/assemble.py > $M/extras/_work/readme/assemble_after_m17.log 2>&1
echo "exit=$?" >> $M/extras/_work/readme/assemble_after_m17.log
