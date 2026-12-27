# Applies the v2 edits to m2-warp/test_native.py (each replacement must match exactly once).
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
R = [
('''  * gpu_mm_warp_cuda_c: mode 0..7 x width 0..64 against CUDA's formula for widths 1..32
    (SHFL_SPEC) and the documented clamp for other widths.
"""''',
'''  * gpu_mm_warp_cuda_c: mode 0..7 x width 0..64 against CUDA's formula for widths 1..32
    (SHFL_SPEC) and the documented clamp for other widths. The 264 cases with width outside 1..32
    test the module's documented convention (the same clamp as gpu_mm_warp.rt), not CUDA, which
    defines c only for power-of-two widths up to 32.

Usage: python3 -I test_native.py [LIB [OUT [HARNESS_DIR]]]. The C harness (shfl_harness.c and its
binary) is written to HARNESS_DIR, by default the folder "native" beside OUT, never beside this script.
v2 (2026-12-27, after review): the harness folder follows OUT (v1 always wrote native/ beside the script)
and OUT defaults to receipts/v2/native_test.json; the references and the case lists are unchanged.
"""'''),
('''OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "receipts", "native_test.json")
NATIVE = os.path.join(HERE, "native")''',
'''OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "receipts", "v2", "native_test.json")
NATIVE = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(OUT)), "native")'''),
('''    res = {"schema": "cc-gpu-machine-model.m2.native-test.v1", "library": LIB, "library_sha256": sha256(LIB),
           "exports": sorted(fns), "checks": {}}''',
'''    res = {"schema": "cc-gpu-machine-model.m2.native-test.v2", "library": LIB, "library_sha256": sha256(LIB),
           "script": os.path.abspath(__file__), "script_sha256": sha256(os.path.abspath(__file__)),
           "harness_dir": os.path.abspath(NATIVE), "exports": sorted(fns), "checks": {}}'''),
('''    src = os.path.join(NATIVE, "shfl_harness.c")''',
'''    os.makedirs(NATIVE, exist_ok=True)
    src = os.path.join(NATIVE, "shfl_harness.c")'''),
('''    cm, cf, cc_cases, in_domain = 0, None, 0, 0''',
'''    cm, cf, cc_cases, in_domain, cm_in = 0, None, 0, 0, 0'''),
('''                cm += 1
                cf = cf or [mode, width, got, want]''',
'''                cm += 1
                cm_in += 1 if 1 <= width <= 32 else 0
                cf = cf or [mode, width, got, want]'''),
('''    res["checks"]["gpu_mm_warp_cuda_c"] = {"cases": cc_cases, "cases_with_cuda_width_1_to_32": in_domain,
                                           "mismatches": cm, "first_mismatch": cf}''',
'''    res["checks"]["gpu_mm_warp_cuda_c"] = {"cases": cc_cases, "cases_with_cuda_width_1_to_32": in_domain,
                                           "cases_outside_cuda_domain_documented_convention": cc_cases - in_domain,
                                           "mismatches": cm, "mismatches_with_cuda_width_1_to_32": cm_in,
                                           "first_mismatch": cf}'''),
('''                    "It runs no GPU; agreement with silicon is a separate check.")''',
'''                    "It runs no GPU; agreement with silicon is a separate check. The cuda_c cases with width outside "
                    "1..32 test the module's documented clamp convention, not CUDA. The shfl reference and the model "
                    "both follow shared/SHFL_SPEC.md, so a fault in SHFL_SPEC itself would not be detected here.")'''),
]
for old, new in R:
    n = s.count(old)
    if n != 1:
        sys.exit("pattern matched %d times: %r" % (n, old[:60]))
    s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched", p)
