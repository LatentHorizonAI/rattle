#!/bin/bash
# Portable one-slot local reproduction guard; not previously executed evidence.
set -eu
W="$(cd "$(dirname "$0")/.." && pwd)"
KIND="$1"; shift
case "$KIND" in compile) NEED=6291456;; antt) NEED=4194304;; *) exit 2;; esac
mkdir -p "$W/locks" "$W/tmp"
exec 9>"$W/locks/one"
flock -n 9 || exit 75
[ "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge "$NEED" ] || exit 75
[ "$(df -k --output=avail "$W" | tail -1 | tr -d ' ')" -ge 614400 ] || exit 75
ulimit -v 12582912
export TMPDIR="$W/tmp" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
exec nice -n 19 timeout --kill-after=30 "${GATE_TIMEOUT:-1800}" "$@"
