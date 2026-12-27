#!/usr/bin/env python3
"""Python cross-check of extras/axiom-coverage (m6-memmodel review fix, agent cc-opus55-gpu-mm-f6).

It imports two references UNCHANGED and adds one per-axiom variant:
  1. herd_ref.py (the builder's reference, ../../herd_ref.py): allowed_codes and sc_codes.
  2. verify/my_ref.py (the verifier's reference, written from the PTX text with other literal
     choices): allowed codes via executions / consistent / code_of, and its sc_codes.
  3. violated() below: the same formulation as herd_ref.py and the AnTT theory (sw over external
     rf, causality = base | rf;base, Coherence = irreflexive(causality;co)), but it returns the SET
     of axioms that a candidate violates, so the verdicts of a model with some axioms dropped (or
     with one axiom only) can be computed. Its full-model verdicts are compared with 1 and 2.
All three are implementations of the same formalization (2 differs in literal choices); none is an
independent reading of PTX by another party.
usage: python3 -I -B crosscheck.py OUT.json [RANDOM_TESTS SEED]
"""
import itertools, json, random, sys, time

M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel"
sys.path.insert(0, M + "/verify")
sys.path.insert(0, M)
import herd_ref as H   # noqa: E402  (builder's reference, unchanged)
import my_ref as V     # noqa: E402  (verifier's reference, unchanged)

AX = ["scpl", "causFr", "causRf", "coh", "fsc"]      # the order of AxiomsM in GpuMemoryModel.antt

NEW_TESTS = [
    dict(id="S+rel+acq", antt="tSra", threads=["st.rlx x=2; st.rel y=1", "r0=ld.acq y; st.rlx x=1"],
         observables=["r0==1", "final x==2"], weak_code=3),
    dict(id="2+2W+F.sc", antt="tW2fsc", threads=["st.rlx x=1; F.sc; st.rlx y=2", "st.rlx y=1; F.sc; st.rlx x=2"],
         observables=["final x==1", "final y==1"], weak_code=3),
    dict(id="R+F.sc", antt="tRfsc", threads=["st.rlx x=1; F.sc; st.rlx y=1", "st.rlx y=2; F.sc; r0=ld.rlx x"],
         observables=["final y==2", "r0==0"], weak_code=3),
]


def violated(evs, rf, co, S):
    """Set of axioms (names in AX) that the candidate (rf, co, S) of events evs violates."""
    n = len(evs)
    E = range(n)
    thread = lambda e: evs[e]["tid"]
    po = {(a, b) for a in E for b in E
          if thread(a) is not None and thread(a) == thread(b) and evs[a]["idx"] < evs[b]["idx"]}
    mem = lambda e: evs[e]["kind"] in ("R", "W")
    poloc = {(a, b) for (a, b) in po if mem(a) and mem(b) and evs[a]["loc"] == evs[b]["loc"]}
    fr = {(r, w2) for (w, r) in rf for (w1, w2) in co if w1 == w}
    out = set()
    t = H.closure(n, poloc | rf | co | fr)
    if any((a, a) in t for a in E):
        out.add("scpl")
    strong_w = lambda e: evs[e]["kind"] == "W" and evs[e]["sem"] != "init"
    strong_r = lambda e: evs[e]["kind"] == "R"
    fence = lambda e: evs[e]["kind"] == "F"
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
    sw = set(S)
    for (a, w) in relp:
        for (r, b) in acqp:
            if (w, r) in rf and thread(w) != thread(r):
                sw.add((a, b))
    base = H.closure(n, po | sw)
    caus = set(base) | {(x, y) for (x, z) in rf for (z2, y) in base if z2 == z}
    fsc = lambda e: evs[e]["kind"] == "F" and evs[e]["sem"] == "sc"
    for (a, b) in caus:
        if (b, a) in fr:
            out.add("causFr")
        if (b, a) in rf:
            out.add("causRf")
        if (b, a) in co:
            out.add("coh")
        if fsc(a) and fsc(b) and (a, b) not in S:
            out.add("fsc")
    return out


def analyse(t):
    evs = H.parse_test(t)
    m = 1 << len(t["observables"])
    rows = []
    for rf, co, S in H.candidates(evs):
        rows.append((H.observables(t, evs, rf, co), violated(evs, rf, co, S)))
    def allowed(keep):
        return sorted({c for c, v in rows if not (v & set(keep))})
    full = allowed(AX)
    drop = {d: allowed([a for a in AX if a != d]) for d in AX}
    only = {d: allowed([d]) for d in AX}
    sole = {}
    for c, v in rows:
        if len(v) == 1:
            sole.setdefault(next(iter(v)), set()).add(c)
    # verifier's reference (unchanged): allowed codes and SC codes
    ve = V.parse(t)
    v_allowed = set()
    v_n = 0
    for rf, co, S, orders in V.executions(ve):
        v_n += 1
        if V.consistent(ve, rf, co, S) is None:
            v_allowed.add(V.code_of(t, ve, rf, orders))
    w = t["weak_code"]
    res = dict(
        name=t.get("name", t["id"]), antt=t.get("antt"), codes=m, weak_code=w, candidates=len(rows),
        allowed=full, herd_ref_allowed=sorted(H.allowed_codes(t)), my_ref_allowed=sorted(v_allowed),
        my_ref_candidates=v_n, sc=sorted(H.sc_codes(t)), my_ref_sc=sorted(V.sc_codes(t, ve)),
        drop_one_allowed=drop, only_one_allowed=only,
        weak_full=w in full,
        weak_drop_profile=[w in drop[d] for d in AX],
        weak_only_profile=[w in only[d] for d in AX],
        sole_violation_codes={k: sorted(v) for k, v in sole.items()},
        candidates_violating={a: sum(1 for c, v in rows if a in v) for a in AX},
        scpl_not_subsumed=sum(1 for c, v in rows if "scpl" in v and not (v & {"causFr", "causRf", "coh"})),
        fsc_without_causrf=sum(1 for c, v in rows if "fsc" in v and "causRf" not in v),
    )
    res["references_agree"] = (res["allowed"] == res["herd_ref_allowed"] == res["my_ref_allowed"]
                               and res["sc"] == res["my_ref_sc"] and res["candidates"] == v_n)
    return res


