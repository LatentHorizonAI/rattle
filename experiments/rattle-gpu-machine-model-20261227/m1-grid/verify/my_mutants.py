#!/usr/bin/env python3
"""Verifier's own oracle mutants for m1-grid (different from the builder's m11-m18).
Each: copy the 5 crate files to verify/mutants/vNN/, apply one edit to gpu_mm_grid.rt
(original text must occur exactly once), run build_crate.py <copy> <copy>/run --upto theorem.
REJECTED iff exit code != 0 and != 75 (75 = gate never opened)."""
import hashlib, json, os, re, subprocess, sys, time
M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m1-grid"
V = M + "/verify"
TOOL = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/build_crate.py"
FILES = ["crate.json", "SpecLib.antt", "GpuGrid.antt", "Lib.antt", "gpu_mm_grid.rt"]
R = "gpu_mm_grid.rt"
MUT = [
 ("v01", "warps_per_cta computes (nt + 31) / 32 directly: overflows for nt > 2^64 - 32 (wraps to 0 at nt = 2^64 - 1 instead of 2^59)",
  "    if nt % 32 == 0 { nt / 32 } else { nt / 32 + 1 }", "    (nt + 31) / 32",
  "nt = 2^64 - 1: nt + 31 overflows u64"),
 ("v02", "thread_linear range guard off by one at the validity boundary (>= instead of >): rejects T = 2^64 - 1 exactly",
  "    if (ntx as u64) * (nty as u64) > 18446744073709551615 / (ntz as u64) {",
  "    if (ntx as u64) * (nty as u64) >= 18446744073709551615 / (ntz as u64) {",
  "(tx,ty,tz,ntx,nty,ntz) = (0,0,0,3570783445,1722007169,3): T = 2^64 - 1, contract 0, mutant 0xFFFFFFFFFFFFFFFF"),
 ("v03", "sm75_block_ok uses the x/y limit 1024 for the z dimension (sm_75 z limit is 64)",
  "ntz < 1 || ntz > 64 {", "ntz < 1 || ntz > 1024 {",
  "(1,1,65): contract 0, mutant 1"),
 ("v04", "thread_x drops the nty == 0 part of its zero guard: divides by nty = 0",
  "(thread_x t ntx) 4294967295 }\n{\n    if ntx == 0 || nty == 0 {",
  "(thread_x t ntx) 4294967295 }\n{\n    if ntx == 0 {",
  "(t,ntx,nty,ntz) = (0,1,0,1): t / ntx / nty divides by zero; contract 0xFFFFFFFF"),
 ("v05", "stride_trips returns 0 instead of the sentinel when p == 0 or n == 2^64 - 1 (out-of-range branch left wrong)",
  "    if p == 0 || n == 18446744073709551615 {\n        return 18446744073709551615;\n    }",
  "    if p == 0 || n == 18446744073709551615 {\n        return 0;\n    }",
  "(n,p,g) = (5,0,0): contract 0xFFFFFFFFFFFFFFFF, mutant 0"),
]
def first_error(text):
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("error"):
            return s[:500]
    for line in text.splitlines():
        if re.search(r"(?i)error|refus|reject|not proved|doesn't prove|does not follow", line):
            return line.strip()[:500]
    return ""
src = {f: open(os.path.join(M, f), encoding="utf-8").read() for f in FILES}
for mid, desc, old, new, cx in MUT:
    n = src[R].count(old)
    if n != 1:
        raise SystemExit(f"{mid}: original occurs {n} times")
only = sys.argv[1:]  # optional subset
res = []
for mid, desc, old, new, cx in MUT:
    if only and mid not in only:
        continue
    d = os.path.join(V, "mutants", mid)
    if os.path.exists(d):
        raise SystemExit(f"{d} exists")
    os.makedirs(d)
    for g in FILES:
        t = src[g].replace(old, new, 1) if g == R else src[g]
        open(os.path.join(d, g), "w", encoding="utf-8").write(t)
    cmd = ["python3", TOOL, d, os.path.join(d, "run"), "--upto", "theorem"]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=3000)
    out = p.stdout + "\n" + p.stderr
    for st in ("theorem.stderr", "theorem.stdout"):
        q = os.path.join(d, "run", st)
        if os.path.exists(q):
            out += "\n" + open(q, encoding="utf-8", errors="replace").read()
    open(os.path.join(d, "check_output.txt"), "w", encoding="utf-8").write(out)
    rc = p.returncode
    verdict = "GATE-TIMEOUT" if rc == 75 else ("REJECTED" if rc != 0 else "ACCEPTED")
    r = {"id": mid, "description": desc, "original": old, "mutated": new, "counterexample": cx,
         "command": " ".join(cmd), "exit_code": rc, "verdict": verdict, "first_error_line": first_error(out),
         "seconds": round(time.time() - t0, 1),
         "mutated_rt_sha256": hashlib.sha256(open(os.path.join(d, R), "rb").read()).hexdigest()}
    res.append(r)
    print(json.dumps({k: r[k] for k in ("id", "exit_code", "verdict", "first_error_line")}), flush=True)
json.dump({"total": len(res), "rejected": sum(x["verdict"] == "REJECTED" for x in res), "mutants": res},
          open(os.path.join(V, "my_mutants.json"), "w"), indent=2)
print("TOTAL", len(res), "REJECTED", sum(x["verdict"] == "REJECTED" for x in res))
