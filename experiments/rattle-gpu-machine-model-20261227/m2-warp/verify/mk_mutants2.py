#!/usr/bin/env python3
"""Adapted variant: same wrong cuda_c body as v02 (width < 31), but the proof script follows the renamed
branch and tries omega, so the build can only fail on the false fact itself (width = 31)."""
import json, os, shutil, hashlib
M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m2-warp"
V = os.path.join(M, "verify", "mutants")
FILES = ["crate.json", "gpu_mm_warp.rt", "GpuWarp.antt", "SpecLib.antt", "Lib.antt", "Invariants.antt"]
d = os.path.join(V, "v08"); os.makedirs(d, exist_ok=False)
for n in FILES:
    shutil.copyfile(os.path.join(M, n), os.path.join(d, n))
def edit(f, old, new):
    p = os.path.join(d, f); t = open(p, encoding="utf-8").read()
    assert t.count(old) == 1, (f, t.count(old)); open(p, "w", encoding="utf-8").write(t.replace(old, new))
edit("gpu_mm_warp.rt", "    let s = if width < 32 { 32 - width } else { 0 };", "    let s = if width < 31 { 32 - width } else { 0 };")
edit("Lib.antt",
 "    (elim known.if-width-lt32.branch [\n       inl way ↦ inl (way.if-width-lt32.is, way.s-is ∙ way.s.is)\n     | inr way ↦ inr (way.if-width-lt32.is, way.s-is) ])",
 "    (elim known.if-width-lt31.branch [\n       inl way ↦ inl (omega (way.if-width-lt31.is), way.s-is ∙ way.s.is)\n     | inr way ↦ inr (omega (way.if-width-lt31.is), way.s-is) ])")
man = json.load(open(os.path.join(V, "manifest.json")))
man.append({"id": "v08", "file": "gpu_mm_warp.rt + Lib.antt", "description": "v02's wrong cuda_c body (width < 31) with the proof adapted to the renamed branch and omega, so only the false step can fail",
            "old": "if width < 32 / if-width-lt32", "new": "if width < 31 / if-width-lt31 + omega",
            "counterexample": "cuda_c(m, 31): spec s = 1, body s = 0", "edited_sha256": hashlib.sha256(open(os.path.join(d, "gpu_mm_warp.rt"), "rb").read()).hexdigest()})
json.dump(man, open(os.path.join(V, "manifest2.json"), "w"), indent=1, ensure_ascii=False)
print("v08 written")
