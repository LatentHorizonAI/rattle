#!/bin/bash
set -eu
D=$(realpath "${1:-.}");BASE=$(realpath "$D/../closure-restore/restored");cd "$BASE"
ulimit -v 4194304;ulimit -c 0
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
mapfile -t LOGIC < logic.args
for file in "$D"/release/mutant-*.rt;do
 n=$(basename "$file" .rt);test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -ge 6291456
 set +e
 timeout 60s nice -n19 taskset -c "$cpu" ./rattle theorem --crate-name fixed2_direct --threads 1 --library-crates core --checked-logic checked --logic-hashes logic.hashes "${LOGIC[@]}" --interface core.rti --contracts core.contracts --antt "Lib.antt=$D/Lib.antt" --output "$D/$n.theorem" "$file" >"$D/$n.log" 2>&1
 rc=$?;set -e;echo "$n $rc";test "$rc" = 1;grep -E 'goal (returns|requires)' "$D/$n.log";sha256sum "$D/$n.log"
done
