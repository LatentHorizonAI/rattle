#!/bin/bash
# Final receipts of extras/axiom-coverage (agent cc-opus55-gpu-mm-f6): a fresh-cache antt check and then the
# dual-kernel recheck, each through tools/gate.sh exactly as the review task gives them, plus the sha256 of
# the copied theory against the frozen one. Writes only into receipts/v2/ and a new cache directory.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m6-memmodel; P=$M/extras/axiom-coverage; R=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
C=$P/cache-fresh-$(date +%s%N)
mkdir -p "$C" "$R"
{ echo "theory (frozen):  $(sha256sum $M/GpuMemoryModel.antt)"; echo "theory (copy):    $(sha256sum $P/src/GpuMemoryModel.antt)";
  a=$(sha256sum < $M/GpuMemoryModel.antt); b=$(sha256sum < $P/src/GpuMemoryModel.antt); [ "$a" = "$b" ] && echo "EQUAL" || echo "DIFFERENT";
  for f in Lib.antt AxiomCoverage.antt ScplSubsumed.antt; do echo "src/$f: $(sha256sum < $P/src/$f)"; done; } > $R/extras_theory_sha256.txt
cd $P || exit 2
{ echo "cwd=$P"; echo "ANTT_CACHE_DIR=$C"; echo "command: ANTT_CACHE_DIR=$C $W/tools/gate.sh antt $ANTT check -j 1 src"; } > $R/extras_check.txt
ANTT_CACHE_DIR="$C" $W/tools/gate.sh antt $ANTT check -j 1 src >> $R/extras_check.txt 2>&1
rc=$?; echo "ANTT_CHECK_RC=$rc" >> $R/extras_check.txt
if [ $rc -eq 0 ]; then
  echo "command: $W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes $C" > $R/extras_dual_kernel.txt
  $W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes "$C" >> $R/extras_dual_kernel.txt 2>&1
  echo "ANTT_CORE_DUAL_RC=$?" >> $R/extras_dual_kernel.txt
fi
