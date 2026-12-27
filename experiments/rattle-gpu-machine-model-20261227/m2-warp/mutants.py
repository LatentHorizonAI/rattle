#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deliberately wrong variants of M2 (theory and crate). Each is written to its own mutants/mNN/ copy and run
through tools/antt_check.sh (theory) or the theorem stage of tools/build_crate.py (crate). Every one must be
REJECTED. Writes receipts/mutants.json with each edit, command, exit code and first error line."""
import json, os, re, shutil, subprocess, sys, time

W = str(__import__("pathlib").Path(__file__).resolve().parents[1])
M = os.path.join(W, "m2-warp")
CHECK = os.path.join(W, "tools", "antt_check.sh")
BUILD = os.path.join(W, "tools", "build_crate.py")
CRATE_FILES = ["crate.json", "gpu_mm_warp.rt", "GpuWarp.antt", "SpecLib.antt", "Lib.antt", "Invariants.antt"]

# (id, kind, file, description, [(old, new, count)]) ; count None = replace all occurrences (at least one)
MUTANTS = [
 ("m01", "theory", "GpuWarp.antt", "pval boundary off by one: down/bfly/idx use j < maxLane instead of j <= maxLane (definition and the T1 proof step that reads it)",
  [("    (leb (raw_j mode lane bv seg) (max_lane lane seg cv))", "    (ltb (raw_j mode lane bv seg) (max_lane lane seg cv))", 1),
   ("      let hp2 : leb (raw_j mode lane bv seg) (max_lane lane seg cv) ≡ true = rw e at hp in\n      omega ((leb-eq-true_iff _ _).0 hp2,",
    "      let hp2 : ltb (raw_j mode lane bv seg) (max_lane lane seg cv) ≡ true = rw e at hp in\n      omega ((ltb-eq-true_iff _ _).0 hp2,", 1)]),
 ("m02", "theory", "GpuWarp.antt", "segmask decoded from c >> 7 instead of c >> 8 (everywhere, consistently)",
  [("c / 256 % 32", "c / 128 % 32", None)]),
 ("m03", "theory", "GpuWarp.antt", "butterfly all-reduce with the last stage wrong (offsets 16, 8, 4, 2, 2: bit 0 never combined), consistently in program, table and proof",
  [("(bfly_src 1)", "(bfly_src 2)", None), ("(bfly_src_lt 1)", "(bfly_src_lt 2)", None),
   ("xor_allreduce v = xor_step 1 (", "xor_allreduce v = xor_step 2 (", 1)]),
 ("m04", "theory", "GpuWarp.antt", "Kogge-Stone scan without the pval gate (always adds the shfl.up value)",
  [("up_gate b l = shfl_pval 0 l b (cuda_c 0 32)", "up_gate b l = true", 1),
   ("up_step b x l = (x l + cond (shfl_pval 0 l b (cuda_c 0 32)) (shfl 0 x l b (cuda_c 0 32)) 0) % 4294967296",
    "up_step b x l = (x l + cond true (shfl 0 x l b (cuda_c 0 32)) 0) % 4294967296", 1)]),
 ("m05", "theory", "GpuWarp.antt", "dropped hypothesis: bfly segment containment claimed for every b < 32 (not only b < w)",
  [("seg_bfly_ok : all_below 6 (λ k. all_below 32 (λ l. all_below 32 (λ x. cond (ltb x (2 ^ k)) (seg_ok_p 2 k l x) true))) ≡ true",
    "seg_bfly_ok : all_below 6 (λ k. all_below 32 (λ l. all_below 32 (λ x. seg_ok_p 2 k l x))) ≡ true", 1)]),
 ("m06", "theory", "GpuWarp.antt", "wrong vote.all: true when no active lane has its predicate",
  [("vote_all a p = not (any_upto (λ l. test_bit a l && not (test_bit p l)) 32)",
    "vote_all a p = not (any_upto (λ l. test_bit a l && test_bit p l) 32)", 1)]),
 ("m07", "theory", "GpuWarp.antt", "wrong idx source: bval & segmask instead of bval & ~segmask",
  [("        (bit_or (min_lane lane seg) (bit_and bv (not5 seg)))))", "        (bit_or (min_lane lane seg) (bit_and bv seg))))", 1)]),
 ("m08", "theory", "GpuWarp.antt", "off-by-one lane bound: ballot over 31 lanes",
  [("ballot active pred = mask_upto (λ l. test_bit active l && test_bit pred l) 32",
    "ballot active pred = mask_upto (λ l. test_bit active l && test_bit pred l) 31", 1)]),
 ("m09", "theory", "GpuWarp.antt", "CUDA width encoding with << 7 instead of << 8",
  [("cuda_c mode w = (32 - w) * 256 + cond (eqb mode 0) 0 31", "cuda_c mode w = (32 - w) * 128 + cond (eqb mode 0) 0 31", 1)]),
 ("m10", "crate", "gpu_mm_warp.rt", "wrong export body: packs pval at bit 4 (j | 16)",
  [("    if p { j | 32 } else { l }", "    if p { j | 16 } else { l }", 1)]),
 ("m11", "crate", "gpu_mm_warp.rt", "wrong export body: segmask from c >> 9",
  [("    let seg = (c / 256) % 32;\n    let j = raw_j_fn", "    let seg = (c / 512) % 32;\n    let j = raw_j_fn", 1)]),
 ("m12", "crate", "gpu_mm_warp.rt", "wrong export body: vote.all compares the ballot with pred instead of active (proof script follows the renamed branch)",
  [("    if (active & pred) == active { 1 } else { 0 }", "    if (active & pred) == pred { 1 } else { 0 }", 1),
   ("@Lib.antt", "if-active-active", "if-active-pred", None)]),
 ("m13", "crate", "gpu_mm_warp.rt", "off-by-one loop bound: popc counts only 31 bits",
  [("    while i < 32 {", "    while i < 31 {", 1)]),
]

# Positive controls: changed but still correct variants; the checker must ACCEPT them.
CONTROLS = [
 ("c01", "theory", "GpuWarp.antt", "control (correct): butterfly offsets 16, 8, 4, 3, 1 still all-reduce, since {16, 8, 4, 3, 1} is a basis of GF(2)^5",
  [("bfly_src 2", "bfly_src 3", None), ("bfly_src_lt 2", "bfly_src_lt 3", None), ("xor_step 2 ", "xor_step 3 ", None)]),
]

FIRST_ERR = re.compile(r"^(src/Lib\.antt:\d+:\d+: (?!warning|note)\S.*|error.*|.*TypeMismatch.*|.*rejected.*)$")

def first_error(text):
    for line in text.splitlines():
        if FIRST_ERR.match(line) and "0 rejected" not in line:
            return line[:400]
    return None

def run(cmd, cwd=None, tries=4):
    for k in range(tries):
        t0 = time.time()
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if p.returncode != 75:
            return p, round(time.time() - t0, 2)
        time.sleep(60)   # the shared gate never opened: wait and retry
    return p, round(time.time() - t0, 2)

def main():
    only = set(sys.argv[1:])
    results = []
    for mid, kind, fname, desc, edits in MUTANTS + CONTROLS:
        if only and mid not in only:
            continue
        is_control = mid.startswith("c")
        d = os.path.join(M, "mutants", mid)
        os.makedirs(d, exist_ok=True)
        files = CRATE_FILES if kind == "crate" else ["GpuWarp.antt"]
        for f in files:
            shutil.copyfile(os.path.join(M, f), os.path.join(d, f))
        path = os.path.join(d, fname)
        text = open(path).read()
        applied = []
        extra = {}
        for e in edits:
            if e[0].startswith("@"):
                extra.setdefault(e[0][1:], []).append(e[1:])
                continue
            old, new, count = e
            n = text.count(old)
            if n == 0 or (count is not None and n != count):
                raise SystemExit(f"{mid}: edit not applicable ({n} matches): {old!r}")
            text = text.replace(old, new)
            applied.append({"file": fname, "old": old, "new": new, "occurrences": n})
        open(path, "w").write(text)
        for f2, eds in extra.items():
            p2 = os.path.join(d, f2)
            t2 = open(p2).read()
            for old, new, count in eds:
                n = t2.count(old)
                if n == 0 or (count is not None and n != count):
                    raise SystemExit(f"{mid}: edit not applicable in {f2} ({n} matches): {old!r}")
                t2 = t2.replace(old, new)
                applied.append({"file": f2, "old": old, "new": new, "occurrences": n})
            open(p2, "w").write(t2)
        if kind == "theory":
            proj = os.path.join(d, "antt")
            cmd = [CHECK, proj, path]
        else:
            outdir = os.path.join(d, "run-" + time.strftime("%H%M%S"))
            cmd = ["python3", BUILD, d, outdir, "--upto", "theorem"]
        p, el = run(cmd)
        out = p.stdout + "\n" + p.stderr
        if kind == "crate":
            try:
                rec = json.load(open(os.path.join(outdir, "build_receipt.json")))
                stage = rec.get("failed_stage")
                err = first_error(open(os.path.join(outdir, "theorem.stderr")).read()) if stage == "theorem" else None
            except Exception as e:
                stage, err = None, f"no receipt: {e}"
        else:
            stage, err = None, first_error(out)
        rejected = p.returncode != 0 and p.returncode != 75 and (kind == "theory" or stage == "theorem")
        if is_control:
            verdict = "ACCEPTED (expected, control)" if p.returncode == 0 else "REJECTED (BAD control)"
        else:
            verdict = "REJECTED" if rejected else "ACCEPTED (BAD)"
        r = {"id": mid, "kind": kind, "control": is_control, "file": os.path.relpath(path, M), "description": desc, "edits": applied,
             "command": " ".join(cmd), "exit_code": p.returncode, "elapsed_s": el,
             "failed_stage": stage, "first_error_line": err, "verdict": verdict}
        results.append(r)
        print(mid, r["verdict"], p.returncode, (err or "")[:160], flush=True)
    muts = [r for r in results if not r["control"]]
    ctrls = [r for r in results if r["control"]]
    rec = {"schema": "cc-gpu-machine-model.m2.mutants.v1", "generated_at_unix": time.time(),
           "total": len(muts), "rejected": sum(r["verdict"] == "REJECTED" for r in muts),
           "controls_total": len(ctrls), "controls_accepted": sum(r["exit_code"] == 0 for r in ctrls),
           "mutants": muts, "controls": ctrls}
    out = os.path.join(M, "receipts", "mutants.json" if not only else "mutants_partial.json")
    json.dump(rec, open(out, "w"), indent=2)
    print(json.dumps({"total": rec["total"], "rejected": rec["rejected"], "controls_accepted": rec["controls_accepted"]}))
    return 0 if (rec["rejected"] == rec["total"] and rec["controls_accepted"] == rec["controls_total"]) else 1

if __name__ == "__main__":
    sys.exit(main())
