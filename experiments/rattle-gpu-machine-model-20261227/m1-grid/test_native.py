#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Native test of the proved oracle runs/final/gpu_mm_grid_proved.so (module M1, execution hierarchy).

Run with:  python3 -I test_native.py [LIBRARY] [--random N] [--seed S] [--out receipts/native_test.json]

Every C-ABI export is compared with an INDEPENDENT Python reference written from the
CUDA C++ Programming Guide ("Thread Hierarchy", "SIMT Architecture", "Technical
Specifications per Compute Capability" for 7.5) and the PTX ISA special registers, not
translated from the Rattle code or the AnTT theory:
  * a thread's ID in a block of size (Dx, Dy, Dz) is x + y*Dx + z*Dx*Dy, i.e. its position in
    the x-fastest enumeration of the block (checked both ways: formula and enumeration);
  * a block is partitioned into warps of 32 threads of consecutive increasing thread IDs,
    the first warp containing thread 0 (checked by chunking the list of thread IDs);
  * the launch lane mask has bit l set iff the thread 32*w + l exists (built bit by bit);
  * a grid-stride loop for (k = g; k < n; k += P) is simulated thread by thread;
  * sm_75 limits: 1024 threads per block, block dims <= (1024, 1024, 64),
    grid dims <= (2^31 - 1, 65535, 65535).
Sentinels: 0xFFFFFFFFFFFFFFFF for u64 results, 0xFFFFFFFF for u32 results, on the input
ranges that each contract documents (see README.md).

Part 1 is exhaustive over every dimension 0..6 on each axis and every coordinate 0..7 (so
every in-range coordinate and the first out-of-range ones), plus exhaustive warp, lane-mask,
grid-stride and global-id sweeps over small domains. Part 2 is N (default 10^6) random cases
per export group, drawn half from edge values near the u32 / u64 limits and half uniformly.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
M64 = (1 << 64) - 1
M32 = (1 << 32) - 1
U32, U64 = ctypes.c_uint32, ctypes.c_uint64

SIGS = {
    "gpu_mm_grid_thread_linear": ([U32] * 6, U64),
    "gpu_mm_grid_cta_linear": ([U32] * 6, U64),
    "gpu_mm_grid_thread_x": ([U64, U32, U32, U32], U32),
    "gpu_mm_grid_thread_y": ([U64, U32, U32, U32], U32),
    "gpu_mm_grid_thread_z": ([U64, U32, U32, U32], U32),
    "gpu_mm_grid_global_id": ([U64, U64, U64], U64),
    "gpu_mm_grid_warp": ([U64], U64),
    "gpu_mm_grid_lane": ([U64], U32),
    "gpu_mm_grid_warps_per_cta": ([U64], U64),
    "gpu_mm_grid_active_lanes": ([U64, U64], U32),
    "gpu_mm_grid_lane_mask": ([U64, U64], U32),
    "gpu_mm_grid_stride_owner": ([U64, U64], U64),
    "gpu_mm_grid_stride_iter": ([U64, U64], U64),
    "gpu_mm_grid_stride_trips": ([U64, U64, U64], U64),
    "gpu_mm_grid_sm75_block_ok": ([U32] * 3, U32),
    "gpu_mm_grid_sm75_grid_ok": ([U32] * 3, U32),
}


# ----------------------------------------------------------------------------- references
def ref_linear(x, y, z, Dx, Dy, Dz):
    """Programming Guide: thread (x, y, z) of a (Dx, Dy, Dz) block has ID x + y Dx + z Dx Dy.
    Contract range: coordinates in range and Dx*Dy*Dz <= 2^64 - 1, else the u64 sentinel."""
    if not (x < Dx and y < Dy and z < Dz):
        return M64
    if Dx * Dy * Dz > M64:
        return M64
    return x + y * Dx + z * Dx * Dy


def ref_coords(t, Dx, Dy, Dz):
    """Inverse of the ID formula, solved coordinate by coordinate from the top (z first)."""
    if not t < Dx * Dy * Dz:
        return (M32, M32, M32)
    plane = Dx * Dy
    z = t // plane
    rest = t - z * plane
    y = rest // Dx
    x = rest - y * Dx
    return (x, y, z)


def ref_global_id(c, t, T):
    """blockIdx-linear * threads-per-block + threadIdx-linear; valid iff t < T and g <= 2^64 - 2."""
    if not t < T:
        return M64
    g = c * T + t
    return g if g <= M64 - 1 else M64


def ref_warp(t):
    return t >> 5          # warp size 32 = 2^5


def ref_lane(t):
    return t & 31


def ref_warps_per_cta(T):
    return -(-T // 32)     # ceiling division


def ref_active(T, w):
    lo = 32 * w
    hi = min(T, lo + 32)
    return max(0, hi - lo)


def ref_mask(T, w):
    m = 0
    for l in range(32):
        if 32 * w + l < T:
            m |= 1 << l
    return m


def ref_stride(k, P):
    if P == 0 or k == M64:
        return (M64, M64)
    j, g = divmod(k, P)
    return (g, j)


def ref_trips(n, p, g):
    """Number of iterations of for (k = g; k < n; k += p); valid iff p >= 1 and n <= 2^64 - 2."""
    if p == 0 or n == M64:
        return M64
    return 0 if g >= n else (n - g - 1) // p + 1


def ref_sm75_block(x, y, z):
    return 1 if (1 <= x <= 1024 and 1 <= y <= 1024 and 1 <= z <= 64 and x * y * z <= 1024) else 0


def ref_sm75_grid(x, y, z):
    return 1 if (1 <= x <= 2147483647 and 1 <= y <= 65535 and 1 <= z <= 65535) else 0


# ----------------------------------------------------------------------------- harness
class Tally:
    def __init__(self):
        self.cases = {}
        self.mismatch = {}
        self.examples = {}

    def check(self, name, args, got, want):
        self.cases[name] = self.cases.get(name, 0) + 1
        if got != want:
            self.mismatch[name] = self.mismatch.get(name, 0) + 1
            ex = self.examples.setdefault(name, [])
            if len(ex) < 5:
                ex.append({"args": list(args), "got": got, "want": want})


def load(path):
    lib = ctypes.CDLL(path)
    fns = {}
    for name, (argt, rest) in SIGS.items():
        f = getattr(lib, name)
        f.argtypes = argt
        f.restype = rest
        fns[name] = f
    return fns


def part1_exhaustive(F, tally):
    tl, cl = F["gpu_mm_grid_thread_linear"], F["gpu_mm_grid_cta_linear"]
    fx, fy, fz = F["gpu_mm_grid_thread_x"], F["gpu_mm_grid_thread_y"], F["gpu_mm_grid_thread_z"]
    # every dimension 0..6 on each axis, every coordinate 0..7
    for Dx in range(7):
        for Dy in range(7):
            for Dz in range(7):
                order = [(x, y, z) for z in range(Dz) for y in range(Dy) for x in range(Dx)]
                pos = {c: i for i, c in enumerate(order)}
                for x in range(8):
                    for y in range(8):
                        for z in range(8):
                            want = pos.get((x, y, z), M64)
                            if want != ref_linear(x, y, z, Dx, Dy, Dz):
                                raise SystemExit("reference self-check failed (enumeration vs formula)")
                            a = (x, y, z, Dx, Dy, Dz)
                            tally.check("gpu_mm_grid_thread_linear", a, tl(*a), want)
                            tally.check("gpu_mm_grid_cta_linear", a, cl(*a), want)
                for t in range(len(order) + 4):
                    want = order[t] if t < len(order) else (M32, M32, M32)
                    a = (t, Dx, Dy, Dz)
                    tally.check("gpu_mm_grid_thread_x", a, fx(*a), want[0])
                    tally.check("gpu_mm_grid_thread_y", a, fy(*a), want[1])
                    tally.check("gpu_mm_grid_thread_z", a, fz(*a), want[2])
    # warps: every CTA size 0..2100 (all sm_75 block sizes and beyond), chunked into warps of 32
    fw, fl, fwp = F["gpu_mm_grid_warp"], F["gpu_mm_grid_lane"], F["gpu_mm_grid_warps_per_cta"]
    fa, fm = F["gpu_mm_grid_active_lanes"], F["gpu_mm_grid_lane_mask"]
    for T in range(0, 2101):
        ids = list(range(T))
        warps = [ids[i:i + 32] for i in range(0, T, 32)]
        tally.check("gpu_mm_grid_warps_per_cta", (T,), fwp(T), len(warps))
        for w in range(len(warps) + 3):
            members = warps[w] if w < len(warps) else []
            mask = 0
            for t in members:
                mask |= 1 << (t - 32 * w)
            tally.check("gpu_mm_grid_active_lanes", (T, w), fa(T, w), len(members))
            tally.check("gpu_mm_grid_lane_mask", (T, w), fm(T, w), mask)
    for T in (0, 1, 31, 32, 33, 1000, 1024, 2100):
        ids = list(range(T))
        for w, chunk in enumerate([ids[i:i + 32] for i in range(0, T, 32)]):
            for lane, t in enumerate(chunk):
                tally.check("gpu_mm_grid_warp", (t,), fw(t), w)
                tally.check("gpu_mm_grid_lane", (t,), fl(t), lane)
    for t in range(0, 70000):
        tally.check("gpu_mm_grid_warp", (t,), fw(t), t // 32)
        tally.check("gpu_mm_grid_lane", (t,), fl(t), t % 32)
    # grid-stride loops: simulate for (k = g; k < n; k += P) for every g < P
    fo, fi = F["gpu_mm_grid_stride_owner"], F["gpu_mm_grid_stride_iter"]
    ft = F["gpu_mm_grid_stride_trips"]
    for P in range(0, 41):
        for n in range(0, 200):
            visits = {}
            for g in range(P + 3):
                k, j = g, 0
                while P > 0 and k < n:
                    if g < P:
                        visits.setdefault(k, []).append((g, j))
                    k += P
                    j += 1
                tally.check("gpu_mm_grid_stride_trips", (n, P, g), ft(n, P, g), j if P > 0 else M64)
            for k in range(n):
                if P == 0:
                    want = (M64, M64)
                else:
                    if len(visits.get(k, [])) != 1:
                        raise SystemExit("reference self-check failed (grid-stride cover)")
                    want = visits[k][0]
                tally.check("gpu_mm_grid_stride_owner", (k, P), fo(k, P), want[0])
                tally.check("gpu_mm_grid_stride_iter", (k, P), fi(k, P), want[1])
    # global ids: enumerate (CTA, thread) pairs of small launches in launch order
    fg = F["gpu_mm_grid_global_id"]
    for T in range(0, 25):
        for G in range(0, 25):
            launch = [(c, t) for c in range(G) for t in range(T)]
            for g, (c, t) in enumerate(launch):
                tally.check("gpu_mm_grid_global_id", (c, t, T), fg(c, t, T), g)
            for c in range(G + 1):
                for t in range(T, T + 3):
                    tally.check("gpu_mm_grid_global_id", (c, t, T), fg(c, t, T), M64)
    # sm_75 limits around the edges of the compute-capability-7.5 table
    fb, fgr = F["gpu_mm_grid_sm75_block_ok"], F["gpu_mm_grid_sm75_grid_ok"]
    edge = [0, 1, 2, 3, 4, 8, 16, 31, 32, 33, 63, 64, 65, 127, 128, 255, 256, 511, 512, 1023, 1024, 1025, 2048, 65535, 65536]
    for x in edge:
        for y in edge:
            for z in edge:
                tally.check("gpu_mm_grid_sm75_block_ok", (x, y, z), fb(x, y, z), ref_sm75_block(x, y, z))
    gedge = [0, 1, 2, 65534, 65535, 65536, 2147483646, 2147483647, 2147483648, M32 - 1, M32]
    for x in gedge:
        for y in gedge:
            for z in gedge:
                tally.check("gpu_mm_grid_sm75_grid_ok", (x, y, z), fgr(x, y, z), ref_sm75_grid(x, y, z))


def part2_random(F, tally, n, rng):
    e32 = [0, 1, 2, 3, 31, 32, 33, 63, 64, 1023, 1024, 1025, 65535, 65536, 1 << 21, (1 << 22) - 1, 1 << 22,
           (1 << 31) - 1, 1 << 31, M32 - 2, M32 - 1, M32]
    e64 = e32 + [(1 << 32), (1 << 32) + 1, (1 << 63) - 1, 1 << 63, M64 - 32, M64 - 31, M64 - 2, M64 - 1, M64]

    def u32():
        r = rng.random()
        if r < 0.35:
            return rng.choice(e32)
        if r < 0.5:
            return M32 - rng.randrange(64)
        if r < 0.6:
            return rng.randrange(1 << rng.randrange(1, 33))
        return rng.getrandbits(32)

    def u64():
        r = rng.random()
        if r < 0.35:
            return rng.choice(e64)
        if r < 0.5:
            return M64 - rng.randrange(1 << 12)
        if r < 0.6:
            return rng.randrange(1 << rng.randrange(1, 65))
        return rng.getrandbits(64)

    def below(d):
        return rng.randrange(d) if d > 0 else 0

    tl, cl = F["gpu_mm_grid_thread_linear"], F["gpu_mm_grid_cta_linear"]
    fx, fy, fz = F["gpu_mm_grid_thread_x"], F["gpu_mm_grid_thread_y"], F["gpu_mm_grid_thread_z"]
    for _ in range(n):
        D = [u32(), u32(), u32()]
        if rng.random() < 0.3:          # products near 2^64
            D = rng.choice([[M32, M32, 1], [M32, M32, 2], [1 << 21, 1 << 21, 1 << 22], [1 << 21, 1 << 21, (1 << 22) - 1],
                            [M32, (1 << 32) // 3, 3], [65536, 65536, 65536], [M32, 1, M32], [1, M32, M32]])
        if rng.random() < 0.7:
            c = [below(D[0]), below(D[1]), below(D[2])]
            if rng.random() < 0.3:
                c = [max(D[0] - 1, 0), max(D[1] - 1, 0), max(D[2] - 1, 0)]
        else:
            c = [u32(), u32(), u32()]
        a = (c[0], c[1], c[2], D[0], D[1], D[2])
        want = ref_linear(*a)
        tally.check("gpu_mm_grid_thread_linear", a, tl(*a), want)
        tally.check("gpu_mm_grid_cta_linear", a, cl(*a), want)
        T = D[0] * D[1] * D[2]
        r = rng.random()
        if r < 0.4 and T > 0:
            t = rng.randrange(min(T, 1 << 64))
        elif r < 0.55 and T > 0:
            t = min(T - 1 + rng.randrange(-2, 3), M64) if T - 1 + 2 >= 0 else 0
            t = max(t, 0)
        else:
            t = u64()
        b = (t, D[0], D[1], D[2])
        w3 = ref_coords(*b)
        tally.check("gpu_mm_grid_thread_x", b, fx(*b), w3[0])
        tally.check("gpu_mm_grid_thread_y", b, fy(*b), w3[1])
        tally.check("gpu_mm_grid_thread_z", b, fz(*b), w3[2])
    fg = F["gpu_mm_grid_global_id"]
    for _ in range(n):
        T = u64() if rng.random() < 0.5 else u32()
        t = below(T) if (rng.random() < 0.7 and T > 0) else u64()
        r = rng.random()
        if r < 0.3 and T > 0:            # c * T + t near 2^64 - 2
            c = (M64 - 1 - t) // T + rng.randrange(-1, 2) if t <= M64 - 1 else u64()
            c = min(max(c, 0), M64)
        else:
            c = u64() if rng.random() < 0.5 else u32()
        a = (c, t, T)
        tally.check("gpu_mm_grid_global_id", a, fg(*a), ref_global_id(*a))
    fw, fl, fwp = F["gpu_mm_grid_warp"], F["gpu_mm_grid_lane"], F["gpu_mm_grid_warps_per_cta"]
    fa, fm = F["gpu_mm_grid_active_lanes"], F["gpu_mm_grid_lane_mask"]
    for _ in range(n):
        t = u64()
        tally.check("gpu_mm_grid_warp", (t,), fw(t), ref_warp(t))
        tally.check("gpu_mm_grid_lane", (t,), fl(t), ref_lane(t))
        tally.check("gpu_mm_grid_warps_per_cta", (t,), fwp(t), ref_warps_per_cta(t))
        T = u64()
        w = (T // 32 + rng.randrange(-2, 3)) if rng.random() < 0.6 else u64()
        w = min(max(w, 0), M64)
        tally.check("gpu_mm_grid_active_lanes", (T, w), fa(T, w), ref_active(T, w))
        tally.check("gpu_mm_grid_lane_mask", (T, w), fm(T, w), ref_mask(T, w))
    fo, fi = F["gpu_mm_grid_stride_owner"], F["gpu_mm_grid_stride_iter"]
    for _ in range(n):
        k, P = u64(), (u64() if rng.random() < 0.5 else u32())
        if rng.random() < 0.1:
            P = rng.choice([0, 1, 2, M64])
        g, j = ref_stride(k, P)
        tally.check("gpu_mm_grid_stride_owner", (k, P), fo(k, P), g)
        tally.check("gpu_mm_grid_stride_iter", (k, P), fi(k, P), j)
        n2 = u64()
        g2 = below(n2) if rng.random() < 0.6 and n2 > 0 else u64()
        tally.check("gpu_mm_grid_stride_trips", (n2, P, g2), F["gpu_mm_grid_stride_trips"](n2, P, g2), ref_trips(n2, P, g2))
    fb, fgr = F["gpu_mm_grid_sm75_block_ok"], F["gpu_mm_grid_sm75_grid_ok"]
    for _ in range(n // 10):
        x, y, z = (rng.randrange(0, 1100) if rng.random() < 0.8 else u32() for _ in range(3))
        tally.check("gpu_mm_grid_sm75_block_ok", (x, y, z), fb(x, y, z), ref_sm75_block(x, y, z))
        x, y, z = u32(), u32(), u32()
        tally.check("gpu_mm_grid_sm75_grid_ok", (x, y, z), fgr(x, y, z), ref_sm75_grid(x, y, z))


def main():
    args = sys.argv[1:]
    lib = os.path.join(HERE, "runs", "final", "gpu_mm_grid_proved.so")
    n, seed, out = 1_000_000, 20261227, os.path.join(HERE, "receipts", "native_test.json")
    i = 0
    while i < len(args):
        if args[i] == "--random":
            n = int(args[i + 1]); i += 2
        elif args[i] == "--seed":
            seed = int(args[i + 1]); i += 2
        elif args[i] == "--out":
            out = args[i + 1]; i += 2
        else:
            lib = args[i]; i += 1
    with open(lib, "rb") as f:
        lib_sha = hashlib.sha256(f.read()).hexdigest()
    F = load(lib)
    t0 = time.time()
    exh, rnd = Tally(), Tally()
    part1_exhaustive(F, exh)
    t1 = time.time()
    part2_random(F, rnd, n, random.Random(seed))
    t2 = time.time()
    per = {}
    for name in SIGS:
        per[name] = {"exhaustive_cases": exh.cases.get(name, 0), "random_cases": rnd.cases.get(name, 0),
                     "mismatches": exh.mismatch.get(name, 0) + rnd.mismatch.get(name, 0),
                     "examples": exh.examples.get(name, []) + rnd.examples.get(name, [])}
    total_cases = sum(exh.cases.values()) + sum(rnd.cases.values())
    total_mis = sum(v["mismatches"] for v in per.values())
    rec = {"schema": "cc-gpu-machine-model.native-test.v1", "module": "M1 grid (gpu_mm_grid)",
           "library": lib, "library_sha256": lib_sha, "python": sys.version.split()[0],
           "random_cases_per_group": n, "seed": seed,
           "exhaustive_seconds": round(t1 - t0, 2), "random_seconds": round(t2 - t1, 2),
           "total_cases": total_cases, "total_mismatches": total_mis,
           "exports_tested": len([k for k in per if per[k]["exhaustive_cases"] + per[k]["random_cases"] > 0]),
           "per_export": per,
           "reference": "independent Python reference from the CUDA C++ Programming Guide definitions (see test_native.py docstring)"}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(rec, f, indent=2)
        f.write("\n")
    print(json.dumps({"total_cases": total_cases, "total_mismatches": total_mis, "library_sha256": lib_sha,
                      "seconds": round(t2 - t0, 1)}))
    return 0 if total_mis == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
