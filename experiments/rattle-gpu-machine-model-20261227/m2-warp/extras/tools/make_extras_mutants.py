# SPDX-License-Identifier: Apache-2.0
# Writes extras/corollaries-mutants/mNN/: each is a copy of the extras/corollaries project whose
# src/Corollaries.antt carries one deliberately wrong variant (a false statement or a wrong definition).
# src/GpuWarp.antt and src/Lib.antt are byte copies. Every edit must match exactly once.
import hashlib, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXTRAS = os.path.dirname(HERE)
PROJ = os.path.join(EXTRAS, "corollaries")
OUTD = os.path.join(EXTRAS, "corollaries-mutants")

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

M = [
 ("m01", "mod32_pow", "statement", "k ≤ 6 instead of k ≤ 5", "b = 32, k = 6: 32 % 32 % 64 = 0 but 32 % 64 = 32",
  [("pub mod32_pow : (b k : ℕ) → k ≤ 5 → b % 32 % 2 ^ k ≡ b % 2 ^ k", "pub mod32_pow : (b k : ℕ) → k ≤ 6 → b % 32 % 2 ^ k ≡ b % 2 ^ k")]),
 ("m02", "mod32_pow", "statement", "b % 16 instead of b % 32 (proof adapted: every branch's omega fact uses b % 16)", "b = 16, k = 5: 16 % 16 % 32 = 0 but 16 % 32 = 16",
  [("pub mod32_pow : (b k : ℕ) → k ≤ 5 → b % 32 % 2 ^ k ≡ b % 2 ^ k", "pub mod32_pow : (b k : ℕ) → k ≤ 5 → b % 16 % 2 ^ k ≡ b % 2 ^ k"),
   ("(let q : b % 32 % 1 ≡ b % 1 = omega in q)", "(let q : b % 16 % 1 ≡ b % 1 = omega in q)"),
   ("(let q : b % 32 % 2 ≡ b % 2 = omega in q)", "(let q : b % 16 % 2 ≡ b % 2 = omega in q)"),
   ("(let q : b % 32 % 4 ≡ b % 4 = omega in q)", "(let q : b % 16 % 4 ≡ b % 4 = omega in q)"),
   ("(let q : b % 32 % 8 ≡ b % 8 = omega in q)", "(let q : b % 16 % 8 ≡ b % 8 = omega in q)"),
   ("(let q : b % 32 % 16 ≡ b % 16 = omega in q)", "(let q : b % 16 % 16 ≡ b % 16 = omega in q)"),
   ("(let q : b % 32 % 32 ≡ b % 32 = omega in q)", "(let q : b % 16 % 32 ≡ b % 32 = omega in q)")]),
 ("m03", "shfl_up_full_mod", "statement", "the plain wording without b % 32 (the pre-review README row): b in place of b % 32", "lane 0, b = 32: lane < b, yet bval = 0 so pval is true (j = 0)",
  [("  (b % 32 ≤ lane → (shfl_j 0 lane b (cuda_c 0 32) ≡ lane - b % 32) × (shfl_pval 0 lane b (cuda_c 0 32) ≡ true)) ×\n  (lane < b % 32 → (shfl_j 0 lane b (cuda_c 0 32) ≡ lane) × (shfl_pval 0 lane b (cuda_c 0 32) ≡ false))",
    "  (b ≤ lane → (shfl_j 0 lane b (cuda_c 0 32) ≡ lane - b) × (shfl_pval 0 lane b (cuda_c 0 32) ≡ true)) ×\n  (lane < b → (shfl_j 0 lane b (cuda_c 0 32) ≡ lane) × (shfl_pval 0 lane b (cuda_c 0 32) ≡ false))")]),
 ("m04", "shfl_up_full_mod", "statement", "off by one: b % 32 ≤ lane + 1 in the first case", "lane 0, b = 1: 1 ≤ 1, yet pval is false (j = 0)",
  [("  (b % 32 ≤ lane → (shfl_j 0 lane b (cuda_c 0 32)", "  (b % 32 ≤ lane + 1 → (shfl_j 0 lane b (cuda_c 0 32)")]),
 ("m05", "shfl_down_full_mod", "statement", "the plain wording without b % 32 (the pre-review README row): b in place of b % 32", "lane 0, b = 32: 31 < lane + b, yet bval = 0 so pval is true (j = 0)",
  [("  (lane + b % 32 ≤ 31 → (shfl_j 1 lane b (cuda_c 1 32) ≡ lane + b % 32) × (shfl_pval 1 lane b (cuda_c 1 32) ≡ true)) ×\n  (31 < lane + b % 32 → (shfl_j 1 lane b (cuda_c 1 32) ≡ lane) × (shfl_pval 1 lane b (cuda_c 1 32) ≡ false))",
    "  (lane + b ≤ 31 → (shfl_j 1 lane b (cuda_c 1 32) ≡ lane + b) × (shfl_pval 1 lane b (cuda_c 1 32) ≡ true)) ×\n  (31 < lane + b → (shfl_j 1 lane b (cuda_c 1 32) ≡ lane) × (shfl_pval 1 lane b (cuda_c 1 32) ≡ false))")]),
 ("m06", "shfl_down_full_mod", "statement", "off by one: lane + b % 32 ≤ 32 in the first case", "lane 1, b = 31: 32 ≤ 32, yet source 32 is out of range: pval false, j = 1",
  [("  (lane + b % 32 ≤ 31 → (shfl_j 1 lane b", "  (lane + b % 32 ≤ 32 → (shfl_j 1 lane b")]),
 ("m07", "shfl_bfly_full_mod", "statement", "j = lane xor b (no % 32)", "lane 0, b = 32: j = 0 xor 0 = 0, not 0 xor 32 = 32",
  [("  (shfl_j 2 lane b (cuda_c 2 32) ≡ bit_xor lane (b % 32)) × (shfl_pval 2 lane b (cuda_c 2 32) ≡ true)",
    "  (shfl_j 2 lane b (cuda_c 2 32) ≡ bit_xor lane b) × (shfl_pval 2 lane b (cuda_c 2 32) ≡ true)")]),
 ("m08", "shfl_bfly_full_mod", "statement", "pval false instead of true", "lane 0, b = 0: pval is true",
  [("  (shfl_j 2 lane b (cuda_c 2 32) ≡ bit_xor lane (b % 32)) × (shfl_pval 2 lane b (cuda_c 2 32) ≡ true)",
    "  (shfl_j 2 lane b (cuda_c 2 32) ≡ bit_xor lane (b % 32)) × (shfl_pval 2 lane b (cuda_c 2 32) ≡ false)")]),
 ("m09", "shfl_up_closed_mod", "statement", "the plain segmented wording without b % 32: b in place of b % 32", "k = 5, lane 0, b = 32: lane % 32 < b, yet pval is true (j = 0)",
  [("  (b % 32 ≤ lane % 2 ^ k → (shfl_j 0 lane b (cuda_c 0 (2 ^ k)) ≡ lane - b % 32) × (shfl_pval 0 lane b (cuda_c 0 (2 ^ k)) ≡ true)) ×\n  (lane % 2 ^ k < b % 32 → (shfl_j 0 lane b (cuda_c 0 (2 ^ k)) ≡ lane) × (shfl_pval 0 lane b (cuda_c 0 (2 ^ k)) ≡ false))",
    "  (b ≤ lane % 2 ^ k → (shfl_j 0 lane b (cuda_c 0 (2 ^ k)) ≡ lane - b) × (shfl_pval 0 lane b (cuda_c 0 (2 ^ k)) ≡ true)) ×\n  (lane % 2 ^ k < b → (shfl_j 0 lane b (cuda_c 0 (2 ^ k)) ≡ lane) × (shfl_pval 0 lane b (cuda_c 0 (2 ^ k)) ≡ false))")]),
 ("m10", "shfl_up_closed_mod", "statement", "segment ignored: b % 32 ≤ lane instead of b % 32 ≤ lane % w in the first case", "k = 0 (w = 1), lane 1, b = 1: 1 ≤ 1, yet the source leaves the 1-lane segment: pval false, j = 1",
  [("  (b % 32 ≤ lane % 2 ^ k → (shfl_j 0 lane b (cuda_c 0 (2 ^ k))", "  (b % 32 ≤ lane → (shfl_j 0 lane b (cuda_c 0 (2 ^ k))")]),
 ("m11", "shfl_down_closed_mod", "statement", "j = lane + b (no % 32) in the first case", "k = 5, lane 0, b = 33: j = 1, not 33",
  [("(shfl_j 1 lane b (cuda_c 1 (2 ^ k)) ≡ lane + b % 32)", "(shfl_j 1 lane b (cuda_c 1 (2 ^ k)) ≡ lane + b)")]),
 ("m12", "shfl_down_closed_mod", "statement", "off by one: lane % w + b % 32 ≤ w in the first case", "k = 1 (w = 2), lane 0, b = 2: 2 ≤ 2, yet source 2 is outside segment 0: pval false, j = 0",
  [("  (lane % 2 ^ k + b % 32 < 2 ^ k → (shfl_j 1 lane b", "  (lane % 2 ^ k + b % 32 ≤ 2 ^ k → (shfl_j 1 lane b")]),
 ("m13", "shfl_bfly_closed_mod", "statement", "dropped hypothesis b % 32 < w (proof's argument replaced by omega)", "k = 2 (w = 4), lane 1, b = 6: lane xor b = 7 lies in a later segment: pval false, j = 1",
  [("pub shfl_bfly_closed_mod : (k lane b : ℕ) → k ≤ 5 → lane < 32 → b % 32 < 2 ^ k →", "pub shfl_bfly_closed_mod : (k lane b : ℕ) → k ≤ 5 → lane < 32 →"),
   ("shfl_bfly_closed_mod k lane b hk hl hb =", "shfl_bfly_closed_mod k lane b hk hl ="),
   ("  let s = shfl_bfly_closed k lane (b % 32) hk hl hb in", "  let s = shfl_bfly_closed k lane (b % 32) hk hl omega in")]),
 ("m14", "shfl_bfly_closed_mod", "statement", "off by one: b % 32 ≤ w", "k = 2 (w = 4), lane 1, b = 4: lane xor b = 5 lies in the next segment: pval false, j = 1",
  [("pub shfl_bfly_closed_mod : (k lane b : ℕ) → k ≤ 5 → lane < 32 → b % 32 < 2 ^ k →", "pub shfl_bfly_closed_mod : (k lane b : ℕ) → k ≤ 5 → lane < 32 → b % 32 ≤ 2 ^ k →")]),
 ("m15", "shfl_idx_closed_mod", "statement", "b % 32 instead of b % w in the source", "k = 2 (w = 4), lane 0, b = 5: j = 0 + 5 % 4 = 1, not 5",
  [("(shfl_j 3 lane b (cuda_c 3 (2 ^ k)) ≡ lane / 2 ^ k * 2 ^ k + b % 2 ^ k)", "(shfl_j 3 lane b (cuda_c 3 (2 ^ k)) ≡ lane / 2 ^ k * 2 ^ k + b % 32)")]),
 ("m16", "shfl_idx_closed_mod", "statement", "segment base dropped: j = b % w", "k = 0 (w = 1), lane 1, b = 0: j = 1, not 0",
  [("(shfl_j 3 lane b (cuda_c 3 (2 ^ k)) ≡ lane / 2 ^ k * 2 ^ k + b % 2 ^ k)", "(shfl_j 3 lane b (cuda_c 3 (2 ^ k)) ≡ b % 2 ^ k)")]),
 ("m17", "xor_step_agree", "statement", "dropped hypothesis b < 32 (its two uses replaced by omega)", "b = 32, x = y = indicator of lane 32, l = 0: the model reads lane 0 (bval = 0) and gets 0, the literal stage reads lane 32 and gets 1",
  [("pub xor_step_agree : (b : ℕ) (x y : ℕ → ℕ) → b < 32 → ((l : ℕ) → l < 32 → x l ≡ y l) →", "pub xor_step_agree : (b : ℕ) (x y : ℕ → ℕ) → ((l : ℕ) → l < 32 → x l ≡ y l) →"),
   ("xor_step_agree b x y hb h l hl =", "xor_step_agree b x y h l hl ="),
   ("  let s = shfl_bfly_full l b hl hb in", "  let s = shfl_bfly_full l b hl omega in"),
   ("  let lt : bit_xor l b < 32 = bit_xor-lt-two-pow 5 l b hl hb in", "  let lt : bit_xor l b < 32 = bit_xor-lt-two-pow 5 l b hl omega in")]),
 ("m18", "xor_step_agree", "definition", "wrong literal stage: x_(l or b) instead of x_(l xor b) in lit_xor_step", "b = 1, x = y = indicator of lane 0, l = 1: the model stage gives 1, the or-stage gives 0",
  [("from Prim.Native.Nat use ℕ, ◌+◌, ◌-◌, ◌*◌, ◌%◌, ◌/◌, ◌<◌, ◌≤◌, ◌^◌, bit_xor", "from Prim.Native.Nat use ℕ, ◌+◌, ◌-◌, ◌*◌, ◌%◌, ◌/◌, ◌<◌, ◌≤◌, ◌^◌, bit_xor, bit_or"),
   ("lit_xor_step b x l = (x l + x (bit_xor l b)) % 4294967296", "lit_xor_step b x l = (x l + x (bit_or l b)) % 4294967296")]),
 ("m19", "lit_xor_allreduce_eq", "definition", "wrong literal program: offsets 16, 8, 4, 2, 2 (bit 0 never combined)", "v = indicator of lane 1, l = 0: the model gives 1 (the warp sum), the wrong program 0",
  [("lit_xor_allreduce v = lit_xor_step 1 (lit_xor_step 2 (", "lit_xor_allreduce v = lit_xor_step 2 (lit_xor_step 2 (")]),
 ("m20", "lit_xor_allreduce_eq", "statement", "off by one: l < 33", "l = 32, v = indicator of lane 32: the model's lane 32 always reads itself (32), the literal program reads lanes 32..63 (1)",
  [("pub lit_xor_allreduce_eq : (v : ℕ → ℕ) (l : ℕ) → l < 32 →", "pub lit_xor_allreduce_eq : (v : ℕ → ℕ) (l : ℕ) → l < 33 →")]),
 ("m21", "lit_xor_allreduce_sum", "statement", "lane_sum v 31 (a lane dropped from the sum)", "v = indicator of lane 31, l = 0: the program gives 1, lane_sum v 31 = 0",
  [("lit_xor_allreduce v l ≡ lane_sum v 32 % 4294967296", "lit_xor_allreduce v l ≡ lane_sum v 31 % 4294967296")]),
 ("m22", "lit_xor_allreduce_sum", "statement", "no % 2^32 on the sum", "v k = 2^27 for all k, l = 0: the program gives 2^32 % 2^32 = 0, lane_sum v 32 = 2^32",
  [("lit_xor_allreduce v l ≡ lane_sum v 32 % 4294967296", "lit_xor_allreduce v l ≡ lane_sum v 32")]),
 ("m23", "shfl_bfly_onto", "statement", "b < 32 instead of b < w", "k = 2 (w = 4), b = 6, m = 7: no lane l < 32 has source 7 (lane 1 reads itself, lane 7 reads lane 1)",
  [("pub shfl_bfly_onto : (k m b : ℕ) → k ≤ 5 → m < 32 → b < 2 ^ k →", "pub shfl_bfly_onto : (k m b : ℕ) → k ≤ 5 → m < 32 → b < 32 →")]),
 ("m24", "shfl_bfly_onto", "statement", "preimage claimed below 16", "k = 0 (w = 1), b = 0, m = 31: the only lane with source 31 is 31",
  [("  (l : ℕ) × (l < 32) × (shfl_j 2 l b (cuda_c 2 (2 ^ k)) ≡ m)", "  (l : ℕ) × (l < 16) × (shfl_j 2 l b (cuda_c 2 (2 ^ k)) ≡ m)")]),
 ("m25", "down_step_out_of_range", "statement", "dropped hypothesis 31 < l + b (its use replaced by omega)", "b = 1, l = 0, x = indicator of lane 1: the stage gives 1, (x 0 + x 0) % 2^32 = 0",
  [("pub down_step_out_of_range : (b : ℕ) (x : ℕ → ℕ) (l : ℕ) → l < 32 → b < 32 → 31 < l + b →", "pub down_step_out_of_range : (b : ℕ) (x : ℕ → ℕ) (l : ℕ) → l < 32 → b < 32 →"),
   ("down_step_out_of_range b x l hl hb h =", "down_step_out_of_range b x l hl hb ="),
   ("  let s = (shfl_down_full l b hl hb).1 h in", "  let s = (shfl_down_full l b hl hb).1 omega in")]),
 ("m26", "down_step_out_of_range", "statement", "reads x (l + b) (the raw, out-of-range source) instead of x l", "b = 1, l = 31, x = indicator of lane 32: the stage gives 0, (x 31 + x 32) % 2^32 = 1",
  [("    down_step b x l ≡ (x l + x l) % 4294967296", "    down_step b x l ≡ (x l + x (l + b)) % 4294967296")]),
 ("m27", "shfl_bfly_wide_examples", "statement", "lane 5 claimed to read lane 7", "width 4, lane 5, b = 6: j = 3",
  [("(shfl_j 2 5 6 (cuda_c 2 (2 ^ 2)) ≡ 3)", "(shfl_j 2 5 6 (cuda_c 2 (2 ^ 2)) ≡ 7)")]),
 ("m28", "shfl_bfly_wide_examples", "statement", "lane 1 claimed to have pval true", "width 4, lane 1, b = 6: pval is false",
  [("(shfl_pval 2 1 6 (cuda_c 2 (2 ^ 2)) ≡ false)", "(shfl_pval 2 1 6 (cuda_c 2 (2 ^ 2)) ≡ true)")]),
 ("m29", "xor_step_agree", "statement", "agreement assumed only on lanes < 16", "b = 0, x = 0, y = indicator of lane 16, l = 16: the model stage gives 0, the literal stage 2",
  [("pub xor_step_agree : (b : ℕ) (x y : ℕ → ℕ) → b < 32 → ((l : ℕ) → l < 32 → x l ≡ y l) →", "pub xor_step_agree : (b : ℕ) (x y : ℕ → ℕ) → b < 32 → ((l : ℕ) → l < 16 → x l ≡ y l) →")]),
 ("m30", "lit_xor_allreduce_eq", "statement", "compared with only four model stages (b = 16, 8, 4, 2)", "v = indicator of lane 1, l = 0: the literal program gives 1, four model stages give 0",
  [("pub lit_xor_allreduce_eq : (v : ℕ → ℕ) (l : ℕ) → l < 32 → lit_xor_allreduce v l ≡ xor_allreduce v l",
    "pub lit_xor_allreduce_eq : (v : ℕ → ℕ) (l : ℕ) → l < 32 → lit_xor_allreduce v l ≡ xor_step 2 (xor_step 4 (xor_step 8 (xor_step 16 v))) l")]),
]

