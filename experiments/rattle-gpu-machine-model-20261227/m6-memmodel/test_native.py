#!/usr/bin/env python3
"""Native test of the M6 oracle (run with python3 -I).

Loads <crate>_proved.so with ctypes and compares every export with an INDEPENDENT Python reference:
a herd-style enumerator written from the PTX ISA memory consistency model text (release/acquire
patterns, synchronizes-with, base causality, causality order, SC per location, Causality, Coherence,
Fence-SC; no thin air is vacuous without dependencies), which parses the shared litmus catalogue's
thread strings itself. It is not translated from the AnTT theory. Also checks the catalogue's
expected weak verdicts and that every SC (interleaving) outcome is reported allowed.
usage: python3 -I test_native.py [LIB.so] [OUT.json]
"""
import ctypes, hashlib, json, random, sys

import itertools, re

CAT = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "shared/litmus_catalogue.json")

def parse_test(t):
    """Events: list of dicts. Index 0.. are init writes (one per location), then thread events."""
    evs = []
    locs = ["x", "y"]
    for l in locs:
        evs.append(dict(tid=None, idx=None, kind="W", loc=l, val=0, sem="init", reg=None))
    for ti, src in enumerate(t["threads"]):
        for ii, ins in enumerate([s.strip() for s in src.split(";")]):
            m = re.fullmatch(r"(r\d+)=ld\.(rlx|acq) ([xy])", ins)
            if m:
                evs.append(dict(tid=ti, idx=ii, kind="R", loc=m.group(3), val=None,
                                sem={"rlx": "relaxed", "acq": "acquire"}[m.group(2)], reg=m.group(1)))
                continue
            m = re.fullmatch(r"st\.(rlx|rel) ([xy])=(\d+)", ins)
            if m:
                evs.append(dict(tid=ti, idx=ii, kind="W", loc=m.group(2), val=int(m.group(3)),
                                sem={"rlx": "relaxed", "rel": "release"}[m.group(1)], reg=None))
                continue
            m = re.fullmatch(r"F\.(ar|sc)", ins)
            if m:
                evs.append(dict(tid=ti, idx=ii, kind="F", loc=None, val=None,
                                sem={"ar": "acq_rel", "sc": "sc"}[m.group(1)], reg=None))
                continue
            raise ValueError("cannot parse instruction %r" % ins)
    return evs

def closure(n, rel):
    r = [[(a, b) in rel for b in range(n)] for a in range(n)]
    for k in range(n):
        for a in range(n):
            if r[a][k]:
                for b in range(n):
                    if r[k][b]:
                        r[a][b] = True
    return {(a, b) for a in range(n) for b in range(n) if r[a][b]}

def consistent(evs, rf, co, S):
    """rf: set of (w, r); co: set of (w, w') strict total per location, init first;
    S: set of (f, f') strict total order on fence.sc events. Returns True iff every axiom holds."""
    n = len(evs)
    E = range(n)
    thread = lambda e: evs[e]["tid"]
    po = {(a, b) for a in E for b in E
          if thread(a) is not None and thread(a) == thread(b) and evs[a]["idx"] < evs[b]["idx"]}
    mem = lambda e: evs[e]["kind"] in ("R", "W")
    poloc = {(a, b) for (a, b) in po if mem(a) and mem(b) and evs[a]["loc"] == evs[b]["loc"]}
    fr = {(r, w2) for (w, r) in rf for (w1, w2) in co if w1 == w}
    # SC per location: acyclic(po-loc | rf | co | fr)
    t = closure(n, poloc | rf | co | fr)
    if any((a, a) in t for a in E):
        return False
    strong_w = lambda e: evs[e]["kind"] == "W" and evs[e]["sem"] != "init"
    strong_r = lambda e: evs[e]["kind"] == "R"
    fence = lambda e: evs[e]["kind"] == "F"          # fence.acq_rel and fence.sc
    # release patterns (first op, write); acquire patterns (read, last op)  [PTX "Release and Acquire Patterns"]
    relp = set()
    for a in E:
        for w in E:
            if not strong_w(w):
                continue
            if a == w and evs[w]["sem"] == "release":
                relp.add((a, w))
            if (a, w) in po and evs[a]["kind"] == "W" and evs[a]["sem"] == "release" and evs[a]["loc"] == evs[w]["loc"]:
                relp.add((a, w))
            if (a, w) in po and fence(a):
                relp.add((a, w))
    acqp = set()
    for r in E:
        if not strong_r(r):
            continue
        for b in E:
            if r == b and evs[r]["sem"] == "acquire":
                acqp.add((r, b))
            if (r, b) in po and evs[b]["kind"] == "R" and evs[b]["sem"] == "acquire" and evs[r]["loc"] == evs[b]["loc"]:
                acqp.add((r, b))
            if (r, b) in po and fence(b):
                acqp.add((r, b))
    # synchronizes-with: release pattern X -> acquire pattern Y when Y's read observes X's write
    # (observation order = rf here: no RMW), threads differ; plus fence.sc F1 -> F2 when F1 S F2.
    sw = set(S)
    for (a, w) in relp:
        for (r, b) in acqp:
            if (w, r) in rf and thread(w) != thread(r):
                sw.add((a, b))
    base = closure(n, po | sw)
    caus = set(base) | {(x, y) for (x, z) in rf for (z2, y) in base if z2 == z}
    # Causality axiom (and Coherence)
    for (a, b) in caus:
        if (b, a) in fr or (b, a) in rf or (b, a) in co:
            return False
    # Fence-SC: S does not contradict causality
    for (a, b) in caus:
        if evs[a]["kind"] == "F" and evs[a]["sem"] == "sc" and evs[b]["kind"] == "F" and evs[b]["sem"] == "sc":
            if (a, b) not in S:
                return False
    return True

