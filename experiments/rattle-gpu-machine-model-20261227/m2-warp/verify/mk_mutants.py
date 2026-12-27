#!/usr/bin/env python3
"""Verifier's own wrong variants of m2-warp (none of them is one of the builder's m01..m13).
Each is a full copy of the crate files under verify/mutants/vNN/ with one edit; run_mutants.py
then runs build_crate.py <copy> <copy>/run --upto theorem. Every one must be REJECTED."""
import json, os, shutil, hashlib
M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m2-warp"
V = os.path.join(M, "verify", "mutants")
FILES = ["crate.json", "gpu_mm_warp.rt", "GpuWarp.antt", "SpecLib.antt", "Lib.antt", "Invariants.antt"]
MUT = [
 ("v01", "gpu_mm_warp.rt", "popc returns count % 32 (wrong only for x = 0xFFFFFFFF: 0 instead of 32)",
  "        i = i + 1;\n    }\n    count\n}", "        i = i + 1;\n    }\n    count % 32\n}",
  "popc(0xFFFFFFFF): spec 32, body 0"),
 ("v02", "gpu_mm_warp.rt", "cuda_c boundary: width < 31 instead of width < 32 (wrong only for width = 31)",
  "    let s = if width < 32 { 32 - width } else { 0 };", "    let s = if width < 31 { 32 - width } else { 0 };",
  "cuda_c(1, 31): spec (1 << 8) | 31 = 287, body 31; cuda_c(0, 31): spec 256, body 0"),
 ("v03", "gpu_mm_warp.rt", "shfl_src drops the !pval fallback (returns raw j instead of the own lane)",
  "    if p { j | 32 } else { l }", "    if p { j | 32 } else { j }",
  "shfl_src(up=0, lane=3, b=5, c=0): spec 3 (pval false, own lane), body 0; shfl_src(down=1, 30, 5, 31): spec 30, body 35"),
 ("v04", "gpu_mm_warp.rt", "vote.any tests ballot > 1 instead of ballot != 0 (wrong when only lane 0 votes)",
  "    if (active & pred) != 0 { 1 } else { 0 }", "    if (active & pred) > 1 { 1 } else { 0 }",
  "any(1, 1): spec 1, body 0"),
 ("v05", "gpu_mm_warp.rt", "vote.uni drops the all-false case (only ballot == active counts as uniform)",
  "    if bal == 0 { 1 } else if bal == active { 1 } else { 0 }", "    if bal == active { 1 } else { 0 }",
  "uni(3, 0): spec 1 (all active lanes false), body 0"),
 ("v06", "GpuWarp.antt", "theory: shfl.up pval with natural subtraction, maxLane <= lane - bval (the signed-compare pitfall)",
  "  cond (eqb mode 0) (leb (bv + max_lane lane seg cv) lane)", "  cond (eqb mode 0) (leb (max_lane lane seg cv) (lane - bv))",
  "up, lane 0, b 1, full width: PTX j = -1 < maxLane 0 so pval false; mutant 0 - 1 = 0 >= 0 gives pval true"),
 ("v07", "GpuWarp.antt", "theory: CUDA's c for __shfl_up_sync also ors in 0x1f (as for down/xor/idx)",
  "cuda_c mode w = (32 - w) * 256 + cond (eqb mode 0) 0 31", "cuda_c mode w = (32 - w) * 256 + 31",
  "cuda_c 0 32: CUDA 0, mutant 31; up at full width then gets maxLane 31, pval only for j = 31"),
]
man = []
for vid, f, desc, old, new, cex in MUT:
    d = os.path.join(V, vid)
    os.makedirs(d, exist_ok=False)
    for n in FILES:
        shutil.copyfile(os.path.join(M, n), os.path.join(d, n))
    p = os.path.join(d, f)
    t = open(p, encoding="utf-8").read()
    assert t.count(old) == 1, (vid, t.count(old))
    open(p, "w", encoding="utf-8").write(t.replace(old, new))
    man.append({"id": vid, "file": f, "description": desc, "old": old, "new": new, "counterexample": cex,
                "edited_sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()})
json.dump(man, open(os.path.join(V, "manifest.json"), "w"), indent=1, ensure_ascii=False)
print(len(man), "mutants written")
