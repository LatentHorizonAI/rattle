#!/usr/bin/env python3
# Verifier (cc-opus55-gpu-mm-v5) mutants for m5-atomics: new wrong bodies / model edits, each in its own copy.
import hashlib, json, os, shutil, sys
M = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m5-atomics"
V = M + "/verify"
FILES = ["crate.json", "SpecLib.antt", "Lib.antt", "GpuAtomics.antt", "atomics.rt"]
MUT = [
 ("v01", "atomics.rt", "add body reduces modulo 2^32-1 instead of 2^32 (wrong only when old+v >= 2^32-1)",
  [("    (wide % 4294967296) as u32\n", "    (wide % 4294967295) as u32\n")]),
 ("v02", "atomics.rt", "dec body returns 0 instead of b when old == 0 (no wrap at zero)",
  [("    if old == 0 { b } else if old > b { b } else { old - 1 }\n", "    if old == 0 { 0 } else if old > b { b } else { old - 1 }\n")]),
 ("v03", "atomics.rt", "inc body saturates at b instead of wrapping to 0",
  [("    if old >= b { 0 } else { old + 1 }\n", "    if old >= b { b } else { old + 1 }\n")]),
 ("v04", "atomics.rt", "cas body stores cmp (not old) when the compare fails",
  [("    if old == cmp { val } else { old }\n", "    if old == cmp { val } else { cmp }\n")]),
 ("v05", "atomics.rt", "and body forces bit 0 of the operand (old & (v | 1)): wrong only for even v and odd old",
  [("    old & v\n", "    old & (v | 1)\n")]),
 ("v06", "atomics.rt", "or body computes xor (wrong only where old and v share a set bit)",
  [("    old | v\n", "    old ^ v\n")]),
 ("v07", "GpuAtomics.antt", "theory: max_new defined as min (laws and order independence of 'max' still hold; oracle and max_final_closed must break)",
  [("max_new old b = max old b", "max_new old b = min old b")]),
 ("v08", "GpuAtomics.antt", "theory: exec runs the list last-to-first (right fold), so the schedule order is reversed",
  [("exec m (op ∷ ops) = exec (atom op m).1 ops", "exec m (op ∷ ops) = atom_new op (exec m ops)")]),
]
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
man = []
for mid, target, desc, edits in MUT:
    d = os.path.join(V, "mutants", mid)
    if os.path.exists(d):
        sys.exit(f"{d} exists")
    os.makedirs(d)
    for fn in FILES:
        shutil.copyfile(os.path.join(M, fn), os.path.join(d, fn))
    p = os.path.join(d, target)
    t = open(p).read()
    for old, new in edits:
        n = t.count(old)
        if n != 1:
            sys.exit(f"{mid}: anchor count {n}: {old!r}")
        t = t.replace(old, new)
    open(p, "w").write(t)
    man.append({"id": mid, "file": target, "description": desc, "edits": [{"from": o, "to": n} for o, n in edits],
                "mutant_sha256": sha(p), "original_sha256": sha(os.path.join(M, target))})
json.dump(man, open(os.path.join(V, "mutants", "manifest.json"), "w"), indent=1)
print("made", [m["id"] for m in man])