def observables(t, evs, rf, co):
    regval = {}
    for (w, r) in rf:
        regval[evs[r]["reg"]] = evs[w]["val"]
    final = {}
    for l in ("x", "y"):
        ws = [e for e in range(len(evs)) if evs[e]["kind"] == "W" and evs[e]["loc"] == l]
        last = [w for w in ws if not any((w, w2) in co for w2 in ws)]
        assert len(last) == 1
        final[l] = evs[last[0]]["val"]
    code = 0
    for i, ob in enumerate(t["observables"]):
        m = re.fullmatch(r"(r\d+)==(\d+)", ob)
        if m:
            hit = regval[m.group(1)] == int(m.group(2))
        else:
            m = re.fullmatch(r"final ([xy])==(\d+)", ob)
            hit = final[m.group(1)] == int(m.group(2))
        code |= int(hit) << i
    return code

def candidates(evs):
    n = len(evs)
    reads = [e for e in range(n) if evs[e]["kind"] == "R"]
    srcs = [[w for w in range(n) if evs[w]["kind"] == "W" and evs[w]["loc"] == evs[r]["loc"]] for r in reads]
    co_choices = []
    for l in ("x", "y"):
        init = [w for w in range(n) if evs[w]["kind"] == "W" and evs[w]["loc"] == l and evs[w]["sem"] == "init"]
        ws = [w for w in range(n) if evs[w]["kind"] == "W" and evs[w]["loc"] == l and evs[w]["sem"] != "init"]
        co_choices.append([init + list(p) for p in itertools.permutations(ws)])
    fsc = [e for e in range(n) if evs[e]["kind"] == "F" and evs[e]["sem"] == "sc"]
    for choice in itertools.product(*srcs):
        rf = set(zip(choice, reads))
        for orders in itertools.product(*co_choices):
            co = {(o[i], o[j]) for o in orders for i in range(len(o)) for j in range(i + 1, len(o))}
            for p in itertools.permutations(fsc):
                S = {(p[i], p[j]) for i in range(len(p)) for j in range(i + 1, len(p))}
                yield rf, co, S

def allowed_codes(t):
    evs = parse_test(t)
    out = set()
    for rf, co, S in candidates(evs):
        if consistent(evs, rf, co, S):
            out.add(observables(t, evs, rf, co))
    return out

def sc_codes(t):
    """Outcomes of every interleaving of the threads on a single memory (sequential consistency)."""
    evs = parse_test(t)
    thr = {}
    for e, d in enumerate(evs):
        if d["tid"] is not None:
            thr.setdefault(d["tid"], []).append(e)
    progs = [thr[k] for k in sorted(thr)]
    out = set()
    def run(pcs, memv, regs):
        moved = False
        for i, p in enumerate(progs):
            if pcs[i] < len(p):
                moved = True
                e = p[pcs[i]]
                d = evs[e]
                m2, r2 = dict(memv), dict(regs)
                if d["kind"] == "W":
                    m2[d["loc"]] = d["val"]
                elif d["kind"] == "R":
                    r2[d["reg"]] = memv[d["loc"]]
                run(pcs[:i] + [pcs[i] + 1] + pcs[i + 1:], m2, r2)
        if not moved:
            code = 0
            for i, ob in enumerate(t["observables"]):
                m = re.fullmatch(r"(r\d+)==(\d+)", ob)
                if m:
                    hit = regs[m.group(1)] == int(m.group(2))
                else:
                    m = re.fullmatch(r"final ([xy])==(\d+)", ob)
                    hit = memv[m.group(1)] == int(m.group(2))
                code |= int(hit) << i
            out.add(code)
    run([0] * len(progs), {"x": 0, "y": 0}, {})
    return out


UNKNOWN_WEAK = 4294967295

