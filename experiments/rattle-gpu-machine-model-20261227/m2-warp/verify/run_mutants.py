#!/usr/bin/env python3
"""Run each verify/mutants/vNN copy through build_crate.py --upto theorem; record exit code and first error."""
import json, os, re, subprocess, time
W = "/mnt/geth-vol1/cc-gpu-machine-model-20261227"
V = os.path.join(W, "m2-warp", "verify", "mutants")
man = json.load(open(os.path.join(V, "manifest.json")))
ERR = re.compile(r"(error|TypeMismatch|omega|rejected|does not|differ)", re.I)
out = []
for m in man:
    d = os.path.join(V, m["id"])
    cmd = ["python3", os.path.join(W, "tools", "build_crate.py"), d, os.path.join(d, "run"), "--upto", "theorem"]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    txt = r.stdout + "\n" + r.stderr
    st = ""
    for side in ("theorem.stderr", "theorem.stdout"):
        p = os.path.join(d, "run", side)
        if os.path.exists(p):
            st += open(p, encoding="utf-8", errors="replace").read()
    first = next((ln.strip() for ln in (st or txt).splitlines() if ERR.search(ln) and "warning" not in ln.lower()), "")
    rec = dict(m, command=" ".join(cmd), exit_code=r.returncode, elapsed_s=round(time.time() - t0, 1),
               verdict="REJECTED" if r.returncode != 0 else "ACCEPTED", first_error=first[:400],
               tool_tail=txt[-300:])
    out.append(rec)
    json.dump(out, open(os.path.join(V, "results.json"), "w"), indent=1, ensure_ascii=False)
    print(m["id"], rec["verdict"], r.returncode, first[:160], flush=True)
print("done", sum(1 for o in out if o["verdict"] == "REJECTED"), "of", len(out), "rejected", flush=True)
