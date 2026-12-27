#!/bin/bash
# Standalone AnTT check of one self-contained theory file (fast loop, and the dual-kernel recheck).
# usage: antt_check.sh [--allow-holes] [--dual] [--fresh] PROJECT_DIR THEORY.antt
#   The theory file must import only Prim.*, std.*, native.* (never RattleGenerated.Prelude), so the
#   same text also checks inside the Rattle crate as a --spec module. It is copied to PROJECT_DIR/src/Lib.antt.
#   --fresh uses a brand-new cache directory (nothing is deleted: SG forbids raw rm outside /tmp);
#   --dual then runs antt-core --kernel both over that cache.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
CORE=/mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core
LIB=/mnt/geth-vol1/gram-upgrade.4WrPYF/checker/antt/lib
holes=""; dual=0; fresh=0
while [ $# -gt 0 ]; do case "$1" in --allow-holes) holes="--allow-holes"; shift;; --dual) dual=1; shift;; --fresh) fresh=1; shift;; *) break;; esac; done
P="${1:?project dir}"; T="${2:?theory file}"
mkdir -p "$P/src"
case "$(readlink -f "$P")" in "$W"/*) ;; *) echo "antt_check: project dir must be inside $W" >&2; exit 2;; esac
C="$P/cache"
if [ "$fresh" -eq 1 ]; then C="$P/cache-fresh-$(date +%s%N)"; fi
mkdir -p "$C"
printf '{"name": "gpumodel", "mounts": {"std": "%s", "native": "%s/native", "reals": "%s/reals"}, "native-extensions": ["nat"]}\n' "$LIB" "$LIB" "$LIB" > "$P/antt-project.json"
cp "$T" "$P/src/Lib.antt"
cd "$P" || exit 2
echo "ANTT_CACHE_DIR=$C"
ANTT_CACHE_DIR="$C" "$W/tools/gate.sh" antt "$ANTT" check -j 1 $holes src
rc=$?
echo "ANTT_CHECK_RC=$rc"
if [ "$rc" -eq 0 ] && [ "$dual" -eq 1 ]; then
  "$W/tools/gate.sh" antt "$CORE" --kernel both --allow-native-ext nat --hashes "$C"
  drc=$?; echo "ANTT_CORE_DUAL_RC=$drc"; exit $drc
fi
exit $rc
