#!/usr/bin/env python3
"""Replacement mutants m233-m236 (agent cc-opus55-gpu-mm-f6).

In the first run, m003-m006 (statement mutants of judgeSel-sound and judgeSel-complete) were rejected for
the wrong reason: restated in a separate module, the unchanged proofs name the fields of the record Sel,
which are private to AxiomCoverage (a Scope error), so they did not test the mutated statements. These four
make the SAME edits in a full copy of AxiomCoverage.antt, where the fields are in scope.
usage: python3 -I make_mutants_b.py gen          (writes m233-m236 and check-b/; refuses to overwrite)
       python3 -I make_mutants_b.py parse LOG     (writes mutants_b_result.json)"""
import json, os, re, sys
H = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/extras"
SRC = H + "/axiom-coverage/src"
OUT = H + "/axiom-coverage-mutants"
plan = json.load(open(OUT + "/mutants_plan.json", encoding="utf-8"))
old = [m for m in plan["mutants"] if m["id"] in ("m003", "m004", "m005", "m006")]
AC = open(SRC + "/AxiomCoverage.antt", encoding="utf-8").read()
def gen():
    if os.path.exists(OUT + "/check-b"):
        sys.exit("check-b exists; refusing to overwrite")
    rows = []
    for k, m in enumerate(old, 233):
        mid = "m%03d" % k
        lines = AC.splitlines()
        idx = [i for i, l in enumerate(lines) if l == m["original_statement"]]
        assert len(idx) == 1, m["id"]
        lines[idx[0]] = m["mutated_statement"]
        text = "-- %s: statement mutant of AxiomCoverage.%s in a full copy of the module (replaces %s: %s)\n" % (mid, m["theorem"], m["id"], m["why_wrong"]) + "\n".join(lines) + "\n"
        os.makedirs(OUT + "/" + mid)
        open(OUT + "/" + mid + "/mutant.antt", "w", encoding="utf-8").write(text)
        rec = dict(m); rec.update(id=mid, replaces=m["id"], file=mid + "/mutant.antt", check_module="M%03d" % k, form="full copy of AxiomCoverage")
        json.dump(rec, open(OUT + "/" + mid + "/mutation.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        rows.append(rec)
    c = OUT + "/check-b"
    os.makedirs(c + "/src")
    open(c + "/antt-project.json", "w").write(open(H + "/axiom-coverage/antt-project.json").read())
    for f in ("GpuMemoryModel.antt", "AxiomCoverage.antt", "ScplSubsumed.antt"):
        os.link(SRC + "/" + f, c + "/src/" + f)
    for r in rows:
        os.link(OUT + "/" + r["file"], c + "/src/" + r["check_module"] + ".antt")
    open(c + "/src/Lib.antt", "w").write("pub mod GpuMemoryModel\npub mod AxiomCoverage\npub mod ScplSubsumed\n" + "".join("pub mod %s\n" % r["check_module"] for r in rows))
    json.dump(dict(mutants=rows), open(OUT + "/mutants_plan_b.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("written", [r["id"] for r in rows])
def parse(logp):
    log = open(logp, encoding="utf-8", errors="replace").read().splitlines()
    rows = json.load(open(OUT + "/mutants_plan_b.json", encoding="utf-8"))["mutants"]
    out = []
    for r in rows:
        mod = r["check_module"]
        s = [tuple(int(x) for x in mm.groups()) for l in log for mm in [re.match(r"^src/%s\.antt: (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes" % mod, l)] if mm]
        errs = [l for l in log if re.match(r"^src/%s\.antt:\d+:\d+: " % mod, l)]
        first = next((l for l in errs if "in `%s`" % r["theorem"] in l and "DependsOnUnadmitted" not in l), errs[0] if errs else "")
        kind = re.match(r"^src/\S+:\d+:\d+: (\w+)", first)
        ok = bool(s and s[0][1] >= 1 and kind and kind.group(1) not in ("Parse", "Syntax", "Scope") and ("`%s`" % r["theorem"]) in first)
        rr = dict(r); rr.update(status="REJECTED" if ok else ("REJECTED_OTHER" if s and s[0][1] >= 1 else "SURVIVED"),
                                admitted=s[0][0] if s else None, rejected=s[0][1] if s else None, first_error_line=first[:600],
                                error_kind=kind.group(1) if kind else None, error_names_mutated_theorem=("`%s`" % r["theorem"]) in first)
        out.append(rr)
    json.dump(dict(check_log=logp, mutants=out), open(OUT + "/mutants_b_result.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print([(r["id"], r["status"], r["error_kind"]) for r in out])
if __name__ == "__main__":
    gen() if sys.argv[1] == "gen" else parse(sys.argv[2])
