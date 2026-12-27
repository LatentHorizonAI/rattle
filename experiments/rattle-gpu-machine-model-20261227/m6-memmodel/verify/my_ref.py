#!/usr/bin/env python3
"""Verifier's own reference for m6 (cc-opus55-gpu-mm-v6). Written from the PTX ISA memory consistency
model text, NOT from the builder's herd_ref.py or AnTT. Choices that differ on purpose from the builder:
  * synchronizes-with uses ANY observation (rf), same-thread included (the PTX text has no "different thread");
  * base causality is the PTX least fixpoint (po | sw closed under po;base, base;po, base;base);
  * Coherence and Fence-SC are taken literally, reflexive cases included (W caus W, F caus F are violations);
  * Causality is the two PTX rules stated on R/W pairs, not as irreflexive(caus;fr);
  * SC per location by DFS cycle search, not by a closure.
usage: python3 -I my_ref.py LIB.so THEORY.antt OUT.json"""
import ctypes, itertools, json, re, sys

CAT = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/shared/litmus_catalogue.json"

def parse(test):
    ev = [dict(k="W", t=None, i=-1, loc="x", val=0, sem="init", reg=None),
          dict(k="W", t=None, i=-1, loc="y", val=0, sem="init", reg=None)]
    for t, line in enumerate(test["threads"]):
        for i, ins in enumerate(p.strip() for p in line.split(";")):
            if ins.startswith("F."):
                ev.append(dict(k="F", t=t, i=i, loc=None, val=None, sem=ins[2:], reg=None))
            elif ins.startswith("st."):
                q, rest = ins[3:].split(" ")
                loc, val = rest.split("=")
                ev.append(dict(k="W", t=t, i=i, loc=loc, val=int(val), sem=q, reg=None))
            else:
                reg, rhs = ins.split("=")
                op, loc = rhs.split(" ")
                assert op in ("ld.rlx", "ld.acq"), ins
                ev.append(dict(k="R", t=t, i=i, loc=loc, val=None, sem=op[3:], reg=reg))
    return ev

def acyclic(nodes, edges):
    succ = {a: [] for a in nodes}
    for a, b in edges: succ[a].append(b)
    colour = {a: 0 for a in nodes}
    def dfs(a):
        colour[a] = 1
        for b in succ[a]:
            if colour[b] == 1: return False
            if colour[b] == 0 and not dfs(b): return False
        colour[a] = 2
        return True
    return all(colour[a] != 0 or dfs(a) for a in nodes)

def compose(r1, r2):
    by = {}
    for a, b in r2: by.setdefault(a, set()).add(b)
    return {(a, c) for a, b in r1 for c in by.get(b, ())}