# ---- random search over small programs (evidence for the README's subsumption remarks) ----
INS = ["ld.rlx", "ld.acq", "st.rlx", "st.rel", "F.ar", "F.sc"]


def random_test(rng):
    nthr = rng.choice([2, 2, 3])
    threads, reg, vals = [], 0, {"x": 0, "y": 0}
    for _ in range(nthr):
        k = rng.choice([1, 2, 3, 3, 4])
        ins = []
        for _ in range(k):
            op = rng.choice(INS + ["F.sc"])
            loc = rng.choice("xy")
            if op.startswith("ld"):
                ins.append("r%d=%s %s" % (reg, op, loc)); reg += 1
            elif op.startswith("st"):
                vals[loc] += 1; ins.append("%s %s=%d" % (op, loc, vals[loc]))
            else:
                ins.append(op)
        threads.append("; ".join(ins))
    return dict(threads=threads)


def outcome(evs, rf, co):
    rv = tuple(sorted((r, evs[w]["val"]) for (w, r) in rf))
    fin = []
    for l in ("x", "y"):
        ws = [e for e in range(len(evs)) if evs[e]["kind"] == "W" and evs[e]["loc"] == l]
        fin.append([evs[w]["val"] for w in ws if not any((w, w2) in co for w2 in ws)][0])
    return rv + tuple(fin)


def random_search(count, seed, cap=4000):
    rng = random.Random(seed)
    stats = dict(tests=0, skipped_large=0, candidates=0, scpl_not_subsumed=0, fsc_without_causrf=0,
                 fsc_without_causrf_tests_with_le1_fsc_per_thread=0,
                 tests_with_2fsc_in_a_thread=0, outcome_sets_changed_by_dropping={a: 0 for a in AX},
                 example_changed={})
    t0 = time.time()
    while stats["tests"] < count:
        t = random_test(rng)
        evs = H.parse_test(t)
        n_c = 1
        reads = [e for e in range(len(evs)) if evs[e]["kind"] == "R"]
        for r in reads:
            n_c *= sum(1 for w in range(len(evs)) if evs[w]["kind"] == "W" and evs[w]["loc"] == evs[r]["loc"])
        for l in "xy":
            k = sum(1 for e in evs if e["kind"] == "W" and e["loc"] == l and e["sem"] != "init")
            for i in range(2, k + 1):
                n_c *= i
        f = sum(1 for e in evs if e["kind"] == "F" and e["sem"] == "sc")
        for i in range(2, f + 1):
            n_c *= i
        if n_c > cap:
            stats["skipped_large"] += 1
            continue
        stats["tests"] += 1
        per_thr = {}
        for e in evs:
            if e["kind"] == "F" and e["sem"] == "sc":
                per_thr[e["tid"]] = per_thr.get(e["tid"], 0) + 1
        two = any(v >= 2 for v in per_thr.values())
        stats["tests_with_2fsc_in_a_thread"] += int(two)
        rows = []
        for rf, co, S in H.candidates(evs):
            v = violated(evs, rf, co, S)
            rows.append((outcome(evs, rf, co), v))
            stats["candidates"] += 1
            if "scpl" in v and not (v & {"causFr", "causRf", "coh"}):
                stats["scpl_not_subsumed"] += 1
            if "fsc" in v and "causRf" not in v:
                stats["fsc_without_causrf"] += 1
                if not two:
                    stats["fsc_without_causrf_tests_with_le1_fsc_per_thread"] += 1
        full = {o for o, v in rows if not v}
        for d in AX:
            keep = set(AX) - {d}
            got = {o for o, v in rows if not (v & keep)}
            if got != full:
                stats["outcome_sets_changed_by_dropping"][d] += 1
                stats["example_changed"].setdefault(d, t["threads"])
    stats["seconds"] = round(time.time() - t0, 1)
    stats["seed"] = seed
    return stats


def main():
    out = sys.argv[1]
    cat = json.load(open(H.CAT))
    res = dict(agent="cc-opus55-gpu-mm-f6", axioms_order=AX, new_tests=[analyse(t) for t in NEW_TESTS],
               catalogue=[analyse(t) for t in cat["tests"]])
    for r in res["new_tests"] + res["catalogue"]:
        print("%-12s cand=%2d full=%s herd=%s my=%s sc=%s agree=%s weak=%d full=%s drop%s=%s only=%s scplNS=%d fscNoRf=%d" % (
            r["name"], r["candidates"], r["allowed"], r["herd_ref_allowed"] == r["allowed"],
            r["my_ref_allowed"] == r["allowed"], r["sc"], r["references_agree"], r["weak_code"], r["weak_full"],
            AX, r["weak_drop_profile"], r["weak_only_profile"], r["scpl_not_subsumed"], r["fsc_without_causrf"]))
    if len(sys.argv) > 3:
        res["random_search"] = random_search(int(sys.argv[2]), int(sys.argv[3]))
        print("random search:", json.dumps(res["random_search"]))
    res["all_references_agree"] = all(r["references_agree"] for r in res["new_tests"] + res["catalogue"])
    json.dump(res, open(out, "w"), indent=1)
    print("ALL_REFERENCES_AGREE", res["all_references_agree"])


if __name__ == "__main__":
    main()
