#!/bin/bash
# Receipts for extras/corollaries: antt check in a brand-new cache through the gate, then antt-core with both
# kernels over that cache through the gate, then the sha256 of the theory copy against the frozen theory.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m2-warp; P=$M/extras/corollaries; R=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
mkdir -p "$R"
{ sha256sum "$M/GpuWarp.antt" "$P/src/GpuWarp.antt"; cmp "$M/GpuWarp.antt" "$P/src/GpuWarp.antt" && echo "BYTE_IDENTICAL: extras/corollaries/src/GpuWarp.antt is a byte copy of the frozen GpuWarp.antt"; } > "$R/extras_theory_sha256.txt" 2>&1
C="$P/cache-fresh-$(date +%s%N)"
mkdir -p "$C"
{ echo "ANTT_CACHE_DIR=$C"; echo "command: cd $P && ANTT_CACHE_DIR=$C $W/tools/gate.sh antt $ANTT check -j 1 src"; \
  cd "$P" && ANTT_CACHE_DIR="$C" "$W/tools/gate.sh" antt "$ANTT" check -j 1 src; echo "ANTT_CHECK_RC=$?"; } > "$R/extras_check.txt" 2>&1
if grep -q '^ANTT_CHECK_RC=0$' "$R/extras_check.txt"; then
  { cat "$R/extras_check.txt"; echo "command: $W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes $C"; \
    "$W/tools/gate.sh" antt "$CORE" --kernel both --allow-native-ext nat --hashes "$C"; echo "ANTT_CORE_DUAL_RC=$?"; } > "$R/extras_dual_kernel.txt" 2>&1
fi
tail -3 "$R/extras_check.txt"; tail -6 "$R/extras_dual_kernel.txt" 2>/dev/null
