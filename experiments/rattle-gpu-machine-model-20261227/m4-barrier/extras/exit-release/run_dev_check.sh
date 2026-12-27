#!/bin/bash
# Development check of the extras project through the suite's gate (dev cache; not the receipt run).
cd /mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier/extras/exit-release || exit 2
date -u +%FT%TZ > dev_check.txt
ANTT_CACHE_DIR=$PWD/cache-dev /mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/gate.sh antt \
  /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src >> dev_check.txt 2>&1
echo "RC=$?" >> dev_check.txt
date -u +%FT%TZ >> dev_check.txt
