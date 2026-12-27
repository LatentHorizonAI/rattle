#!/usr/bin/env python3
import json, os, re, subprocess, time
W = "/mnt/geth-vol1/cc-gpu-machine-model-20261227"
V = os.path.join(W, "m2-warp", "verify", "mutants")
ERR = re.compile(r"(error|TypeMismatch|omega|rejected|does not|differ)", re.I)
out = []
for vid, expect in (("v08", "REJECTED"), ("k01", "ACCEPTED")):
    d = os.path.join(V, vid)
    cmd = ["python3", os.path.join(W, "tools", "build_crate.py"), d, os.path.join(d, "run"), "--upto", "theorem"]
    t0 = time.time(); r = subprocess.run(cmd, capture_output=True, text=True); txt = r.stdout + "\n" + r.stderr
    st = ""
    for side in ("theorem.stderr", "theorem.stdout"):
        p = os.path.join(d, "run", side)
        if os.path.exists(p): st += open(p, encoding="utf-8", errors="replace").read()
    errs = [ln.strip() for ln in (st or txt).splitlines() if ERR.search(ln) and "warning" not in ln.lower()]
    rec = {"id": vid, "expected": expect, "command": " ".join(cmd), "exit_code": r.returncode,
           "verdict": "REJECTED" if r.returncode else "ACCEPTED", "elapsed_s": round(time.time() - t0, 1),
           "first_error": (errs[0] if errs else "")[:600], "errors": [e[:300] for e in errs[:6]]}
    out.append(rec); json.dump(out, open(os.path.join(V, "results2.json"), "w"), indent=1, ensure_ascii=False)
    print(vid, rec["verdict"], "expected", expect, r.returncode, rec["first_error"][:200], flush=True)
