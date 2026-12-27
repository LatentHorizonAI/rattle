#!/usr/bin/env python3
# Run each verifier mutant through build_crate.py --upto theorem; record exit code, failing goals, first error.
import json, os, re, subprocess, sys, time
V = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics/verify"
BUILD = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/build_crate.py"
man = json.load(open(os.path.join(V, "mutants", "manifest.json")))
only = sys.argv[1:]
res = []
for m in man:
    if only and m["id"] not in only:
        continue
    d = os.path.join(V, "mutants", m["id"])
    out = os.path.join(d, "run")
    k = 2
    while os.path.exists(out):
        out = os.path.join(d, f"run{k}"); k += 1
    cmd = ["python3", BUILD, d, out, "--upto", "theorem"]
    for attempt in range(4):
        t0 = time.time()
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if p.returncode != 75:
            break
        time.sleep(60)
        out = out + "x"; cmd[3] = out
    log = p.stdout
    se = ""
    sp = os.path.join(out, "theorem.stderr")
    if os.path.exists(sp):
        se = open(sp).read()
    open(os.path.join(d, "check.log"), "w").write(log + "\n----- theorem.stderr -----\n" + se)
    goals = list(dict.fromkeys(re.findall(r"goal ([\w-]+), line (\d+)", se)))
    errs = [l.strip() for l in se.splitlines() if l.strip().startswith("error")]
    rec = {"id": m["id"], "file": m["file"], "description": m["description"], "command": " ".join(cmd),
           "exit_code": p.returncode, "rejected": p.returncode not in (0, 75),
           "errors": errs[:12], "failing_goals": ["%s@line%s" % g for g in goals][:20],
           "elapsed_s": round(time.time() - t0, 1)}
    res.append(rec)
    print(m["id"], "rc=%d" % p.returncode, "REJECTED" if rec["rejected"] else "NOT REJECTED", rec["failing_goals"][:6], (errs[:1] or [""])[0][:160], flush=True)
name = "results.json" if not only else "results_" + "_".join(only) + ".json"
json.dump({"mutants": res, "total": len(res), "rejected": sum(r["rejected"] for r in res),
           "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
          open(os.path.join(V, "mutants", name), "w"), indent=1)