def consistent(ev, rf, co, S, why=None):
    N = range(len(ev))
    po = {(a, b) for a in N for b in N if ev[a]["t"] is not None and ev[a]["t"] == ev[b]["t"] and ev[a]["i"] < ev[b]["i"]}
    acc = lambda e: ev[e]["k"] in "RW"
    poloc = {(a, b) for a, b in po if acc(a) and acc(b) and ev[a]["loc"] == ev[b]["loc"]}
    fr = {(r, w) for (w0, r) in rf for (a, w) in co if a == w0}
    # SC per location
    if not acyclic(list(N), poloc | rf | co | fr):
        return "sc-per-loc"
    W = [e for e in N if ev[e]["k"] == "W" and ev[e]["sem"] != "init"]   # strong thread writes
    R = [e for e in N if ev[e]["k"] == "R"]
    F = [e for e in N if ev[e]["k"] == "F"]
    rel = set()   # (first instruction, write) of each release pattern
    for w in W:
        if ev[w]["sem"] == "rel": rel.add((w, w))
        for a in N:
            if (a, w) in po and ev[a]["k"] == "W" and ev[a]["sem"] == "rel" and ev[a]["loc"] == ev[w]["loc"]: rel.add((a, w))
            if (a, w) in po and a in F: rel.add((a, w))
    acq = set()   # (read, last instruction) of each acquire pattern
    for r in R:
        if ev[r]["sem"] == "acq": acq.add((r, r))
        for b in N:
            if (r, b) in po and ev[b]["k"] == "R" and ev[b]["sem"] == "acq" and ev[b]["loc"] == ev[r]["loc"]: acq.add((r, b))
            if (r, b) in po and b in F: acq.add((r, b))
    obs = set(rf)   # observation order: no RMW
    sw = {(x0, y1) for (x0, xw) in rel for (yr, y1) in acq if (xw, yr) in obs} | set(S)
    base = po | sw
    while True:
        nb = base | compose(po, base) | compose(base, po) | compose(base, base)
        if nb == base: break
        base = nb
    caus = base | compose(obs, base)
    for (a, b) in caus:
        A, B = ev[a], ev[b]
        if A["k"] == "W" and B["k"] == "W" and A["loc"] == B["loc"] and (a, b) not in co:
            return "coherence"
        if A["k"] == "R" and B["k"] == "W" and A["loc"] == B["loc"] and (b, a) in rf:
            return "causality-1"
        if A["k"] == "W" and B["k"] == "R" and A["loc"] == B["loc"]:
            if any((w1, a) in co and (w1, b) in rf for w1 in N):
                return "causality-2"
        if A["k"] == "F" and B["k"] == "F" and A["sem"] == "sc" and B["sem"] == "sc" and (a, b) not in S:
            return "fence-sc"
    return None

def executions(ev):
    N = range(len(ev))
    R = [e for e in N if ev[e]["k"] == "R"]
    srcs = [[w for w in N if ev[w]["k"] == "W" and ev[w]["loc"] == ev[r]["loc"]] for r in R]
    cos = []
    for loc in ("x", "y"):
        ini = [w for w in N if ev[w]["k"] == "W" and ev[w]["loc"] == loc and ev[w]["sem"] == "init"]
        oth = [w for w in N if ev[w]["k"] == "W" and ev[w]["loc"] == loc and ev[w]["sem"] != "init"]
        cos.append([ini + list(p) for p in itertools.permutations(oth)])
    fsc = [e for e in N if ev[e]["k"] == "F" and ev[e]["sem"] == "sc"]
    for pick in itertools.product(*srcs):
        rf = {(w, r) for w, r in zip(pick, R)}
        for orders in itertools.product(*cos):
            co = {(o[i], o[j]) for o in orders for i in range(len(o)) for j in range(len(o)) if i < j}
            for s in itertools.permutations(fsc):
                S = {(s[i], s[j]) for i in range(len(s)) for j in range(len(s)) if i < j}
                yield rf, co, S, orders

def code_of(test, ev, rf, orders):
    val = {ev[r]["reg"]: ev[w]["val"] for (w, r) in rf}
    fin = {ev[o[-1]]["loc"]: ev[o[-1]]["val"] for o in orders}
    c = 0
    for i, ob in enumerate(test["observables"]):
        lhs, rhs = ob.split("==")
        got = fin[lhs.split(" ")[1]] if lhs.startswith("final ") else val[lhs]
        c += (got == int(rhs)) << i
    return c

def sc_codes(test, ev):
    thr = {}
    for e, d in enumerate(ev):
        if d["t"] is not None: thr.setdefault(d["t"], []).append(e)
    th = [sorted(thr[t], key=lambda e: ev[e]["i"]) for t in sorted(thr)]
    out = set()
    def go(pc, mem, regs):
        live = [k for k in range(len(th)) if pc[k] < len(th[k])]
        if not live:
            c = 0
            for i, ob in enumerate(test["observables"]):
                lhs, rhs = ob.split("==")
                got = mem[lhs.split(" ")[1]] if lhs.startswith("final ") else regs[lhs]
                c += (got == int(rhs)) << i
            out.add(c); return
        for k in live:
            e = th[k][pc[k]]; d = ev[e]; m2 = dict(mem); r2 = dict(regs)
            if d["k"] == "W": m2[d["loc"]] = d["val"]
            if d["k"] == "R": r2[d["reg"]] = mem[d["loc"]]
            go(pc[:k] + [pc[k] + 1] + pc[k + 1:], m2, r2)
    go([0] * len(th), {"x": 0, "y": 0}, {})
    return out

