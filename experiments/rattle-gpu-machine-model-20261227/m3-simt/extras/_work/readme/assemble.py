#!/usr/bin/env python3
# Assemble the revised README.md of m3-simt from README_v1.md, the static edits and the receipts.
import hashlib, json, re, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import edits1, edits2, edits3  # noqa: F401  (they fill edits1.EDITS)
from sections import INDEP, CHANGES

M = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m3-simt")
V = M / "receipts" / "v2"
README, V1 = M / "README.md", M / "README_v1.md"
if not V1.exists():
    shutil.copyfile(README, V1)
text = V1.read_text(encoding="utf-8")
for old, new in edits1.EDITS:
    n = text.count(old)
    if n != 1:
        sys.exit(f"edit text found {n} times: {old[:80]!r}")
    text = text.replace(old, new)

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

rc = (V / "review_check.txt").read_text(encoding="utf-8")
rd = (V / "review_dual_kernel.txt").read_text(encoding="utf-8")
assert re.search(r"^ANTT_CHECK_RC=0$", rc, re.M) and re.search(r"^ANTT_CORE_DUAL_RC=0$", rd, re.M)
RC_DECL = re.search(r"src/SimtReview\.antt: (\d+) declaration\(s\) admitted, 0 rejected, 0 with holes", rc).group(1)
RC_ALL = re.search(r"library `gpumodel`: 3 module\(s\), (\d+) declaration\(s\) admitted, 0 not", rc).group(1)
RC_NATIVE = re.search(r"it answered in the checks of (\d+) kernel item", rc).group(1)
RD_MODS = re.search(r"(\d+) modules checked", rd).group(1)
RD_ITEMS = re.search(r"checked: (\d+) items", rd).group(1)
RD_NATIVE = re.search(r"items that took an answer from native code: (\d+)", rd).group(1)
em = json.loads((V / "extras_mutants.json").read_text(encoding="utf-8"))
cm = json.loads((V / "crate_mutants_adapted.json").read_text(encoding="utf-8"))
fill = {"RC_NATIVE": RC_NATIVE, "RD_NATIVE": f"{int(RD_NATIVE):,}", "RD_ITEMS": f"{int(RD_ITEMS):,}",
        "RM_REJ": str(em["rejected"]), "RM_TOT": str(em["total"]),
        "CM_REJ": str(cm["rejected"]), "CM_TOT": str(cm["total"]),
        "TRUST_COUNTS": f"theory: 939 items in `antt check`, 1,258 of 6,142 in `antt-core`; review lemmas: "
                        f"{RC_NATIVE} and {int(RD_NATIVE):,} of {int(RD_ITEMS):,}"}

REVIEW_HOW = json.loads((Path(__file__).resolve().parent / "review_how.json").read_text(encoding="utf-8"))
CRATE_HOW = json.loads((Path(__file__).resolve().parent / "crate_how.json").read_text(encoding="utf-8"))

def esc(s):
    return s.replace("|", "\\|")

rows = []
for m in em["mutants"]:
    how = REVIEW_HOW.get(m["id"], "AUTO")
    if how == "AUTO":                       # no curated text yet: the checker's own first error line
        how = "first error: " + m["first_error_line"].replace("`", "'")[:300]
    rows.append(f"| {m['id']} | `{m['target']}` | {esc(m['what'])} | {esc(how)} | "
                f"{m['verdict']} (exit {m['exit_code']}) |")
review_sec = ("### Review mutants (`extras/review-mutants/`, `receipts/v2/extras_mutants.json`)\n\n"
              f"{em['rejected']} of {em['total']} deliberately wrong variants of the review lemmas are REJECTED, each with its "
              "target among the refused declarations. Each `mNN/` is a copy of `extras/review` with one edit of "
              "`src/SimtReview.antt`; m01 to m16 were checked in one gate slot and m17 (added later) in a second one, all with one shared cache (the frozen theory is "
              "checked once and reused; a mutated module is always checked afresh). `omega` reports values of its "
              "atoms, which need not be a realizable state; where it matters the table says so.\n\n"
              "| id | theorem | wrong variant | how the checker refused it | verdict |\n|---|---|---|---|---|\n"
              + "\n".join(rows))
crows = []
for m in cm["mutants"]:
    cx = "; ".join(f"({', '.join(hex(a) if a > 9 else str(a) for a in c['input'])}): body {c['mutant_body_value']}, "
                   f"proved library {c['proved_library_value']}" for c in m["counterexamples"] if c["differs"])
    crows.append(f"| {m['id']} | {m['builder_mutant']} | `{m['export']}` | {esc(CRATE_HOW[m['id']]['proof'])} | "
                 f"{esc(CRATE_HOW[m['id']]['refusal'])} | {esc(cx)} | {m['verdict']} (exit {m['exit_code']}) |")
