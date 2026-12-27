#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Native test of runs/final/gpu_mm_atomics_proved.so against an INDEPENDENT Python reference.

Run with:  python3 -I test_native.py [--so PATH] [--random N] [--out receipts/native_test.json]

The reference below is written from the PTX ISA description of `atom` for .u32 operands
(PTX ISA, "Parallel Synchronization and Communication Instructions: atom"): each atom reads the old
value of the word into d and stores
    add:  old + b, wrapped to 32 bits         min: unsigned min(old, b)     max: unsigned max(old, b)
    exch: b                                   cas: c if old == b else old
    inc:  0 if old >= b else old + 1          dec: b if (old == 0 or old > b) else old - 1
    and / or / xor: bitwise
It is not translated from the Rattle code (atomics.rt) or the AnTT theory (GpuAtomics.antt).
Each export returns the NEW value of the word for the given old value and operands.

Besides per-instruction checks (exhaustive at small widths, all pairs/triples of edge values, and N random
32-bit cases per export), it drives the exports through whole schedules (tickets, CAS winners, exch,
inc/dec cycles, order independence) and independently enumerates the 20 interleavings of two non-atomic
ld/add/st increments, to cross-check the theorems of GpuAtomics.antt by execution.
"""
from __future__ import annotations
import argparse, ctypes, hashlib, itertools, json, os, platform, random, sys, time

M32 = 0xFFFFFFFF
HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------- independent reference (PTX ISA text) ----------------
def ref_add(old, b):
    return (old + b) & M32

def ref_min(old, b):
    return old if old < b else b

def ref_max(old, b):
    return old if old > b else b

def ref_exch(old, b):
    return b

def ref_cas(old, b, c):
    return c if old == b else old

def ref_inc(old, b):
    return 0 if old >= b else old + 1

def ref_dec(old, b):
    return b if (old == 0 or old > b) else old - 1

def ref_and(old, b):
    return old & b

def ref_or(old, b):
    return old | b

def ref_xor(old, b):
    return old ^ b

BINARY = ["add", "min", "max", "exch", "inc", "dec", "and", "or", "xor"]
REF = {"add": ref_add, "min": ref_min, "max": ref_max, "exch": ref_exch, "inc": ref_inc,
       "dec": ref_dec, "and": ref_and, "or": ref_or, "xor": ref_xor, "cas": ref_cas}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def edge_values():
    s = {0, 1, 2, 3, 0x7F, 0x80, 0xFF, 0x100, 0x7FFF, 0x8000, 0xFFFF, 0x10000,
         0x7FFFFFFE, 0x7FFFFFFF, 0x80000000, 0x80000001, 0xFFFFFFFD, 0xFFFFFFFE, 0xFFFFFFFF,
         0x55555555, 0xAAAAAAAA, 0x0F0F0F0F, 0xF0F0F0F0, 0x12345678, 0xDEADBEEF}
    for k in range(33):
        for d in (-1, 0, 1):
            v = (1 << k) + d
            if 0 <= v <= M32:
                s.add(v)
    return sorted(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--so", default=os.path.join(HERE, "runs", "final", "gpu_mm_atomics_proved.so"))
    ap.add_argument("--random", type=int, default=1_000_000)
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--out", default=os.path.join(HERE, "receipts", "native_test.json"))
    a = ap.parse_args()

    lib = ctypes.CDLL(a.so)
    fn = {}
    for name in BINARY:
        f = getattr(lib, "gpu_mm_atomics_" + name)
        f.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        f.restype = ctypes.c_uint32
        fn[name] = f
    f = lib.gpu_mm_atomics_cas
    f.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
    f.restype = ctypes.c_uint32
    fn["cas"] = f

    rng = random.Random(a.seed)
    t0 = time.time()
    results = {}
    first_mismatch = {}

    def record(name, cls, cases, bad, example):
        r = results.setdefault(name, {"cases": 0, "mismatches": 0, "by_class": {}})
        r["cases"] += cases
        r["mismatches"] += bad
        r["by_class"][cls] = {"cases": cases, "mismatches": bad}
        if bad and name not in first_mismatch:
            first_mismatch[name] = example

    edges = edge_values()
    small_cas_edges = [v for v in edges if v in (0, 1, 2, 0x7F, 0x80, 0xFF, 0x7FFFFFFF, 0x80000000,
                                                0xFFFFFFFE, 0xFFFFFFFF, 0x10000, 0xFFFF, 3, 0x100)]
    for name in BINARY:
        f, r = fn[name], REF[name]
        # 1. exhaustive at 8-bit width: every (old, b) in [0, 256)^2
        bad, ex, n = 0, None, 0
        for old in range(256):
            for b in range(256):
                n += 1
                got, want = f(old, b), r(old, b)
                if got != want:
                    bad += 1; ex = ex or [old, b, got, want]
        record(name, "exhaustive_8bit_pairs", n, bad, ex)
        # 2. every pair of edge values
        bad, ex, n = 0, None, 0
        for old in edges:
            for b in edges:
                n += 1
                got, want = f(old, b), r(old, b)
                if got != want:
                    bad += 1; ex = ex or [old, b, got, want]
        record(name, "edge_pairs", n, bad, ex)
        # 3. random 32-bit cases (for inc/dec half of them with b near old, to hit both branches)
        bad, ex = 0, None
        gb = rng.getrandbits
        for i in range(a.random):
            old = gb(32)
            if name in ("inc", "dec") and (i & 1):
                b = (old + rng.randint(-3, 3)) & M32
            else:
                b = gb(32)
            got, want = f(old, b), r(old, b)
            if got != want:
                bad += 1; ex = ex or [old, b, got, want]
        record(name, "random_32bit", a.random, bad, ex)

    f, r = fn["cas"], REF["cas"]
    bad, ex, n = 0, None, 0
    for old in range(64):
        for b in range(64):
            for c in range(64):
                n += 1
                got, want = f(old, b, c), r(old, b, c)
                if got != want:
                    bad += 1; ex = ex or [old, b, c, got, want]
    record("cas", "exhaustive_6bit_triples", n, bad, ex)
    bad, ex, n = 0, None, 0
    for old in small_cas_edges:
        for b in small_cas_edges:
            for c in edges:
                n += 1
                got, want = f(old, b, c), r(old, b, c)
                if got != want:
                    bad += 1; ex = ex or [old, b, c, got, want]
    record("cas", "edge_triples", n, bad, ex)
    bad, ex = 0, None
    for i in range(a.random):
        old = rng.getrandbits(32)
        b = old if (i & 1) else rng.getrandbits(32)
        c = rng.getrandbits(32)
        got, want = f(old, b, c), r(old, b, c)
        if got != want:
            bad += 1; ex = ex or [old, b, c, got, want]
    record("cas", "random_32bit", a.random, bad, ex)

    # ---------------- schedule-level checks through the exports ----------------
    sched = {}
    def srec(key, cases, bad):
        sched[key] = {"cases": cases, "mismatches": bad}

    def run(op, init, operands):
        """Totally ordered execution on one word: returns (returned values, final value)."""
        m, rets = init, []
        for x in operands:
            rets.append(m)
            m = op(m, x)
        return rets, m

    # tickets: n threads doing atom.add 1, any order; k-th returns (init + k) mod 2^32, all distinct
    bad = cases = 0
    for trial in range(300):
        n = rng.randint(1, 600)
        init = rng.choice([0, 1, 0xFFFFFFFF, 0xFFFFFF00, rng.getrandbits(32)])
        order = list(range(n)); rng.shuffle(order)
        rets, fin = run(fn["add"], init, [1 for _ in order])
        cases += 1
        ok = all(rets[k] == (init + k) & M32 for k in range(n)) and len(set(rets)) == n and fin == (init + n) & M32
        bad += 0 if ok else 1
    srec("tickets_unique", cases, bad)

    # add: final = (init + sum) mod 2^32 and invariant under permutation
    bad = cases = 0
    for trial in range(2000):
        vs = [rng.getrandbits(32) for _ in range(rng.randint(0, 40))]
        init = rng.getrandbits(32)
        _, f1 = run(fn["add"], init, vs)
        ws = vs[:]; rng.shuffle(ws)
        _, f2 = run(fn["add"], init, ws)
        cases += 1
        bad += 0 if (f1 == f2 == (init + sum(vs)) % (1 << 32)) else 1
    srec("add_order_independent", cases, bad)

    # max/min/and/or/xor: permutation invariance; max/min: repeat is absorbed; xor twice cancels
    for name in ("max", "min", "and", "or", "xor"):
        bad = cases = 0
        for trial in range(2000):
            vs = [rng.getrandbits(32) for _ in range(rng.randint(0, 30))]
            init = rng.getrandbits(32)
            _, f1 = run(fn[name], init, vs)
            ws = vs[:]; rng.shuffle(ws)
            _, f2 = run(fn[name], init, ws)
            cases += 1
            bad += 0 if f1 == f2 else 1
        srec(name + "_order_independent", cases, bad)
    bad = cases = 0
    for trial in range(20000):
        m, v = rng.getrandbits(32), rng.getrandbits(32)
        cases += 1
        ok = (fn["max"](fn["max"](m, v), v) == fn["max"](m, v) and fn["min"](fn["min"](m, v), v) == fn["min"](m, v)
              and fn["xor"](fn["xor"](m, v), v) == m)
        bad += 0 if ok else 1
    srec("max_min_idempotent_xor_cancels", cases, bad)

    # exch: final is the last value exchanged; the witness [1, 2] vs [2, 1] from 0
    bad = cases = 0
    for trial in range(2000):
        vs = [rng.getrandbits(32) for _ in range(rng.randint(1, 20))]
        _, fin = run(fn["exch"], rng.getrandbits(32), vs)
        cases += 1
        bad += 0 if fin == vs[-1] else 1
    _, fa = run(fn["exch"], 0, [1, 2]); _, fb = run(fn["exch"], 0, [2, 1])
    cases += 1; bad += 0 if (fa, fb) == (2, 1) else 1
    srec("exch_last_wins_and_witness", cases, bad)

    # cas(0, 1) by n threads from 0: exactly one returns 0, every other returns 1, word ends at 1
    bad = cases = 0
    for trial in range(500):
        n = rng.randint(1, 300)
        m, rets = 0, []
        for _ in range(n):
            rets.append(m); m = fn["cas"](m, 0, 1)
        cases += 1
        bad += 0 if (rets.count(0) == 1 and rets[0] == 0 and rets.count(1) == n - 1 and m == 1) else 1
    srec("cas_single_winner", cases, bad)

    # inc with bound b from 0: k-th returns k mod (b + 1); period b + 1; dec counts down mod b + 1
    bad = cases = 0
    for b in list(range(0, 40)) + [255, 1000]:
        rets, fin = run(fn["inc"], 0, [b] * (3 * (b + 1) + 2))
        cases += 1
        bad += 0 if all(rets[k] == k % (b + 1) for k in range(len(rets))) else 1
        for m0 in range(0, b + 1, max(1, b // 7)):
            _, f_inc = run(fn["inc"], m0, [b] * (b + 1))
            _, f_dec = run(fn["dec"], m0, [b] * (b + 1))
            cases += 2
            bad += (0 if f_inc == m0 else 1) + (0 if f_dec == m0 else 1)
    for trial in range(20000):
        m = rng.getrandbits(32)
        cases += 2
        bad += 0 if fn["inc"](m, M32) == (m + 1) & M32 else 1
        bad += 0 if fn["dec"](m, M32) == (m - 1) & M32 else 1
    srec("inc_dec_cycles", cases, bad)

    # independent enumeration of the non-atomic ld/add/st interleavings (pure Python, not the .so)
    def nonatomic(init, schedule):
        mem, pc, reg = init, [0, 0], [0, 0]
        for t in schedule:
            if pc[t] == 0: reg[t] = mem
            elif pc[t] == 1: reg[t] = (reg[t] + 1) & M32
            elif pc[t] == 2: mem = reg[t]
            pc[t] = min(pc[t] + 1, 3)
        return mem
    census = {"complete": 0, "plus2": 0, "plus1": 0}
    bad = cases = 0
    for init in [0, 1, 7, 0x7FFFFFFF, 0xFFFFFFFE, 0xFFFFFFFF] + [rng.getrandbits(32) for _ in range(20)]:
        c = {"complete": 0, "plus2": 0, "plus1": 0}
        for schedule in itertools.product((0, 1), repeat=6):
            if schedule.count(0) == 3:
                c["complete"] += 1
                out = nonatomic(init, schedule)
                if out == (init + 2) & M32: c["plus2"] += 1
                elif out == (init + 1) & M32: c["plus1"] += 1
        cases += 1
        bad += 0 if c == {"complete": 20, "plus2": 2, "plus1": 18} else 1
        census = c
    srec("lost_update_census_20_2_18", cases, bad)

    total_cases = sum(r["cases"] for r in results.values())
    total_bad = sum(r["mismatches"] for r in results.values())
    sched_cases = sum(r["cases"] for r in sched.values())
    sched_bad = sum(r["mismatches"] for r in sched.values())
    receipt = {
        "schema": "cc-gpu-machine-model.native_test.v1",
        "module": "m5-atomics", "crate": "gpu_mm_atomics",
        "library": os.path.abspath(a.so), "library_sha256": sha256(a.so),
        "test_script_sha256": sha256(os.path.abspath(__file__)),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "isolated_mode": bool(sys.flags.isolated), "seed": a.seed, "random_cases_per_export": a.random,
        "reference": "independent Python transcription of the PTX ISA atom .u32 semantics (not translated from the Rattle or AnTT code)",
        "exports": results, "first_mismatch": first_mismatch,
        "instruction_cases": total_cases, "instruction_mismatches": total_bad,
        "schedule_checks": sched, "schedule_cases": sched_cases, "schedule_mismatches": sched_bad,
        "lost_update_census_last_init": census,
        "cases": total_cases + sched_cases, "mismatches": total_bad + sched_bad,
        "elapsed_s": round(time.time() - t0, 2),
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(receipt, f, indent=1)
    print(json.dumps({k: receipt[k] for k in ("library_sha256", "instruction_cases", "instruction_mismatches",
                                              "schedule_cases", "schedule_mismatches", "elapsed_s")}))
    return 0 if receipt["mismatches"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
