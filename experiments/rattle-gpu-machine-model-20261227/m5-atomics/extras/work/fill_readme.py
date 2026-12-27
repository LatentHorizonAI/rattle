#!/usr/bin/env python3
# Scratch: fill the placeholders of README_draft.md from the review receipts and sources, write ../../README.md,
# then write ../../receipts/v2/SHA256SUMS (new files + the new README). Refuses if a placeholder stays open.
import hashlib, json, os, re, sys
M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics"
W = os.path.join(M, "extras", "work")
R = os.path.join(M, "receipts", "v2")
P = os.path.join(M, "extras", "slots_census")
def sha(p):
    with open(p, "rb") as f: return hashlib.sha256(f.read()).hexdigest()
text = open(os.path.join(W, "README_draft.md"), encoding="utf-8").read()
chk = open(os.path.join(R, "extras_check.txt"), encoding="utf-8").read()
dual = open(os.path.join(R, "extras_dual_kernel.txt"), encoding="utf-8").read()
mut = json.load(open(os.path.join(R, "extras_mutants.json"), encoding="utf-8"))
assert "ANTT_CHECK_RC=0" in chk and "ANTT_CORE_DUAL_RC=0" in dual
per = dict(re.findall(r"^src/(\w+)\.antt: (\d+) declaration\(s\) admitted, 0 rejected, 0 with holes", chk, re.M))
tot = re.search(r"library `gpumodel`: (\d+) module\(s\), (\d+) declaration\(s\) admitted, 0 not", chk)
assert per.get("GpuAtomics") == "119", per
items = re.findall(r"^checked: (\d+) items", dual, re.M)
nat = re.findall(r"items that took an answer from native code: (\d+)", dual)
kern = re.findall(r"^kernel: (\w+)", dual, re.M)
assert kern == ["new", "proved"] and len(set(items)) == 1 and len(set(nat)) == 1, (kern, items, nat)
new = int(per["Slots"]) + int(per["Census"])
assert int(tot.group(2)) == 119 + new
nthm = 0
for f in ("Slots.antt", "Census.antt"):
    nthm += len(re.findall(r"^pub \w+ :", open(os.path.join(P, "src", f), encoding="utf-8").read(), re.M))
ms = mut["mutants"]
assert mut["total"] == mut["rejected"] == mut["target_refused"], (mut["total"], mut["rejected"], mut["target_refused"])
vals = {
    "X_DECL": tot.group(2), "X_NEW": str(new), "X_ITEMS": items[0], "X_NATIVE": nat[0],
    "MUT_TOTAL": str(mut["total"]), "MUT_REJ": str(mut["rejected"]), "MUT_TARGET": str(mut["target_refused"]),
    "MUT_SLOTS": str(sum(1 for m in ms if m["file"] == "src/Slots.antt")),
    "MUT_CENSUS": str(sum(1 for m in ms if m["file"] != "src/Slots.antt")),
    "N_THM": str(nthm),
}
def line_of(mod, name):
    lines = open(os.path.join(P, "src", mod + ".antt"), encoding="utf-8").read().split("\n")
    hits = [i + 1 for i, l in enumerate(lines) if l.startswith("pub " + name + " :")]
    assert len(hits) == 1, (mod, name, hits)
    return str(hits[0])
text = re.sub(r"⟦L:(\w+):(\w+)⟧", lambda m: line_of(m.group(1), m.group(2)), text)
new_files = [
    "README_v1.md",
    "extras/slots_census/antt-project.json", "extras/slots_census/src/Lib.antt",
    "extras/slots_census/src/GpuAtomics.antt", "extras/slots_census/src/Slots.antt", "extras/slots_census/src/Census.antt",
    "extras/slots_census-mutants/mutants_extras.py", "extras/slots_census-mutants/mutants_extras_v1.py",
    "extras/run_review_checks.sh",
    "receipts/v2/theory_copy_sha256.txt", "receipts/v2/extras_check.txt", "receipts/v2/extras_dual_kernel.txt",
    "receipts/v2/extras_mutants.json", "receipts/v2/extras_mutants_run.txt",
    "receipts/v2/extras_mutants_first_extract.json", "receipts/v2/extras_mutants_reextract.txt",
]
rows = "\n".join(f"| `{f}` | `{sha(os.path.join(M, f))}` |" for f in new_files)
vals["HASH_ROWS"] = rows
for k, v in vals.items():
    text = text.replace("⟦" + k + "⟧", v)
left = re.findall(r"⟦[^⟧]*⟧", text)
if left:
    sys.exit("open placeholders: " + ", ".join(sorted(set(left))))
open(os.path.join(M, "README.md"), "w", encoding="utf-8").write(text)
with open(os.path.join(R, "SHA256SUMS"), "w") as f:
    for p in new_files + ["README.md"]:
        f.write(f"{sha(os.path.join(M, p))}  {p}\n")
print(json.dumps(vals | {"HASH_ROWS": len(new_files)}, indent=1))