crate_sec = ("### Adapted crate mutants (`extras/crate-mutants-adapted/`, `receipts/v2/crate_mutants_adapted.json`)\n\n"
             f"{cm['rejected']} of {cm['total']} REJECTED at the theorem stage (`tools/build_crate.py --upto theorem`). Each "
             "keeps the builder's wrong body exactly and changes only that export's proof in `Lib.antt`; the other "
             "exports' proofs are unchanged. The model values in the last column come from the proved library "
             "`runs/final/gpu_mm_simt_proved.so`.\n\n"
             "| id | builder mutant | export | adapted proof | where and how the checker refused it | counterexample | verdict |\n"
             "|---|---|---|---|---|---|---|\n" + "\n".join(crows))
fill["REVIEW_MUTANT_SECTION"] = review_sec
fill["CRATE_MUTANT_SECTION"] = crate_sec
for k, v in fill.items():
    text = text.replace("{{" + k + "}}", v)
changes = CHANGES
for k, v in fill.items():
    changes = changes.replace("{{" + k + "}}", v)

status_old = "| native test (`python3 -I`) | 5,349,302 cases, 0 mismatches; 4,000 warp simulations, 0 lane mismatches | `receipts/native_test.json` |\n"
assert text.count(status_old) == 1
status_new = status_old + (
    f"| review lemmas `extras/review` (7 new `pub` theorems and 6 helper lemmas over the unchanged theory), fresh cache, then `antt-core --kernel both` | "
    f"`SimtReview.antt`: {RC_DECL} declarations admitted, 0 rejected, 0 holes ({RC_ALL} in the library, the theory's 174 included); "
    f"{int(RD_ITEMS):,} kernel items checked by both kernels in {RD_MODS} modules; `ANTT_CORE_DUAL_RC=0` | "
    "`receipts/v2/review_check.txt`, `receipts/v2/review_dual_kernel.txt` |\n"
    f"| review mutants (`extras/review-mutants`) | {em['rejected']} of {em['total']} REJECTED | `receipts/v2/extras_mutants.json` |\n"
    f"| adapted crate mutants m11a, m12a, m15a, m17a (`extras/crate-mutants-adapted`) | {cm['rejected']} of {cm['total']} REJECTED, each at the false equation | `receipts/v2/crate_mutants_adapted.json` |\n"
    "| independent verification (another agent) | rebuild byte-identical, dual kernel passed, 10 of 10 extra mutants rejected, native re-test 0 mismatches | `verify/` (section below) |\n")
text = text.replace(status_old, status_new)

anchor = "## Files and receipts (sha256)"
assert text.count(anchor) == 1
text = text.replace(anchor, INDEP + "\n" + changes + "\n" + anchor)

last_row = "| `receipts/native_test.json` | `5d58a0a11a8cb358cc0b2298df2bcdd63725951d55e23f66e19e85b5e6cd5307` |\n"
assert text.count(last_row) == 1
new_files = ["extras/review/antt-project.json", "extras/review/src/Lib.antt", "extras/review/src/GpuSimt.antt",
             "extras/review/src/SimtReview.antt", "extras/review/make_receipts.sh",
             "extras/review-mutants/run_mutants.py", "extras/crate-mutants-adapted/run_crate_mutants.py",
             "receipts/v2/review_theory_sha256.txt", "receipts/v2/review_check.txt",
             "receipts/v2/review_dual_kernel.txt", "receipts/v2/extras_mutants.json",
             "receipts/v2/crate_mutants_adapted.json", "README_v1.md"]
extra = "".join(f"| `{f}` | `{sha(M / f)}` |\n" for f in new_files)
text = text.replace(last_row, last_row + extra)
text = text.replace("""`runs/final/gpu_mm_simt_proved.so` is the library the build receipt names (`library_sha256` =""",
"""Added after review (the first twelve rows are unchanged): the review project and its byte copy of the
theory, the scripts of this revision, its receipts, and the README before this revision.
`runs/final/gpu_mm_simt_proved.so` is the library the build receipt names (`library_sha256` =""")
left = re.findall(r"\{\{[A-Z_]+\}\}", text)
if left:
    sys.exit(f"unfilled placeholders: {left}")
README.write_text(text, encoding="utf-8")
print(json.dumps({"readme_bytes": len(text.encode('utf-8')), "edits": len(edits1.EDITS),
                  "review": [RC_DECL, RC_ALL, RC_NATIVE, RD_MODS, RD_ITEMS, RD_NATIVE],
                  "mutants": [em["rejected"], em["total"], cm["rejected"], cm["total"]]}))
