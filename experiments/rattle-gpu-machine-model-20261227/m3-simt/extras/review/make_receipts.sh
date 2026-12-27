#!/bin/bash
# Receipts for extras/review (module M3 review lemmas): theory byte-identity, a fresh-cache check,
# then the independent antt-core with both kernels over that cache. Writes only receipts/v2/.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m3-simt; P=$M/extras/review; V=$M/receipts/v2
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
mkdir -p "$V"
{
  echo "frozen theory and its byte copy in extras/review (must be equal):"
  sha256sum "$M/GpuSimt.antt" "$P/src/GpuSimt.antt"
  a=$(sha256sum < "$M/GpuSimt.antt"); b=$(sha256sum < "$P/src/GpuSimt.antt")
  if [ "$a" = "$b" ] && cmp -s "$M/GpuSimt.antt" "$P/src/GpuSimt.antt"; then echo "THEORY_COPY_IDENTICAL=yes"; else echo "THEORY_COPY_IDENTICAL=NO"; fi
  echo "review files:"
  sha256sum "$P/antt-project.json" "$P/src/Lib.antt" "$P/src/SimtReview.antt"
} > "$V/review_theory_sha256.txt"
C="$P/cache-fresh-$(date +%s%N)"; mkdir -p "$C"
{
  echo "date: $(date -u +%FT%TZ)"
  echo "command: cd $P && ANTT_CACHE_DIR=$C $W/tools/gate.sh antt $ANTT check -j 1 src"
  echo "ANTT_CACHE_DIR=$C"
  cd "$P" && ANTT_CACHE_DIR="$C" "$W/tools/gate.sh" antt "$ANTT" check -j 1 src 2>&1
  echo "ANTT_CHECK_RC=$?"
} > "$V/review_check.txt"
if grep -q '^ANTT_CHECK_RC=0$' "$V/review_check.txt"; then
  {
    echo "date: $(date -u +%FT%TZ)"
    echo "command: $W/tools/gate.sh antt $CORE --kernel both --allow-native-ext nat --hashes $C"
    "$W/tools/gate.sh" antt "$CORE" --kernel both --allow-native-ext nat --hashes "$C" 2>&1
    echo "ANTT_CORE_DUAL_RC=$?"
  } > "$V/review_dual_kernel.txt"
fi
echo done
