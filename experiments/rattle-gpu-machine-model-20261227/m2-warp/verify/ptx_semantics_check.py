#!/usr/bin/env python3
"""Verifier's own simulation of PTX shfl.sync (from the PTX ISA pseudocode, signed ints) and of the CUDA
reduction/scan idioms, to check that the theorem statements are true of PTX semantics, and to count where the
README's plain-English closed forms fail once b >= 32 (the AnTT statements assume b < 32)."""
import json, random
M32 = 1 << 32
def cuda_c(mode, w): return ((32 - w) << 8) | (0 if mode == 0 else 0x1f)
def ptx(mode, lane, b, c):
    bval, cval, seg = b & 31, c & 31, (c >> 8) & 31
    maxl = (lane & seg) | (cval & ~seg); minl = lane & seg
    if mode == 0: j = lane - bval; p = j >= maxl
    elif mode == 1: j = lane + bval; p = j <= maxl
    elif mode == 2: j = lane ^ bval; p = j <= maxl
    else: j = minl | (bval & ~seg); p = j <= maxl
    return (j if p else lane), p
R = {}
bad = []
# Theorem 1, 2, 3 and the closed forms over the stated domain
for k in range(6):
    w = 1 << k
    for lane in range(32):
        for b in range(32):
            for mode in range(4):
                j, p = ptx(mode, lane, b, cuda_c(mode, w))
                if not (0 <= j < 32): bad.append(("range", mode, k, lane, b))
                if mode != 2 or b < w:
                    if j // w != lane // w: bad.append(("segment", mode, k, lane, b))
            j, p = ptx(0, lane, b, cuda_c(0, w))
            if (b <= lane % w) != p or j != (lane - b if b <= lane % w else lane): bad.append(("up_closed", k, lane, b))
            j, p = ptx(1, lane, b, cuda_c(1, w))
            if (lane % w + b < w) != p or j != (lane + b if lane % w + b < w else lane): bad.append(("down_closed", k, lane, b))
            if b < w:
                j, p = ptx(2, lane, b, cuda_c(2, w))
                if not p or j != lane ^ b: bad.append(("bfly_closed", k, lane, b))
                j2, _ = ptx(2, j, b, cuda_c(2, w))
                if j2 != lane: bad.append(("bfly_involution", k, lane, b))
            j, p = ptx(3, lane, b, cuda_c(3, w))
            if not p or j != (lane // w) * w + b % w: bad.append(("idx_closed", k, lane, b))
        for b in range(64):
            j, p = ptx(2, lane, b, cuda_c(2, w))
            if j // w > lane // w: bad.append(("bfly_later_segment", k, lane, b))
R["closed_forms_and_segments_bad"] = bad[:10]; R["closed_forms_and_segments_bad_count"] = len(bad)
# README wording without b < 32: count failures for 32 <= b < 64
wb = {"up_full": 0, "down_full": 0, "bfly_full": 0, "up_closed": 0, "down_closed": 0, "idx_closed": 0}
ex = {}
for lane in range(32):
    for b in range(32, 64):
        j, p = ptx(1, lane, b, 31)
        if not ((lane + b <= 31 and j == lane + b and p) or (lane + b > 31 and j == lane and not p)): wb["down_full"] += 1; ex.setdefault("down_full", [lane, b, j, p])
        j, p = ptx(0, lane, b, 0)
        if not ((b <= lane and j == lane - b and p) or (b > lane and j == lane and not p)): wb["up_full"] += 1; ex.setdefault("up_full", [lane, b, j, p])
        j, p = ptx(2, lane, b, 31)
        if not (j == lane ^ b and p): wb["bfly_full"] += 1; ex.setdefault("bfly_full", [lane, b, j, p])
        for k in range(6):
            w = 1 << k
            j, p = ptx(3, lane, b, cuda_c(3, w))
            if not (p and j == (lane // w) * w + b % w): wb["idx_closed"] += 1
            j, p = ptx(0, lane, b, cuda_c(0, w))
            if (b <= lane % w) != p: wb["up_closed"] += 1
            j, p = ptx(1, lane, b, cuda_c(1, w))
            if (lane % w + b < w) != p: wb["down_closed"] += 1
R["wording_without_b_lt_32_failures_for_32_le_b_lt_64"] = wb; R["wording_examples"] = ex
# Reductions and scans (CUDA idioms, lockstep), random 32-bit and huge values
def run(v, w, mode, offs, gated):
    x = list(v)
    for b in offs:
        old = list(x)
        for l in range(32):
            j, p = ptx(mode, l, b, cuda_c(mode, w))
            if gated and not p: continue
            x[l] = (old[l] + old[j]) % M32
    return x
rng = random.Random(7); fails = {"xor": 0, "down_lane0": 0, "down_gated_suffix": 0, "ks_prefix": 0, "seg_xor": 0, "seg_down_leader": 0, "seg_scan": 0}
trials = 300
for t in range(trials):
    v = [rng.getrandbits(32) if t % 3 else rng.getrandbits(40) for _ in range(32)]
    S = sum(v) % M32
    if run(v, 32, 2, [16, 8, 4, 2, 1], False) != [S] * 32: fails["xor"] += 1
    if run(v, 32, 1, [16, 8, 4, 2, 1], False)[0] != S: fails["down_lane0"] += 1
    if [x % M32 for x in run(v, 32, 1, [16, 8, 4, 2, 1], True)] != [sum(v[l:]) % M32 for l in range(32)]: fails["down_gated_suffix"] += 1
    if [x % M32 for x in run(v, 32, 0, [1, 2, 4, 8, 16], True)] != [sum(v[:l + 1]) % M32 for l in range(32)]: fails["ks_prefix"] += 1
    for k in range(6):
        w = 1 << k; halves = [w >> i for i in range(1, k + 1)]; doubles = [1 << i for i in range(k)]
        segsum = [sum(v[(l // w) * w:(l // w) * w + w]) % M32 for l in range(32)]
        if [x % M32 for x in run(v, w, 2, halves, False)] != segsum: fails["seg_xor"] += 1
        d = run(v, w, 1, halves, False)
        if any(d[l] % M32 != segsum[l] for l in range(0, 32, w)): fails["seg_down_leader"] += 1
        if [x % M32 for x in run(v, w, 0, doubles, True)] != [sum(v[(l // w) * w:l + 1]) % M32 for l in range(32)]: fails["seg_scan"] += 1
R["reduction_trials"] = trials; R["reduction_failures"] = fails
print(json.dumps(R))
