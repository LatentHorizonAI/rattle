#!/usr/bin/env python3
"""Verifier's own wrong bodies for the m6 oracle (cc-opus55-gpu-mm-v6). Each is a copy in
verify/mutants/vNN/ with one recorded edit; each must be REJECTED by build_crate.py --upto theorem."""
import json, os, re, shutil, subprocess, sys, time
SRC = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel"
V = SRC + "/verify"
W = "/mnt/geth-vol1/cc-gpu-machine-model-20261227"
RT = "memmodel.rt"; TH = "GpuMemoryModel.antt"
M = [
 ("v01", "allowed: out-of-range / unknown sentinel 0 instead of 2", [
   (RT, "    } else {\n        2\n    }", "    } else {\n        0\n    }", 1)]),
 ("v02", "allowed: bit k read as (mask / (k+1)) % 2 instead of (mask >> k) % 2 (same for k = 0, 1)", [
   (RT, "(mask_of(test_id) >> code) % 2", "(mask_of(test_id) / (code + 1)) % 2", 1)]),
 ("v03", "weak_code: unknown-id sentinel 0 instead of 4294967295", [
   (RT, "        4294967295\n", "        0\n", 1)]),
 ("v04", "outcome_count: WRC+rel+acq (id 14) reports 4 outcome codes instead of 8", [
   (RT, "{\n    count_of(test_id)\n}", "{\n    if test_id == 14 {\n        4\n    } else {\n        count_of(test_id)\n    }\n}", 1)]),
 ("v05", "allowed: whole shifted mask returned, the % 2 bit mask dropped", [
   (RT, "(mask_of(test_id) >> code) % 2", "mask_of(test_id) >> code", 1)]),
 ("v06", "consistent lie in table and oracle: tmask 14 and mask_of(14) both 255 (WRC+rel+acq weak code 3 'allowed'); only the theory's table theorem can catch it", [
   (TH, "cond (eqb t 14) 247", "cond (eqb t 14) 255", 1),
   (RT, "if t == 14 {\n        247\n", "if t == 14 {\n        255\n", 1)]),
]
def first_error(text):
    for line in text.splitlines():
        if re.match(r"^error", line) or re.match(r"\s*src/Lib\.antt:\d+:\d+: ", line) or re.match(r"\s*\S+\.(antt|rt):\d+:\d+", line):
            return line.strip()[:400]
    for line in text.splitlines():
        if re.search(r"(error|Error|TypeMismatch|goal|fails|refused)", line) and "warning" not in line:
            return line.strip()[:400]
    return ""
out = []
only = sys.argv[1:] 
for mid, desc, edits in M:
    if only and mid not in only: continue
    d = os.path.join(V, "mutants", mid)
    if os.path.exists(d):
        print("exists:", d); continue
    os.makedirs(d)
    for f in ("crate.json", "SpecLib.antt", "Lib.antt", TH, RT):
        shutil.copy(os.path.join(SRC, f), os.path.join(d, f))
    recs = []
    for f, old, new, cnt in edits:
        p = os.path.join(d, f); s = open(p).read(); c = s.count(old)
        if c != cnt: raise SystemExit("%s: expected %d of %r in %s, found %d" % (mid, cnt, old, f, c))
        s = s.replace(old, new); open(p, "w").write(s)
        recs.append({"file": f, "old": old, "new": new, "occurrences": c})
    cmd = ["python3", W + "/tools/build_crate.py", d, d + "/run", "--upto", "theorem"]
    t0 = time.time(); r = subprocess.run(cmd, capture_output=True, text=True)
    text = r.stdout + "\n" + r.stderr
    for fn in ("theorem.stderr", "theorem.stdout", "bodies.stderr", "typing.stderr"):
        q = os.path.join(d, "run", fn)
        if os.path.exists(q): text += "\n[" + fn + "]\n" + open(q).read()
    open(os.path.join(d, "check.log"), "w").write(text)
    st = "GATE_TIMEOUT" if r.returncode == 75 else ("REJECTED" if r.returncode != 0 else "SURVIVED")
    rec = {"id": mid, "description": desc, "edits": recs, "command": " ".join(cmd), "exit_code": r.returncode,
           "status": st, "first_error_line": first_error(text), "elapsed_s": round(time.time() - t0, 1)}
    print(mid, st, r.returncode, rec["first_error_line"][:200], flush=True)
    out.append(rec)
prev = []
rp = os.path.join(V, "mutants.json")
if os.path.exists(rp): prev = json.load(open(rp)).get("mutants", [])
allm = [m for m in prev if m["id"] not in {x["id"] for x in out}] + out
json.dump({"verifier": "cc-opus55-gpu-mm-v6", "total": len(allm), "rejected": sum(m["status"] == "REJECTED" for m in allm),
           "mutants": sorted(allm, key=lambda m: m["id"])}, open(rp, "w"), indent=1, ensure_ascii=False)
