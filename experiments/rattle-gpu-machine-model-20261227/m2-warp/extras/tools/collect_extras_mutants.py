# SPDX-License-Identifier: Apache-2.0
# Reads extras/corollaries-mutants/manifest.json and each mNN/check.txt and writes receipts/v2/extras_mutants.json.
# A mutant counts as REJECTED only if the checker refused it (exit 1) and its first error lies in the declaration
# that the mutant targets (for a definition mutant: the first theorem that uses the changed definition).
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EXTRAS = os.path.dirname(HERE)
M2 = os.path.dirname(EXTRAS)
D = os.path.join(EXTRAS, "corollaries-mutants")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(M2, "receipts", "v2", "extras_mutants.json")
CX = sys.argv[2] if len(sys.argv) > 2 else None
man = json.load(open(os.path.join(D, "manifest.json"), encoding="utf-8"))
cx = json.load(open(CX, encoding="utf-8"))["counterexamples"] if CX else {}
diag = re.compile(r"^(src/[A-Za-z]+\.antt):(\d+):(\d+): (?!warning)(.*)$")
sig = re.compile(r"^(?:unfoldable )?(?:pub )?([A-Za-z_][A-Za-z0-9_\-]*) :")
def decl_at(src_path, line_no):
    """the declaration whose signature is the last one at or above line_no (1-based)"""
    name = None
    for i, line in enumerate(open(src_path, encoding="utf-8").read().splitlines(), 1):
        if i > line_no: break
        g = sig.match(line)
        if g: name = g.group(1)
    return name
summ = re.compile(r"^(src/[A-Za-z]+\.antt): (\d+) declaration\(s\) admitted(.*)$")
def parse_summary(rest):
    g = lambda pat: (int(re.search(pat, rest).group(1)) if re.search(pat, rest) else 0)
    return {"rejected": g(r"(\d+) rejected"), "holes": g(r"(\d+) with holes"),
            "module_loaded_from_cache": "loaded from the cache" in rest,
            "declarations_from_cache_on_trust": g(r"(\d+) from the cache ON TRUST")}
rows, n_rej = [], 0
for m in man["mutants"]:
    p = os.path.join(D, m["id"], "check.txt")
    txt = open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
    rc = None
    mm = re.search(r"ANTT_CHECK_RC=(\d+)", txt)
    if mm: rc = int(mm.group(1))
    cmd = next((l[len("command: "):] for l in txt.splitlines() if l.startswith("command: ")), None)
    first = None; first_decl = None; named = None; first_file = None
    for line in txt.splitlines():
        g = diag.match(line)
        if g:
            first = line[:400]
            first_file = g.group(1)
            d = re.search(r"in `([^`]+)`", line)
            named = d.group(1) if d else None
            first_decl = decl_at(os.path.join(D, m["id"], g.group(1)), int(g.group(2)))
            break
    sums = {g.group(1): dict(admitted=int(g.group(2)), **parse_summary(g.group(3)))
            for g in (summ.match(l) for l in txt.splitlines()) if g}
    th = sums.get("src/GpuWarp.antt", {})
    theory_ok = th.get("admitted") == 191 and th.get("rejected") == 0 and th.get("holes") == 0
    at_target = first_decl == m["target"] and first_file == "src/Corollaries.antt"
    rejected = rc == 1 and at_target
    n_rej += 1 if rejected else 0
    rows.append({"id": m["id"], "target": m["target"], "kind": m["kind"], "what": m["what"], "why_false": m["why_false"],
                 "counterexample_values": cx.get(m["id"]), "edits": m["edits"], "command": cmd, "exit": rc,
                 "verdict": "REJECTED" if rejected else ("REFUSED_ELSEWHERE" if rc == 1 else "NOT_REJECTED"),
                 "first_error": first, "first_error_declaration": first_decl, "declaration_named_in_message": named,
                 "first_error_at_target": at_target,
                 "theory_copy_191_admitted_0_rejected": theory_ok,
                 "theory_copy_loaded_from_shared_cache": th.get("module_loaded_from_cache"),
                 "unchanged_corollaries_from_cache_on_trust": sums.get("src/Corollaries.antt", {}).get("declarations_from_cache_on_trust"),
                 "per_file": sums,
                 "corollaries_sha256": m["corollaries_sha256"], "theory_copy_sha256": m["theory_copy_sha256"]})
targets = sorted({r["target"] for r in rows})
per_target = {t: sum(1 for r in rows if r["target"] == t and r["verdict"] == "REJECTED") for t in targets}
res = {"schema": "cc-gpu-machine-model.m2.extras-mutants.v1", "base_project": man["base_project"],
       "base_corollaries_sha256": man["base_corollaries_sha256"], "theory_copy_sha256": man["theory_copy_sha256"],
       "cache": "all mutants were checked one after another, through one gate slot, in one cache folder that was empty "
                "at the start of the run (see each mutant's command); the corollaries' receipt cache was not used. m01 "
                "checked everything; from m02 on antt loads the unchanged theory copy and the unchanged corollaries from "
                "that cache on trust, as its output says, while the mutated declaration is elaborated afresh and refused "
                "(first_error). Sharing cannot make a false statement pass: entries are keyed by content and no mutated "
                "declaration was ever admitted.",
       "rule": "REJECTED = antt check exit 1 with the first error inside the targeted declaration; each mutant is a false "
               "statement or a wrong definition (why_false gives a counterexample, counterexample_values its evaluation by "
               "extras/tools/check_mutant_counterexamples.py, a transcription of the GpuWarp definitions)",
       "total": len(rows), "rejected": n_rej, "rejected_per_target": per_target,
       "every_target_has_at_least_2_rejected": all(v >= 2 for v in per_target.values()), "mutants": rows}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, indent=1, ensure_ascii=False); f.write("\n")
print(json.dumps({"total": res["total"], "rejected": n_rej, "per_target": per_target,
                  "not_rejected": [r["id"] for r in rows if r["verdict"] != "REJECTED"]}))