def main():
    src = open(os.path.join(PROJ, "src", "Corollaries.antt"), encoding="utf-8").read()
    os.makedirs(OUTD, exist_ok=True)
    manifest = {"schema": "cc-gpu-machine-model.m2.extras-mutants.manifest.v1", "base_project": PROJ,
                "base_corollaries_sha256": sha(os.path.join(PROJ, "src", "Corollaries.antt")),
                "theory_copy_sha256": sha(os.path.join(PROJ, "src", "GpuWarp.antt")), "mutants": []}
    for mid, target, kind, what, why, edits in M:
        d = os.path.join(OUTD, mid)
        if os.path.exists(d):
            sys.exit("exists already: " + d)
        s = src
        for old, new in edits:
            n = s.count(old)
            if n != 1:
                sys.exit("%s: edit matched %d times: %r" % (mid, n, old[:70]))
            s = s.replace(old, new)
        os.makedirs(os.path.join(d, "src"))
        shutil.copyfile(os.path.join(PROJ, "antt-project.json"), os.path.join(d, "antt-project.json"))
        shutil.copyfile(os.path.join(PROJ, "src", "Lib.antt"), os.path.join(d, "src", "Lib.antt"))
        shutil.copyfile(os.path.join(PROJ, "src", "GpuWarp.antt"), os.path.join(d, "src", "GpuWarp.antt"))
        with open(os.path.join(d, "src", "Corollaries.antt"), "w", encoding="utf-8") as f:
            f.write(s)
        manifest["mutants"].append({"id": mid, "target": target, "kind": kind, "what": what, "why_false": why,
                                    "edits": [{"old": o, "new": n} for o, n in edits],
                                    "corollaries_sha256": sha(os.path.join(d, "src", "Corollaries.antt")),
                                    "theory_copy_sha256": sha(os.path.join(d, "src", "GpuWarp.antt"))})
    with open(os.path.join(OUTD, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("wrote", len(M), "mutants to", OUTD)

if __name__ == "__main__":
    main()
