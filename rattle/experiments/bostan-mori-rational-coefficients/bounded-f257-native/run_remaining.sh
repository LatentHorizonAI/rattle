#!/bin/bash
set -eu
D=$(realpath "${1:-.}");BASE=$(realpath "$D/../closure-restore/restored");cd "$BASE"
printf '%s  %s\n' 31a995f7e315c61d8dee2a4fbb08c4a20ef73233ee831d7730bd2f46b606587a rattle 7687711a4d6877d1e9086934145c6e92cda9b10fcd5c7fcdbdb13c5b9ca1f985 logic.hashes |sha256sum -c
ulimit -v 4194304;ulimit -c 0
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
mapfile -t LOGIC < logic.args
for file in "$D"/release/mutant-inverse.rt "$D"/release/mutant-multiply.rt "$D"/release/mutant-projection-odd.rt "$D"/release/mutant-subtract.rt;do
 n=$(basename "$file" .rt);test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -ge 6291456
 set +e
 timeout 60s nice -n19 taskset -c "$cpu" ./rattle theorem --crate-name bostan_mod_native --threads 1 --library-crates core --checked-logic checked --logic-hashes logic.hashes "${LOGIC[@]}" --interface core.rti --contracts core.contracts --antt "Lib.antt=$D/Lib.antt" --antt "Invariants.antt=$D/Invariants.antt" --output "$D/$n.theorem" "$file" >"$D/$n.log" 2>&1
 rc=$?;set -e;echo "$n $rc";test "$rc" = 1;grep -E 'goal (returns|loop-k-smaller)' "$D/$n.log";sha256sum "$D/$n.log"
done
