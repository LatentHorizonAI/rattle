#!/bin/bash
# Scratch: check several AnTT project dirs in one gated job (antt check -j 1 --no-cache src), one log per dir.
ANTT=/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt
for d in "$@"; do
  ( cd "$d" && "$ANTT" check -j 1 --no-cache src ) > "$d/check.log" 2>&1
  echo "$d rc=$?" >> "$d/check.log"
  echo "$d rc=$(tail -1 "$d/check.log")"
done