def main():
    lib_path = sys.argv[1] if len(sys.argv) > 1 else str(__import__("pathlib").Path(__file__).resolve().parents[1] / "m6-memmodel/runs/final/gpu_mm_memmodel_proved.so")
    out_path = sys.argv[2] if len(sys.argv) > 2 else str(__import__("pathlib").Path(__file__).resolve().parents[1] / "m6-memmodel/receipts/native_test.json")
    lib = ctypes.CDLL(lib_path)
    f_allowed = lib.gpu_mm_memmodel_allowed
    f_allowed.argtypes = [ctypes.c_uint32, ctypes.c_uint32]; f_allowed.restype = ctypes.c_uint32
    f_weak = lib.gpu_mm_memmodel_weak_code
    f_weak.argtypes = [ctypes.c_uint32]; f_weak.restype = ctypes.c_uint32
    f_count = lib.gpu_mm_memmodel_outcome_count
    f_count.argtypes = [ctypes.c_uint32]; f_count.restype = ctypes.c_uint32
    cat = json.load(open(CAT))
    tests = {t["id"]: t for t in cat["tests"]}
    allowed = {i: allowed_codes(t) for i, t in tests.items()}
    sc = {i: sc_codes(t) for i, t in tests.items()}
    def ref_allowed(t, k):
        if t not in tests:
            return 2
        if k >= (1 << len(tests[t]["observables"])):
            return 2
        return 1 if k in allowed[t] else 0
    def ref_weak(t):
        return tests[t]["weak_code"] if t in tests else UNKNOWN_WEAK
    def ref_count(t):
        return (1 << len(tests[t]["observables"])) if t in tests else 0
    cases = 0; mism = []
    def check(name, args, got, want):
        nonlocal cases
        cases += 1
        if got != want and len(mism) < 50:
            mism.append({"export": name, "args": args, "got": got, "want": want})
        return got == want
    edge_t = list(range(0, 40)) + [255, 256, 65535, 65536, 2**31 - 1, 2**31, 2**32 - 2, 2**32 - 1]
    edge_k = list(range(0, 40)) + [63, 64, 255, 256, 65535, 65536, 2**31, 2**32 - 1]
    # exhaustive over every catalogue (test, code) pair and edge cases around them
    for t in edge_t:
        check("gpu_mm_memmodel_weak_code", [t], f_weak(t), ref_weak(t))
        check("gpu_mm_memmodel_outcome_count", [t], f_count(t), ref_count(t))
        for k in edge_k:
            check("gpu_mm_memmodel_allowed", [t, k], f_allowed(t, k), ref_allowed(t, k))
    # randomized u32 inputs, biased towards the catalogue range
    rng = random.Random(20261227)
    for _ in range(200000):
        t = rng.choice([rng.randrange(0, 18), rng.randrange(0, 2**32)])
        k = rng.choice([rng.randrange(0, 20), rng.randrange(0, 2**32)])
        check("gpu_mm_memmodel_allowed", [t, k], f_allowed(t, k), ref_allowed(t, k))
    for _ in range(20000):
        t = rng.randrange(0, 2**32)
        check("gpu_mm_memmodel_weak_code", [t], f_weak(t), ref_weak(t))
        check("gpu_mm_memmodel_outcome_count", [t], f_count(t), ref_count(t))
    # the catalogue's expected weak verdicts, and SC outcomes allowed
    expected = []
    for i, t in tests.items():
        want = 1 if t["expected_weak_verdict"] == "allowed" else 0
        ok = check("expected_weak_verdict", [i, t["weak_code"]], f_allowed(i, t["weak_code"]), want)
        expected.append({"id": i, "name": t["name"], "weak_code": t["weak_code"], "expected": t["expected_weak_verdict"],
                         "oracle": f_allowed(i, t["weak_code"]), "agrees": ok})
        for k in sorted(sc[i]):
            check("sc_outcome_allowed", [i, k], f_allowed(i, k), 1)
    h = hashlib.sha256(open(lib_path, "rb").read()).hexdigest()
    rec = {"schema": "cc-gpu-machine-model.native_test.v1", "module": "m6-memmodel", "library": lib_path,
           "library_sha256": h, "cases": cases, "mismatches": len(mism), "mismatch_examples": mism,
           "reference": "independent herd-style enumerator in this file (written from the PTX ISA memory consistency model)",
           "per_test": [{"id": i, "name": tests[i]["name"], "reference_allowed_codes": sorted(allowed[i]),
                         "sc_codes": sorted(sc[i]), "candidates": sum(1 for _ in candidates(parse_test(tests[i])))} for i in sorted(tests)],
           "expected_weak_verdicts": expected}
    json.dump(rec, open(out_path, "w"), indent=1)
    print("cases", cases, "mismatches", len(mism), "lib", lib_path, h)
    return 0 if not mism else 1

if __name__ == "__main__":
    sys.exit(main())
