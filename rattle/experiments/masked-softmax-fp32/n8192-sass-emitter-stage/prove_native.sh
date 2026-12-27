#!/bin/bash
set -eu
D="$(cd "$(dirname "$0")";pwd)"
cd "${RATTLE_CLOSURE_DIR:?}"
ulimit -v 4194304
ulimit -c 0
for x in 1 2 3; do test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -ge 6291456; ! pgrep -x rattle >/dev/null; sleep 1; done
cpu=$(python -c 'import os;print(min(os.sched_getaffinity(0)))')
mapfile -t LOGIC < logic.args
common=(--threads 1 --crate-name n8192_sass_fields --library-crates core --checked-logic checked --logic-hashes logic.hashes "${LOGIC[@]}")
run(){ timeout 60s nice -n19 taskset -c "$cpu" ./rattle "$@"; }
spec="${1:-$D/sass_fields.rt}"
out="${2:-$D}"
run theorem "${common[@]}" --interface core.rti --contracts core.contracts --antt Lib.antt="$D/Lib.antt" --output "$out/main.theorem" "$spec"
run typing "${common[@]}" --interface core.rti --contracts core.contracts --output "$out/main.typing" "$out/main.theorem"
run bodies --threads 1 --crate-name core --library-crates core --output "$out/core.rtb" core.rt
run object --threads 1 --crate-name core --library-crates core --output "$out/core.rto" "$out/core.rtb"
run bodies --threads 1 --crate-name n8192_sass_fields --library-crates core --interface core.rti --codegen-interface core.rtc --output "$out/guard.rtb" "$spec"
run object --threads 1 --crate-name n8192_sass_fields --library-crates core --output "$out/guard.rto" "$out/guard.rtb"
run imports --crate-name n8192_sass_fields --output "$out/imports.o" "$out/core.rto" "$out/guard.rto"
cc "$out/imports.o" -o "$out/image"
run verdict "${common[@]}" --axiom n8192_sass_fields::getchar --axiom n8192_sass_fields::putchar --image "$out/image" --output "$out/main.elf" core.theorem "$out/main.theorem"

