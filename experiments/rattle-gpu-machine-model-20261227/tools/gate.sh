#!/bin/bash
# Polite gate for cc-gpu-machine-model-20261227 compiler / AnTT runs on geth.
# usage: gate.sh KIND COMMAND [ARGS...]      KIND = compile | antt
#   compile: at most 2 of ours at once, needs >= 6 GiB MemAvailable
#   antt:    at most 3 of ours at once, needs >= 4 GiB MemAvailable
# Always: nice 19, 1 thread, 12 GiB address-space cap, hard timeout GATE_TIMEOUT (default 1800 s),
# TMPDIR inside the work dir (geth / is nearly full).
# Courtesy: waits (max 20 min) while claude-code-verify's gated.sh is waiting or running.
# Exit 75 = the gate never opened (nothing was run); otherwise the command's exit status.
set -u
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227
KIND="${1:?kind}"; shift
case "$KIND" in
  compile) SLOTS=2; NEED_KIB=$((6*1024*1024)) ;;
  antt)    SLOTS=3; NEED_KIB=$((4*1024*1024)) ;;
  *) echo "gate: unknown kind $KIND" >&2; exit 2 ;;
esac
mkdir -p "$W/locks" "$W/logs" "$W/tmp"
GLOG="$W/logs/gate.log"
TO="${GATE_TIMEOUT:-1800}"
t0=$(date +%s); slot=""
while [ -z "$slot" ]; do
  for i in $(seq 1 "$SLOTS"); do
    exec 9>"$W/locks/$KIND.$i"
    if flock -n 9; then slot=$i; break; fi
    exec 9>&-
  done
  if [ -z "$slot" ]; then
    if [ $(( $(date +%s) - t0 )) -ge 2400 ]; then echo "GATE[$KIND]: no free slot after 40 min" >&2; exit 75; fi
    sleep 4
  fi
done
y0=$(date +%s)
while :; do
  vol1_kib=$(df -k --output=avail /mnt/geth-vol1 | tail -1 | tr -d " ")
  if [ "$vol1_kib" -lt 614400 ]; then echo "GATE[$KIND]: /mnt/geth-vol1 has under 600 MiB free (${vol1_kib} KiB); refusing to start" >&2; exit 75; fi
  avail=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  yield=0
  pgrep -f 'claude-recheck-20261226/gated.sh' >/dev/null 2>&1 && yield=1
  waited=$(( $(date +%s) - y0 ))
  if [ "$avail" -ge "$NEED_KIB" ] && { [ "$yield" -eq 0 ] || [ "$waited" -ge 1200 ]; }; then break; fi
  if [ "$waited" -ge 2400 ]; then echo "GATE[$KIND]: MemAvailable stayed below need (${avail} KiB)" >&2; exit 75; fi
  sleep 5
done
echo "$(date -u +%FT%TZ) open kind=$KIND slot=$slot pid=$$ waited=$(( $(date +%s) - t0 ))s :: $*" >> "$GLOG"
( ulimit -v 12582912; export TMPDIR="$W/tmp" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1; exec nice -n 19 timeout --kill-after=30 "$TO" "$@" )
rc=$?
echo "$(date -u +%FT%TZ) close kind=$KIND slot=$slot pid=$$ rc=$rc" >> "$GLOG"
exit $rc
