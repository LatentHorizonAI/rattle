#!/usr/bin/env python3
"""Writes README.md from the receipts (hashes and counts are read from the files, not typed)."""
import hashlib, json, os
H = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel"
def sha(p):
    return hashlib.sha256(open(os.path.join(H, p), "rb").read()).hexdigest()
br = json.load(open(H + "/runs/final/build_receipt.json"))
mu = json.load(open(H + "/receipts/mutants.json"))
nt = json.load(open(H + "/receipts/native_test.json"))
dk = open(H + "/receipts/dual_kernel.txt").read()
dk_ok = "ANTT_CORE_DUAL_RC=0" in dk and "ANTT_CHECK_RC=0" in dk
adm = [l for l in dk.splitlines() if l.startswith("src/Lib.antt:") and "admitted" in l]
items = [l for l in dk.splitlines() if l.startswith("checked:")]
lib = H + "/runs/final/gpu_mm_memmodel_proved.so"
files = ["GpuMemoryModel.antt", "memmodel.rt", "Lib.antt", "SpecLib.antt", "crate.json",
         "theory_head.antt", "gen_tests.py", "herd_ref.py", "test_native.py", "mutants.py", "make_readme.py",
         "receipts/dual_kernel.txt", "receipts/mutants.json", "receipts/native_test.json",
         "runs/final/build_receipt.json", "runs/final/gpu_mm_memmodel_proved.so"]
rows = []
for t in nt["per_test"]:
    e = [x for x in nt["expected_weak_verdicts"] if x["id"] == t["id"]][0]
    rows.append("| %d | %s | %d | %s | %s | %s | %s | %d |" % (
        t["id"], t["name"], e["weak_code"], e["expected"], "allowed" if e["oracle"] == 1 else "forbidden",
        t["reference_allowed_codes"], t["sc_codes"], t["candidates"]))
mut_rows = []
for m in mu["mutants"]:
    fe = m["first_error_line"].replace("|", "/")
    if len(fe) > 150:
        fe = fe[:150] + " ..."
    mut_rows.append("| %s | %s | %s | %s | %d | %s |" % (m["id"], m["kind"], m["description"].replace("|", "/"), m["status"], m["exit_code"], fe))
T = open(H + "/README.template.md").read()
T = T.replace("@@VERDICT_ROWS@@", "\n".join(rows))
T = T.replace("@@MUTANT_ROWS@@", "\n".join(mut_rows))
T = T.replace("@@MUT_TOTAL@@", str(mu["total"])).replace("@@MUT_REJECTED@@", str(mu["rejected"]))
T = T.replace("@@NT_CASES@@", str(nt["cases"])).replace("@@NT_MISMATCHES@@", str(nt["mismatches"]))
T = T.replace("@@LIB_SHA@@", br["library_sha256"] or "").replace("@@BUILD_STATUS@@", br["status"])
T = T.replace("@@FORBIDDEN@@", json.dumps(br["forbidden_token_scan"]))
T = T.replace("@@DK_STATUS@@", "passed (ANTT_CHECK_RC=0, ANTT_CORE_DUAL_RC=0)" if dk_ok else "NOT PASSED")
T = T.replace("@@DK_ADMITTED@@", adm[0] if adm else "").replace("@@DK_ITEMS@@", items[0] if items else "")
T = T.replace("@@HASHES@@", "\n".join("| `%s` | `%s` |" % (f, sha(f)) for f in files))
open(H + "/README.md", "w").write(T)
print("README.md written;", len(rows), "tests,", len(mut_rows), "mutants")
