#!/usr/bin/env python3
# Verifier's own wrong-body mutants for m4-barrier (each a full crate copy; run --upto theorem).
import hashlib, json, shutil, subprocess, sys, time
from pathlib import Path
M = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier")
V = M / "verify" / "mutants"
BUILD = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/build_crate.py"
FILES = ["crate.json", "SpecLib.antt", "Lib.antt", "GpuBarrier.antt", "barrier.rt"]
MUT = [
 ("v01", "arrive: release test a <= expected (releases one arrival late; wrong when arrived+1 == expected)",
  "    if a < (expected as u64) {\n        (generation as u64) * 4294967296 + a",
  "    if a <= (expected as u64) {\n        (generation as u64) * 4294967296 + a"),
 ("v02", "arrive: on release keep the arrived count instead of resetting it to 0",
  "        (((generation as u64) + 1) % 4294967296) * 4294967296\n",
  "        (((generation as u64) + 1) % 4294967296) * 4294967296 + (arrived as u64)\n"),
 ("v03", "valid_count: positivity check dropped (accepts b = 0)",
  "    if b == 0 { return 0; }\n", ""),
 ("v04", "valid_count: compares b with the unrounded CTA size (rejects b = 64 for a 33-thread CTA)",
  "    let rounded: u64 = (((cta_size as u64) + 31) / 32) * 32;",
  "    let rounded: u64 = (cta_size as u64);"),
 ("v05", "blocks: only kind 1 is bar.arrive; kinds >= 2 wrongly treated as bar.sync",
  "    if kind != 0 { return 0; }", "    if kind == 1 { return 0; }"),
 ("v06", "pair_race: Comp (kind 2) treated like a load (St vs Comp reported as a race)",
  "    if k0 == 1 && k1 < 2 { return 1; }", "    if k0 == 1 && k1 < 3 { return 1; }"),
 ("v07", "released: computed in u32 arithmetic (arrived_before + 1 wraps/overflows at 2^32-1)",
  "    if (arrived_before as u64) + 1 < (expected as u64) { 0 } else { 1 }",
  "    if arrived_before + 1 < expected { 0 } else { 1 }"),
]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
only = set(sys.argv[1:])
res = []
for mid, what, old, new in MUT:
    if only and mid not in only: continue
    d = V / mid
    d.mkdir(parents=True, exist_ok=True)
    for f in FILES: shutil.copyfile(M / f, d / f)
    t = (d / "barrier.rt").read_text()
    n = t.count(old)
    assert n == 1, (mid, n)
    (d / "barrier.rt").write_text(t.replace(old, new))
    rd = d / "run"; k = 1
    while rd.exists(): k += 1; rd = d / f"run{k}"
    for attempt in range(1, 4):
        t0 = time.monotonic()
        p = subprocess.run(["python3", BUILD, str(d), str(rd), "--upto", "theorem"], capture_output=True, text=True)
        if p.returncode != 75: break
        time.sleep(60); k += 1; rd = d / f"run{k}"
    el = round(time.monotonic() - t0, 1)
    first = None
    st = rd / "theorem.stderr"
    if st.exists():
        for line in st.read_text().splitlines():
            if line.startswith("error"): first = line.strip(); break
    rec = {"id": mid, "breaks": what, "old": old, "new": new, "mutated_rt_sha256": sha(d / "barrier.rt"),
           "original_rt_sha256": sha(M / "barrier.rt"), "command": f"python3 {BUILD} {d} {rd} --upto theorem",
           "exit_code": p.returncode, "elapsed_s": el, "first_error_line": first,
           "verdict": "REJECTED" if p.returncode not in (0, 75) else ("GATE_NEVER_OPENED" if p.returncode == 75 else "ACCEPTED")}
    (d / "result.json").write_text(json.dumps(rec, indent=2) + "\n")
    print(mid, rec["verdict"], p.returncode, first, flush=True)
    res.append(rec)
out = {"module": "m4-barrier", "verifier": "cc-opus55-gpu-mm-v4", "total": len(res),
       "rejected": sum(r["verdict"] == "REJECTED" for r in res), "mutants": res, "at_unix": time.time()}
(V / ("results.json" if not only else "results_partial.json")).write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps({k: out[k] for k in ("total", "rejected")}))
