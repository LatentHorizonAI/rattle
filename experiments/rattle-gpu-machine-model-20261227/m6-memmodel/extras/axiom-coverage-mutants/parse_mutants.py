#!/usr/bin/env python3
"""Reads the combined check log of extras/axiom-coverage-mutants/check and writes the receipt.
usage: python3 -I parse_mutants.py CHECK_LOG OUT.json"""
import json, re, sys
H = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/extras/axiom-coverage-mutants"
log = open(sys.argv[1], encoding="utf-8", errors="replace").read()
plan = json.load(open(H + "/mutants_plan.json", encoding="utf-8"))
lines = log.splitlines()
def summary(mod):
    for l in lines:
        mm = re.match(r"^src/%s\.antt: (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes" % mod, l)
        if mm:
            return tuple(int(x) for x in mm.groups())
    return None
def errors(mod):
    return [l for l in lines if l.startswith("src/%s.antt:" % mod) and re.match(r"^src/%s\.antt:\d+:\d+: " % mod, l)]
base = {m: summary(m) for m in ("GpuMemoryModel", "AxiomCoverage", "ScplSubsumed")}
out = []
for r in plan["mutants"]:
    s = summary(r["check_module"])
    errs = errors(r["check_module"])
    first = errs[0] if errs else ""
    names_thm = ("`%s`" % r["theorem"]) in first
    kind = re.match(r"^src/\S+:\d+:\d+: (\w+)", first)
    rejected = bool(s and s[1] >= 1)
    status = "REJECTED" if rejected and names_thm and kind and kind.group(1) not in ("Parse", "Syntax", "Scope") else ("REJECTED_OTHER" if rejected else "SURVIVED")
    rr = dict(r)
    rr.update(status=status, admitted=s[0] if s else None, rejected=s[1] if s else None, holes=s[2] if s else None,
              first_error_line=first[:600], error_kind=kind.group(1) if kind else None, error_names_mutated_theorem=names_thm)
    out.append(rr)
res = dict(agent="cc-opus55-gpu-mm-f6", what="statement mutants of every theorem of extras/axiom-coverage (AxiomCoverage, ScplSubsumed)",
           check_log=sys.argv[1], unchanged_modules=base,
           total=len(out), rejected=sum(1 for r in out if r["status"] == "REJECTED"),
           rejected_other=[r["id"] for r in out if r["status"] == "REJECTED_OTHER"],
           survived=[r["id"] for r in out if r["status"] == "SURVIVED"],
           theorems=plan["theorems"], theorems_with_fewer_than_two=plan["missing_two"], mutants=out)
json.dump(res, open(sys.argv[2], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("total", res["total"], "rejected", res["rejected"], "other", res["rejected_other"], "survived", res["survived"], "base", base)
