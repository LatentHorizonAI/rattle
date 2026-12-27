#!/usr/bin/env python3
"""Verifier's hand-computed values (worked out on paper from the PTX shfl.sync pseudocode and the CUDA guide),
checked against the proved library via ctypes. No formula is shared with the builder's code."""
import ctypes, json, sys
LIB = sys.argv[1]
lib = ctypes.CDLL(LIB)
u = ctypes.c_uint32
# (function, args, expected, why)
CASES = [
 ("shfl_src", (0, 0, 1, 0), 0,  "up full width, lane 0, delta 1: j=-1 < maxLane 0, pval false, own lane"),
 ("shfl_src", (0, 5, 3, 0), 34, "up full width: j=2, pval true -> 2|32"),
 ("shfl_src", (1, 30, 4, 31), 30, "down full width: 34 > 31, pval false, own lane"),
 ("shfl_src", (1, 3, 4, 6175), 39, "down width 8 (c=(24<<8)|31): j=7 <= maxLane 7"),
 ("shfl_src", (1, 4, 4, 6175), 4,  "down width 8: lane 4 + 4 = 8 leaves segment [0,7], own lane"),
 ("shfl_src", (1, 12, 3, 6175), 47, "down width 8: lane 12 -> 15, segment [8,15]"),
 ("shfl_src", (2, 5, 3, 31), 38, "xor full width: 5^3=6"),
 ("shfl_src", (2, 5, 6, 7199), 35, "xor width 4 (c=(28<<8)|31), laneMask 6 >= width: 5^6=3, earlier group allowed"),
 ("shfl_src", (2, 1, 6, 7199), 1,  "xor width 4: 1^6=7 is a later group -> own value"),
 ("shfl_src", (3, 7, 40, 31), 40, "idx full width: srcLane 40 -> 40 mod 32 = 8, 8|32"),
 ("shfl_src", (3, 13, 3, 6175), 43, "idx width 8: lane 13 in [8,15], src 3 -> lane 11"),
 ("shfl_src", (3, 13, 12, 6175), 44, "idx width 8: src 12 mod 8 = 4 -> lane 12"),
 ("shfl_src", (0, 18, 3, 4096), 18, "up width 16 (c=16<<8): lane 18 is logical lane 2 < delta 3, unchanged"),
 ("shfl_src", (0, 20, 3, 4096), 49, "up width 16: lane 20 -> 17, 17|32"),
 ("ballot", (0xF0F0F0F0, 0xFF00FF00), 0xF000F000, "bitwise active & pred"),
 ("popc", (0xF000F000,), 8, "8 set bits"),
 ("popc", (0xFFFFFFFF,), 32, "all bits"),
 ("popc", (0x80000001,), 2, "bits 0 and 31"),
 ("any", (0, 0xFFFFFFFF), 0, "no active lane"),
 ("any", (0x80000000, 0x80000000), 1, "only lane 31 votes"),
 ("all", (0, 0), 1, "no active lane: vacuously all"),
 ("all", (3, 7), 1, "lanes 0,1 active, both true"),
 ("all", (3, 1), 0, "lane 1 false"),
 ("uni", (3, 1), 0, "lane 0 true, lane 1 false"),
 ("uni", (3, 0), 1, "both active lanes false"),
 ("uni", (3, 0xFFFFFFFC), 1, "inactive lanes' predicates ignored; both active false"),
 ("uni", (3, 3), 1, "both true"),
 ("cuda_c", (0, 16), 4096, "__shfl_up_sync width 16: (32-16)<<8"),
 ("cuda_c", (2, 16), 4127, "__shfl_xor_sync width 16: (16<<8)|0x1f"),
 ("cuda_c", (1, 32), 31, "__shfl_down_sync full width"),
 ("cuda_c", (0, 32), 0, "__shfl_up_sync full width"),
 ("cuda_c", (3, 1), 7967, "__shfl_sync width 1: (31<<8)|0x1f"),
]
bad = []
for fn, args, want, why in CASES:
    f = getattr(lib, "gpu_mm_warp_" + fn)
    f.argtypes = [u] * len(args); f.restype = u
    got = f(*args)
    if got != want:
        bad.append([fn, list(args), got, want, why])
print(json.dumps({"library": LIB, "cases": len(CASES), "mismatches": len(bad), "bad": bad}))