def main():
    lib_path, th_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    cat = json.load(open(CAT))
    lib = ctypes.CDLL(lib_path)
    fa = lib.gpu_mm_memmodel_allowed; fa.argtypes = [ctypes.c_uint32] * 2; fa.restype = ctypes.c_uint32
    fw = lib.gpu_mm_memmodel_weak_code; fw.argtypes = [ctypes.c_uint32]; fw.restype = ctypes.c_uint32
    fc = lib.gpu_mm_memmodel_outcome_count; fc.argtypes = [ctypes.c_uint32]; fc.restype = ctypes.c_uint32
    theory = open(th_path).read()
    # the builder's computed allowed lists, per test, as printed in the theory (codesMatch (allowedL tX) [ .. ] m)
    names = {1: "tMP", 2: "tMPra", 3: "tMPfar", 4: "tMPfsc", 5: "tSB", 6: "tSBfsc", 7: "tSBfar", 8: "tLB",
             9: "tLBar", 10: "tCoRR", 11: "t2p2W", 12: "tIRIW", 13: "tIRIWfsc", 14: "tWRCra", 15: "tWRC"}
    res = []; bad = []
    for t in cat["tests"]:
        ev = parse(t)
        allowed = {}; reasons = {}
        n = 0
        for rf, co, S, orders in executions(ev):
            n += 1
            c = code_of(t, ev, rf, orders)
            why = consistent(ev, rf, co, S)
            if why is None: allowed[c] = True
            else: reasons.setdefault(c, set()).add(why)
        m = 1 << len(t["observables"])
        A = sorted(allowed)
        sc = sorted(sc_codes(t, ev))
        mt = re.search(r"codesMatch \(allowedL %s\) \[([^\]]*)\] (\d+) ≡ true" % names[t["id"]], theory)
        antt = [int(x) for x in mt.group(1).split(",")] if mt and mt.group(1).strip() else []
        so = [k for k in range(m) if fa(t["id"], k) == 1]
        so_bad = [k for k in range(m) if fa(t["id"], k) not in (0, 1)]
        weak_ok = ((t["weak_code"] in A) == (t["expected_weak_verdict"] == "allowed"))
        row = dict(id=t["id"], name=t["name"], candidates=n, allowed=A, sc=sc, antt_allowed=antt, so_allowed=so,
                   so_count=fc(t["id"]), so_weak=fw(t["id"]), weak_code=t["weak_code"], expected=t["expected_weak_verdict"],
                   weak_matches_expected=weak_ok, sc_subset_allowed=set(sc) <= set(A),
                   forbidden_reasons={str(k): sorted(v) for k, v in reasons.items() if k not in allowed})
        if not (A == antt == so and not so_bad and fc(t["id"]) == m and fw(t["id"]) == t["weak_code"] and weak_ok and set(sc) <= set(A)
                and fa(t["id"], m) == 2):
            bad.append(t["id"])
        res.append(row)
        print("%2d %-12s cand=%2d allowed=%s antt=%s so=%s sc=%s weak=%d exp=%s ok=%s forb=%s" % (
            t["id"], t["name"], n, A, antt == A, so == A, sc, t["weak_code"], t["expected_weak_verdict"], weak_ok, row["forbidden_reasons"]))
    unk = [(i, fa(i, 0), fw(i), fc(i)) for i in (0, 16, 17, 100, 2**32 - 1)]
    print("unknown ids (id, allowed(id,0), weak, count):", unk)
    json.dump(dict(verifier="cc-opus55-gpu-mm-v6", library=lib_path, tests=res, unknown=unk, disagreements=bad),
              open(out_path, "w"), indent=1)
    print("DISAGREEMENTS", bad)
    return 0 if not bad else 1

if __name__ == "__main__":
    sys.exit(main())
