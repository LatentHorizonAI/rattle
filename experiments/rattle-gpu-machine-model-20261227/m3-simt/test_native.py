#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Native test of the proved gpu_mm_simt oracle (run with python3 -I).

Loads <crate>_proved.so with ctypes and compares every export with INDEPENDENT Python references:
  * the five mask functions: a per-lane reference written from the SIMT description (bit l of a
    32-bit mask is lane l; taken lanes = active lanes whose condition holds, ...), vectorized with
    numpy lane by lane, over 10^6 random pairs plus all pairs of edge masks; a second, plain
    integer-operator reference (PTX and.b32 / not.b32 / or.b32 / setp.ne) on the same inputs;
  * the demo program: a small Python interpreter of the program's AST (32-bit wrapping
    add/sub/mul, and/xor, unsigned setp.lt/eq, if/while with fuel), a hand-written C-like
    rendering, and a 32-lane warp simulator with active masks (serialized divergence, both branch
    orders, shrinking loop masks, reconvergence), for every lane 0..31 and many inputs, plus edge
    lanes >= 32.
Neither reference is translated from the Rattle code or the AnTT theory.
usage: python3 -I test_native.py PATH/TO/gpu_mm_simt_proved.so OUT.json
"""
import ctypes, hashlib, json, random, sys, time

M = 0xFFFFFFFF


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


# ---------------------------------------------------------------- per-lane mask references
def lanes(mask):
    return {l for l in range(32) if (mask >> l) & 1}


def word(lane_set):
    w = 0
    for l in lane_set:
        w |= 1 << l
    return w


def ref_taken_set(active, cond):        # active lanes whose branch condition holds
    return word(lanes(active) & lanes(cond))


def ref_not_taken_set(active, cond):    # active lanes whose branch condition fails
    return word(lanes(active) - lanes(cond))


def ref_reconverge_set(a, b):           # both sides rejoin: the union of their lanes
    return word(lanes(a) | lanes(b))


def ref_any_set(mask):
    return 1 if len(lanes(mask)) > 0 else 0


def np_lane_refs(np, A, C):
    """per-lane formulation, vectorized over the samples, one lane at a time"""
    taken = np.zeros_like(A)
    not_taken = np.zeros_like(A)
    union = np.zeros_like(A)
    anyv = np.zeros_like(A)
    for l in range(32):
        a = (A >> np.uint64(l)) & np.uint64(1)
        c = (C >> np.uint64(l)) & np.uint64(1)
        taken |= (a & c) << np.uint64(l)
        not_taken |= (a & (np.uint64(1) - c)) << np.uint64(l)
        union |= (a | c) << np.uint64(l)
        anyv |= a
    return taken, not_taken, union, anyv


# ---------------------------------------------------------------- the demo program
# The README's program text, as an AST for this interpreter:
#   if ((lane & 1) == 0) r1 = x + lane; else r1 = x ^ 0x5A5A5A5A;
#   while[fuel 8] (r2 < (lane & 7)) { if ((r1 & 1) == 1) r1 = r1 * 3 + 1; else r1 = r1 - r2; r2 = r2 + 1; }
DEMO = ("seq",
        ("if", ("eq", ("and", ("lane",), ("const", 1)), ("const", 0)),
               ("assign", 1, ("add", ("reg", 0), ("lane",))),
               ("assign", 1, ("xor", ("reg", 0), ("const", 0x5A5A5A5A)))),
        ("while", 8, ("lt", ("reg", 2), ("and", ("lane",), ("const", 7))),
               ("seq",
                ("if", ("eq", ("and", ("reg", 1), ("const", 1)), ("const", 1)),
                       ("assign", 1, ("add", ("mul", ("reg", 1), ("const", 3)), ("const", 1))),
                       ("assign", 1, ("sub", ("reg", 1), ("reg", 2)))),
                ("assign", 2, ("add", ("reg", 2), ("const", 1))))))


def ev(e, lane, regs):
    op = e[0]
    if op == "const":
        return e[1] & M
    if op == "reg":
        return regs.get(e[1], 0) & M
    if op == "lane":
        return lane & M
    a = ev(e[1], lane, regs)
    b = ev(e[2], lane, regs)
    if op == "add":
        return (a + b) & M          # add.u32 wraps
    if op == "sub":
        return (a - b) & M          # sub.u32 wraps
    if op == "mul":
        return (a * b) & M          # mul.lo.u32
    if op == "and":
        return a & b
    if op == "xor":
        return a ^ b
    if op == "lt":
        return 1 if a < b else 0    # setp.lt.u32
    if op == "eq":
        return 1 if a == b else 0   # setp.eq.u32
    raise ValueError(op)


def run(s, lane, regs):
    k = s[0]
    if k == "skip":
        return regs
    if k == "assign":
        out = dict(regs)
        out[s[1]] = ev(s[2], lane, regs)
        return out
    if k == "seq":
        return run(s[2], lane, run(s[1], lane, regs))
    if k == "if":
        return run(s[2], lane, regs) if ev(s[1], lane, regs) != 0 else run(s[3], lane, regs)
    if k == "while":
        for _ in range(s[1]):
            if ev(s[2], lane, regs) == 0:
                break
            regs = run(s[3], lane, regs)
        return regs
    raise ValueError(k)


def demo_interp(lane, x):
    # registers start at 0 except r0 = x; the result is r1
    return run(DEMO, lane, {0: x & M}).get(1, 0)


def demo_c(lane, x):
    lane &= M
    x &= M
    r1 = (x + lane) & M if (lane & 1) == 0 else x ^ 0x5A5A5A5A
    r2 = 0
    for _ in range(8):
        if not (r2 < (lane & 7)):
            break
        if (r1 & 1) == 1:
            r1 = (r1 * 3 + 1) & M
        else:
            r1 = (r1 - r2) & M
        r2 = (r2 + 1) & M
    return r1


def warp_run(s, active, R, else_first):
    """32-lane SIMT execution with an active mask (set of lanes); R: lane -> register dict"""
    k = s[0]
    if k == "skip" or not active and k != "seq":
        return R
    if k == "assign":
        out = dict(R)
        for l in active:
            regs = dict(R[l])
            regs[s[1]] = ev(s[2], l, R[l])
            out[l] = regs
        return out
    if k == "seq":
        return warp_run(s[2], active, warp_run(s[1], active, R, else_first), else_first)
    if k == "if":
        taken = {l for l in active if ev(s[1], l, R[l]) != 0}
        not_taken = active - taken
        if else_first:
            R = warp_run(s[3], not_taken, R, else_first)
            R = warp_run(s[2], taken, R, else_first)
        else:
            R = warp_run(s[2], taken, R, else_first)
            R = warp_run(s[3], not_taken, R, else_first)
        return R            # reconverge: the caller continues with `active`
    if k == "while":
        cur = set(active)
        for _ in range(s[1]):
            cur = {l for l in cur if ev(s[2], l, R[l]) != 0}
            if not cur:
                break
            R = warp_run(s[3], cur, R, else_first)
        return R
    raise ValueError(k)


def main():
    so, out_path = sys.argv[1], sys.argv[2]
    lib = ctypes.CDLL(so)
    fns = {}
    for name, nargs in [("gpu_mm_simt_taken", 2), ("gpu_mm_simt_not_taken", 2), ("gpu_mm_simt_reconverge", 2),
                        ("gpu_mm_simt_loop_continue", 2), ("gpu_mm_simt_any_active", 1), ("gpu_mm_simt_demo", 2)]:
        f = getattr(lib, name)
        f.argtypes = [ctypes.c_uint32] * nargs
        f.restype = ctypes.c_uint32
        fns[name] = f
    rng = random.Random(20261227)
    t0 = time.time()
    report = {"library": so, "library_sha256": sha256(so), "seed": 20261227, "exports": {}}
    mism = {n: 0 for n in fns}
    cases = {n: 0 for n in fns}
    examples = {n: [] for n in fns}

    def check(name, args, got, want):
        cases[name] += 1
        if got != want:
            mism[name] += 1
            if len(examples[name]) < 5:
                examples[name].append({"args": list(args), "got": got, "want": want})

    # edge masks: all pairs
    edges = [0, M, 0x55555555, 0xAAAAAAAA, 0x0000FFFF, 0xFFFF0000, 0x80000000, 0x7FFFFFFF, 0x00FF00FF,
             0x0F0F0F0F, 0x12345678, 0xDEADBEEF]
    edges += [1 << l for l in range(32)] + [M ^ (1 << l) for l in range(32)] + [(1 << l) - 1 for l in range(1, 32)]
    edges = sorted(set(edges))
    for a in edges:
        for c in edges:
            check("gpu_mm_simt_taken", (a, c), fns["gpu_mm_simt_taken"](a, c), ref_taken_set(a, c))
            check("gpu_mm_simt_not_taken", (a, c), fns["gpu_mm_simt_not_taken"](a, c), ref_not_taken_set(a, c))
            check("gpu_mm_simt_reconverge", (a, c), fns["gpu_mm_simt_reconverge"](a, c), ref_reconverge_set(a, c))
            check("gpu_mm_simt_loop_continue", (a, c), fns["gpu_mm_simt_loop_continue"](a, c), ref_taken_set(a, c))
        check("gpu_mm_simt_any_active", (a,), fns["gpu_mm_simt_any_active"](a), ref_any_set(a))
    n_edge_pairs = len(edges) ** 2

    # 10^6 random pairs, mixed distributions (uniform, sparse, dense)
    N = 1000000
    A = []
    C = []
    for i in range(N):
        kind = i % 4
        if kind == 0:
            a, c = rng.getrandbits(32), rng.getrandbits(32)
        elif kind == 1:
            a, c = rng.getrandbits(32) & rng.getrandbits(32) & rng.getrandbits(32), rng.getrandbits(32)
        elif kind == 2:
            a, c = rng.getrandbits(32) | rng.getrandbits(32), rng.getrandbits(32) & rng.getrandbits(32)
        else:
            a, c = (1 << rng.randrange(32)) if rng.random() < 0.5 else 0, rng.getrandbits(32)
        A.append(a)
        C.append(c)
    import numpy as np
    An = np.array(A, dtype=np.uint64)
    Cn = np.array(C, dtype=np.uint64)
    t_ref, nt_ref, un_ref, any_ref = np_lane_refs(np, An, Cn)
    ft, fn_, fr, fl, fa = (fns["gpu_mm_simt_taken"], fns["gpu_mm_simt_not_taken"], fns["gpu_mm_simt_reconverge"],
                          fns["gpu_mm_simt_loop_continue"], fns["gpu_mm_simt_any_active"])
    got_t = np.array([ft(a, c) for a, c in zip(A, C)], dtype=np.uint64)
    got_nt = np.array([fn_(a, c) for a, c in zip(A, C)], dtype=np.uint64)
    got_r = np.array([fr(a, c) for a, c in zip(A, C)], dtype=np.uint64)
    got_l = np.array([fl(a, c) for a, c in zip(A, C)], dtype=np.uint64)
    got_a = np.array([fa(a) for a in A], dtype=np.uint64)
    op_ref = {  # the plain PTX-operator reference, on the same inputs
        "gpu_mm_simt_taken": np.array([a & c for a, c in zip(A, C)], dtype=np.uint64),
        "gpu_mm_simt_not_taken": np.array([a & (~c & M) for a, c in zip(A, C)], dtype=np.uint64),
        "gpu_mm_simt_reconverge": np.array([a | c for a, c in zip(A, C)], dtype=np.uint64),
        "gpu_mm_simt_loop_continue": np.array([a & c for a, c in zip(A, C)], dtype=np.uint64),
        "gpu_mm_simt_any_active": np.array([1 if a != 0 else 0 for a in A], dtype=np.uint64),
    }
    lane_ref = {"gpu_mm_simt_taken": t_ref, "gpu_mm_simt_not_taken": nt_ref, "gpu_mm_simt_reconverge": un_ref,
                "gpu_mm_simt_loop_continue": t_ref, "gpu_mm_simt_any_active": any_ref}
    got = {"gpu_mm_simt_taken": got_t, "gpu_mm_simt_not_taken": got_nt, "gpu_mm_simt_reconverge": got_r,
           "gpu_mm_simt_loop_continue": got_l, "gpu_mm_simt_any_active": got_a}
    for name in got:
        bad = np.nonzero((got[name] != lane_ref[name]) | (got[name] != op_ref[name]))[0]
        cases[name] += N
        mism[name] += int(bad.size)
        for i in bad[:5]:
            examples[name].append({"args": [A[i], C[i]], "got": int(got[name][i]), "want_lane": int(lane_ref[name][i])})
    # the two references agree with each other too
    ref_disagree = sum(int(np.count_nonzero(lane_ref[n] != op_ref[n])) for n in got)
    # mask algebra on the oracle itself (the theorems of item 5, tested on the native code)
    alg_bad = int(np.count_nonzero((got_t & got_nt) != 0)) + int(np.count_nonzero((got_t | got_nt) != An)) \
        + int(np.count_nonzero((got_t & An) != got_t)) + int(np.count_nonzero((got_nt & An) != got_nt))

    # demo program: every lane 0..31, many inputs; edge lanes >= 32
    xs = [0, 1, 2, 3, 0x5A5A5A5A, 0xA5A5A5A5, 0x7FFFFFFF, 0x80000000, M, M - 1, 0x55555555, 0xAAAAAAAA]
    xs += [rng.getrandbits(32) for _ in range(3000)]
    xs += [rng.getrandbits(8) for _ in range(200)]
    demo_disagree_refs = 0
    for lane in range(32):
        for x in xs:
            want = demo_interp(lane, x)
            if want != demo_c(lane, x):
                demo_disagree_refs += 1
            check("gpu_mm_simt_demo", (lane, x), fns["gpu_mm_simt_demo"](lane, x), want)
    edge_lanes = [32, 33, 39, 63, 64, 255, 1 << 16, 0x7FFFFFFF, 0x80000000, M - 7, M - 1, M]
    edge_lanes += [rng.getrandbits(32) for _ in range(500)]
    for lane in edge_lanes:
        for x in xs[:400]:
            want = demo_interp(lane, x)
            if want != demo_c(lane, x):
                demo_disagree_refs += 1
            check("gpu_mm_simt_demo", (lane, x), fns["gpu_mm_simt_demo"](lane, x), want)

    # warp simulation: 32 lanes with per-lane inputs and random active masks, both branch orders
    warp_runs = 0
    warp_bad = 0
    for trial in range(2000):
        X = [rng.getrandbits(32) for _ in range(32)]
        act = rng.getrandbits(32) if trial % 3 else M
        active = lanes(act)
        R = {l: {0: X[l]} for l in range(32)}
        for else_first in (False, True):
            W = warp_run(DEMO, active, R, else_first)
            warp_runs += 1
            for l in range(32):
                exp = fns["gpu_mm_simt_demo"](l, X[l]) if l in active else R[l].get(1, 0)
                if W[l].get(1, 0) != exp:
                    warp_bad += 1

    elapsed = time.time() - t0
    for name in fns:
        report["exports"][name] = {"cases": cases[name], "mismatches": mism[name], "examples": examples[name]}
    report["edge_mask_pairs"] = n_edge_pairs
    report["random_pairs"] = N
    report["reference_disagreements_lane_vs_operator"] = ref_disagree
    report["mask_algebra_violations_on_native"] = alg_bad
    report["demo_reference_disagreements_interp_vs_c"] = demo_disagree_refs
    report["warp_simulations"] = warp_runs
    report["warp_lane_mismatches"] = warp_bad
    report["total_cases"] = sum(cases.values())
    report["total_mismatches"] = sum(mism.values())
    report["elapsed_s"] = round(elapsed, 2)
    ok = report["total_mismatches"] == 0 and ref_disagree == 0 and alg_bad == 0 and demo_disagree_refs == 0 and warp_bad == 0
    report["status"] = "pass" if ok else "FAIL"
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps({k: report[k] for k in ("status", "total_cases", "total_mismatches", "warp_simulations",
                                              "warp_lane_mismatches", "elapsed_s")}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
