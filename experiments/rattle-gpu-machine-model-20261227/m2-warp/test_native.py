#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Native test of the proved M2 oracle (runs/final/gpu_mm_warp_proved.so), run with python3 -I.

Every export is compared with an independent reference written from the PTX ISA text and
shared/SHFL_SPEC.md (not translated from the Rattle code or the AnTT model):
  * gpu_mm_warp_shfl_src: exhaustively over mode (4) x lane (32) x b (32) x c (all 8192 values of
    bits 0..12) = 33,554,432 cases, by a C harness (cc) whose reference follows SHFL_SPEC literally
    (signed j for up, C's ~ for the complement), plus 2,000,000 random cases with high bits set in
    mode, lane, b and c (the export takes mode & 3 and lane & 31, as documented).
  * gpu_mm_warp_ballot / any / all / uni: 1,000,000 random (active, pred) pairs plus all pairs of
    edge words, against a per-lane Python reference (bit l = lane l).
  * gpu_mm_warp_popc: 1,000,000 random words plus edge words, against bin(x).count("1").
  * gpu_mm_warp_cuda_c: mode 0..7 x width 0..64 against CUDA's formula for widths 1..32
    (SHFL_SPEC) and the documented clamp for other widths. The 264 cases with width outside 1..32
    test the module's documented convention (the same clamp as gpu_mm_warp.rt), not CUDA, which
    defines c only for power-of-two widths up to 32.

Usage: python3 -I test_native.py [LIB [OUT [HARNESS_DIR]]]. The C harness (shfl_harness.c and its
binary) is written to HARNESS_DIR, by default the folder "native" beside OUT, never beside this script.
v2 (2026-12-27, after review): the harness folder follows OUT (v1 always wrote native/ beside the script)
and OUT defaults to receipts/v2/native_test.json; the references and the case lists are unchanged.
"""
import ctypes, hashlib, json, os, random, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "runs", "final", "gpu_mm_warp_proved.so")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "receipts", "v2", "native_test.json")
NATIVE = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(OUT)), "native")

C_HARNESS = r'''
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
typedef uint32_t (*shfl_fn)(uint32_t, uint32_t, uint32_t, uint32_t);

/* Reference transcribed from shared/SHFL_SPEC.md (PTX shfl.sync.mode.b32). */
static uint32_t ref_shfl(uint32_t mode, uint32_t laneid, uint32_t b, uint32_t c) {
    int lane = (int)(laneid & 31u);             /* %laneid is 0..31 */
    int bval = (int)(b & 0x1f);
    int cval = (int)(c & 0x1f);
    int segmask = (int)((c >> 8) & 0x1f);
    int maxLane = (lane & segmask) | (cval & ~segmask);
    int minLane = (lane & segmask);
    int j, pval;
    switch (mode & 3u) {
    case 0: j = lane - bval; pval = (j >= maxLane); break;          /* up, signed */
    case 1: j = lane + bval; pval = (j <= maxLane); break;          /* down */
    case 2: j = lane ^ bval; pval = (j <= maxLane); break;          /* bfly */
    default: j = minLane | (bval & ~segmask); pval = (j <= maxLane); break;  /* idx */
    }
    if (!pval) j = lane;
    return (uint32_t)j | ((uint32_t)pval << 5);
}

/* A deliberately wrong reference (down compares with < instead of <=), to show the harness has teeth. */
static uint32_t wrong_ref(uint32_t mode, uint32_t laneid, uint32_t b, uint32_t c) {
    int lane = (int)(laneid & 31u), bval = (int)(b & 0x1f), cval = (int)(c & 0x1f), segmask = (int)((c >> 8) & 0x1f);
    int maxLane = (lane & segmask) | (cval & ~segmask);
    if ((mode & 3u) == 1) { int j = lane + bval; int pval = (j < maxLane); if (!pval) j = lane; return (uint32_t)j | ((uint32_t)pval << 5); }
    return ref_shfl(mode, laneid, b, c);
}

static uint64_t s = 0x9E3779B97F4A7C15ull;
static uint32_t rnd(void) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)(s >> 16); }

int main(int argc, char **argv) {
    void *h = dlopen(argv[1], RTLD_NOW);
    if (!h) { printf("{\"error\": \"dlopen\"}\n"); return 2; }
    shfl_fn f = (shfl_fn)dlsym(h, "gpu_mm_warp_shfl_src");
    if (!f) { printf("{\"error\": \"dlsym\"}\n"); return 2; }
    uint64_t cases = 0, mism = 0, pval_true = 0, srcs_not_self = 0, wrong_detected = 0;
    uint32_t first[4] = {0, 0, 0, 0}; uint32_t got0 = 0, want0 = 0;
    for (uint32_t mode = 0; mode < 4; mode++)
      for (uint32_t lane = 0; lane < 32; lane++)
        for (uint32_t b = 0; b < 32; b++)
          for (uint32_t c = 0; c < 8192; c++) {
            uint32_t got = f(mode, lane, b, c), want = ref_shfl(mode, lane, b, c);
            cases++;
            if (want & 32u) pval_true++;
            if ((want & 31u) != lane) srcs_not_self++;
            if (got != want) { if (!mism) { first[0]=mode; first[1]=lane; first[2]=b; first[3]=c; got0=got; want0=want; } mism++; }
            if (got != wrong_ref(mode, lane, b, c)) wrong_detected++;
          }
    uint64_t rcases = 0, rmism = 0;
    for (int i = 0; i < 2000000; i++) {
        uint32_t mode = rnd(), lane = rnd(), b = rnd(), c = rnd();
        if (i & 1) { mode &= 3u; lane &= 31u; }   /* half: in-range mode/lane, random high bits of b and c */
        uint32_t got = f(mode, lane, b, c), want = ref_shfl(mode, lane, b, c);
        rcases++; if (got != want) rmism++;
    }
    printf("{\"exhaustive_cases\": %llu, \"exhaustive_mismatches\": %llu, \"exhaustive_pval_true\": %llu, "
           "\"exhaustive_source_not_self\": %llu, \"random_highbit_cases\": %llu, \"random_highbit_mismatches\": %llu, "
           "\"wrong_reference_differences\": %llu, \"first_mismatch\": [%u, %u, %u, %u, %u, %u]}\n",
           (unsigned long long)cases, (unsigned long long)mism, (unsigned long long)pval_true,
           (unsigned long long)srcs_not_self, (unsigned long long)rcases, (unsigned long long)rmism,
           (unsigned long long)wrong_detected, first[0], first[1], first[2], first[3], got0, want0);
    return 0;
}
'''

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()

def ref_votes(a, p):
    """Per-lane PTX semantics: lane l is active iff bit l of a; its predicate is bit l of p."""
    ballot, any_, all_, seen_t, seen_f = 0, 0, 1, False, False
    for l in range(32):
        if (a >> l) & 1:
            if (p >> l) & 1:
                ballot |= 1 << l
                any_ = 1
                seen_t = True
            else:
                all_ = 0
                seen_f = True
    uni = 0 if (seen_t and seen_f) else 1
    return ballot, any_, all_, uni

def ref_cuda_c(mode, width):
    if 1 <= width <= 32:
        cw = (32 - width) << 8
        return cw if (mode & 3) == 0 else (cw | 0x1f)
    s = (32 - width) if width < 32 else 0       # documented clamp outside CUDA's domain
    return s * 256 + (0 if (mode & 3) == 0 else 31)

def main():
    t0 = time.time()
    lib = ctypes.CDLL(LIB)
    u32 = ctypes.c_uint32
    fns = {}
    for name, nargs in [("gpu_mm_warp_shfl_src", 4), ("gpu_mm_warp_ballot", 2), ("gpu_mm_warp_popc", 1),
                        ("gpu_mm_warp_any", 2), ("gpu_mm_warp_all", 2), ("gpu_mm_warp_uni", 2),
                        ("gpu_mm_warp_cuda_c", 2)]:
        f = getattr(lib, name)
        f.argtypes = [u32] * nargs
        f.restype = u32
        fns[name] = f
    res = {"schema": "cc-gpu-machine-model.m2.native-test.v2", "library": LIB, "library_sha256": sha256(LIB),
           "script": os.path.abspath(__file__), "script_sha256": sha256(os.path.abspath(__file__)),
           "harness_dir": os.path.abspath(NATIVE), "exports": sorted(fns), "checks": {}}

    # 1. shfl_src exhaustively, in C
    os.makedirs(NATIVE, exist_ok=True)
    src = os.path.join(NATIVE, "shfl_harness.c")
    exe = os.path.join(NATIVE, "shfl_harness")
    with open(src, "w") as f:
        f.write(C_HARNESS)
    subprocess.run(["cc", "-O2", "-o", exe, src, "-ldl"], check=True)
    out = subprocess.run([exe, LIB], check=True, capture_output=True, text=True).stdout
    sh = json.loads(out)
    if sh["exhaustive_mismatches"] == 0:
        sh["first_mismatch"] = None
    sh["harness_has_teeth"] = sh["wrong_reference_differences"] > 0
    # a few spot checks through ctypes too (the same library, other loader)
    rng = random.Random(20261227)
    spot = 0
    for _ in range(20000):
        m, l, b, c = rng.randrange(4), rng.randrange(32), rng.randrange(32), rng.randrange(8192)
        lane = l
        bval, cval, seg = b & 31, c & 31, (c >> 8) & 31
        maxl = (lane & seg) | (cval & (~seg & 31))
        if m == 0:
            j = lane - bval; p = j >= maxl
        elif m == 1:
            j = lane + bval; p = j <= maxl
        elif m == 2:
            j = lane ^ bval; p = j <= maxl
        else:
            j = (lane & seg) | (bval & (~seg & 31)); p = j <= maxl
        if not p:
            j = lane
        if fns["gpu_mm_warp_shfl_src"](m, l, b, c) != (j | (int(p) << 5)):
            spot += 1
    sh["ctypes_spot_cases"] = 20000
    sh["ctypes_spot_mismatches"] = spot
    sh["harness_c_sha256"] = sha256(src)
    res["checks"]["gpu_mm_warp_shfl_src"] = sh

    # 2. votes and ballot
    edges = [0, 1, 2, 3, 0xFFFFFFFF, 0xFFFFFFFE, 0x7FFFFFFF, 0x80000000, 0x55555555, 0xAAAAAAAA,
             0x0000FFFF, 0xFFFF0000, 0x00FF00FF, 0x0F0F0F0F, 0x12345678, 0xDEADBEEF]
    edges += [1 << k for k in range(32)] + [0xFFFFFFFF ^ (1 << k) for k in range(32)]
    pairs = [(a, p) for a in edges for p in edges]
    pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(1000000)]
    # sparse/dense actives, so that all/uni are exercised in both outcomes
    pairs += [(a, a | rng.getrandbits(32)) for a in (rng.getrandbits(32) for _ in range(50000))]
    pairs += [(a, a & ~(1 << rng.randrange(32)) & 0xFFFFFFFF) for a in (rng.getrandbits(32) for _ in range(50000))]
    pairs += [(a, 0) for a in (rng.getrandbits(32) for _ in range(20000))]
    vote_stats = {n: {"cases": 0, "mismatches": 0, "ones": 0} for n in ("ballot", "any", "all", "uni")}
    first = {}
    fb, fa, fl, fu = (fns["gpu_mm_warp_ballot"], fns["gpu_mm_warp_any"], fns["gpu_mm_warp_all"], fns["gpu_mm_warp_uni"])
    for a, p in pairs:
        rb, ra, rl, ru = ref_votes(a, p)
        for name, got, want in (("ballot", fb(a, p), rb), ("any", fa(a, p), ra), ("all", fl(a, p), rl), ("uni", fu(a, p), ru)):
            st = vote_stats[name]
            st["cases"] += 1
            if name != "ballot" and want == 1:
                st["ones"] += 1
            if got != want:
                st["mismatches"] += 1
                first.setdefault(name, [a, p, got, want])
    for name, st in vote_stats.items():
        if name == "ballot":
            del st["ones"]
        st["first_mismatch"] = first.get(name)
        res["checks"]["gpu_mm_warp_" + name] = st

    # 3. popc
    words = edges + [rng.getrandbits(32) for _ in range(1000000)]
    pm, pf = 0, None
    fp = fns["gpu_mm_warp_popc"]
    for x in words:
        got, want = fp(x), bin(x).count("1")
        if got != want:
            pm += 1
            pf = pf or [x, got, want]
    res["checks"]["gpu_mm_warp_popc"] = {"cases": len(words), "mismatches": pm, "first_mismatch": pf}

    # 4. cuda_c
    cm, cf, cc_cases, in_domain, cm_in = 0, None, 0, 0, 0
    fc = fns["gpu_mm_warp_cuda_c"]
    for mode in range(8):
        for width in range(65):
            got, want = fc(mode, width), ref_cuda_c(mode, width)
            cc_cases += 1
            in_domain += 1 if 1 <= width <= 32 else 0
            if got != want:
                cm += 1
                cm_in += 1 if 1 <= width <= 32 else 0
                cf = cf or [mode, width, got, want]
    res["checks"]["gpu_mm_warp_cuda_c"] = {"cases": cc_cases, "cases_with_cuda_width_1_to_32": in_domain,
                                           "cases_outside_cuda_domain_documented_convention": cc_cases - in_domain,
                                           "mismatches": cm, "mismatches_with_cuda_width_1_to_32": cm_in,
                                           "first_mismatch": cf}

    total_cases = 0
    total_mism = 0
    for name, st in res["checks"].items():
        if name == "gpu_mm_warp_shfl_src":
            total_cases += st["exhaustive_cases"] + st["random_highbit_cases"] + st["ctypes_spot_cases"]
            total_mism += st["exhaustive_mismatches"] + st["random_highbit_mismatches"] + st["ctypes_spot_mismatches"]
        else:
            total_cases += st["cases"]
            total_mism += st["mismatches"]
    res["total_cases"] = total_cases
    res["total_mismatches"] = total_mism
    res["status"] = "passed" if (total_mism == 0 and sh["harness_has_teeth"]) else "failed"
    res["elapsed_s"] = round(time.time() - t0, 2)
    res["scope"] = ("Tests the compiled oracle against independent references of the PTX/SHFL_SPEC rule on this host. "
                    "It runs no GPU; agreement with silicon is a separate check. The cuda_c cases with width outside "
                    "1..32 test the module's documented clamp convention, not CUDA. The shfl reference and the model "
                    "both follow shared/SHFL_SPEC.md, so a fault in SHFL_SPEC itself would not be detected here.")
    with open(OUT, "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    print(json.dumps({"status": res["status"], "total_cases": total_cases, "total_mismatches": total_mism,
                      "elapsed_s": res["elapsed_s"]}))
    return 0 if total_mism == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
