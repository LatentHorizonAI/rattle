#!/bin/bash
# show goals/errors of one theory file (copied to antt/src/Lib.antt), through the shared gate
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227
M=$W/m2-warp
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
cp "$1" $M/antt/src/Lib.antt
cd $M/antt
ANTT_CACHE_DIR=$M/antt/cache $W/tools/gate.sh antt $ANTT check --allow-holes src/Lib.antt
echo "RC=$?"
