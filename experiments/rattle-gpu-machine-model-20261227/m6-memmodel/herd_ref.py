#!/usr/bin/env python3
"""Independent herd-style reference for the M6 PTX memory-model fragment.

Written from the PTX ISA memory consistency model chapter (and the task's axiom list), NOT from
the AnTT theory: it parses the shared litmus catalogue's thread strings itself, enumerates
candidate executions with Python sets/permutations, and checks the axioms with Warshall closure.
Embedded verbatim in test_native.py (python3 -I cannot import sibling modules); this copy is the
stand-alone version used to cross-check the catalogue.
"""
import itertools, json, re

CAT = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/shared/litmus_catalogue.json"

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

if __name__ == "__main__":
    cat = json.load(open(CAT))
    for t in cat["tests"]:
        a = allowed_codes(t)
        s = sc_codes(t)
        k = len(t["observables"])
        w = t["weak_code"]
        got = "allowed" if w in a else "forbidden"
        print("%2d %-12s allowed=%s sc=%s weak=%d expected=%s got=%s %s sc_subset=%s" % (
            t["id"], t["name"], sorted(a), sorted(s), w, t["expected_weak_verdict"], got,
            "OK" if got == t["expected_weak_verdict"] else "DISAGREE", s <= a))
