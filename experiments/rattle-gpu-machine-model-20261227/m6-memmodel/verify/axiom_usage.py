import json, sys
sys.path.insert(0, "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/verify")
import my_ref as M
# all violated axioms per candidate: re-run consistent() with each axiom family switched off
def viol(ev, rf, co, S):
    out = set()
    import itertools
    full = M.consistent(ev, rf, co, S)
    return full
cat = json.load(open(M.CAT))
# monkeypatch-free: recompute each axiom separately by copying the logic
def axioms(ev, rf, co, S):
    N = range(len(ev)); res = set()
    po = {(a, b) for a in N for b in N if ev[a]["t"] is not None and ev[a]["t"] == ev[b]["t"] and ev[a]["i"] < ev[b]["i"]}
    acc = lambda e: ev[e]["k"] in "RW"
    poloc = {(a, b) for a, b in po if acc(a) and acc(b) and ev[a]["loc"] == ev[b]["loc"]}
    fr = {(r, w) for (w0, r) in rf for (a, w) in co if a == w0}
    if not M.acyclic(list(N), poloc | rf | co | fr): res.add("sc-per-loc")
    W = [e for e in N if ev[e]["k"] == "W" and ev[e]["sem"] != "init"]; R = [e for e in N if ev[e]["k"] == "R"]; F = [e for e in N if ev[e]["k"] == "F"]
    rel = set(); acq = set()
    for w in W:
        if ev[w]["sem"] == "rel": rel.add((w, w))
        for a in N:
            if (a, w) in po and ev[a]["k"] == "W" and ev[a]["sem"] == "rel" and ev[a]["loc"] == ev[w]["loc"]: rel.add((a, w))
            if (a, w) in po and a in F: rel.add((a, w))
    for r in R:
        if ev[r]["sem"] == "acq": acq.add((r, r))
        for b in N:
            if (r, b) in po and ev[b]["k"] == "R" and ev[b]["sem"] == "acq" and ev[b]["loc"] == ev[r]["loc"]: acq.add((r, b))
            if (r, b) in po and b in F: acq.add((r, b))
    sw = {(x0, y1) for (x0, xw) in rel for (yr, y1) in acq if (xw, yr) in rf} | set(S)
    base = po | sw
    while True:
        nb = base | M.compose(po, base) | M.compose(base, po) | M.compose(base, base)
        if nb == base: break
        base = nb
    caus = base | M.compose(rf, base)
    for (a, b) in caus:
        A, B = ev[a], ev[b]
        if A["k"] == "W" and B["k"] == "W" and A["loc"] == B["loc"] and (a, b) not in co: res.add("coherence")
        if A["k"] == "R" and B["k"] == "W" and A["loc"] == B["loc"] and (b, a) in rf: res.add("causality-1")
        if A["k"] == "W" and B["k"] == "R" and A["loc"] == B["loc"] and any((w1, a) in co and (w1, b) in rf for w1 in N): res.add("causality-2")
        if A["k"] == "F" and B["k"] == "F" and A["sem"] == "sc" and B["sem"] == "sc" and (a, b) not in S: res.add("fence-sc")
    return res
alone = {}; seen = {}
for t in cat["tests"]:
    ev = M.parse(t)
    for rf, co, S, orders in M.executions(ev):
        v = axioms(ev, rf, co, S)
        for a in v: seen[a] = seen.get(a, 0) + 1
        if len(v) == 1: alone.setdefault(next(iter(v)), set()).add(t["name"])
print("candidates violating each axiom:", seen)
print("tests where an axiom is the ONLY violated one in some candidate:", {k: sorted(v) for k, v in alone.items()})
