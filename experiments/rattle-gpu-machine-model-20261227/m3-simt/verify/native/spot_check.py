# Verifier's hand-computed spot checks (values worked out by hand from the PTX/CUDA meaning of the
# program text in the README: 32-bit wrapping add/sub/mul, unsigned compares), compared with the
# proved library. Not derived from the Rattle code or the builder's test.
import ctypes, sys
lib = ctypes.CDLL(sys.argv[1])
def fn(name, n):
    f = getattr(lib, name); f.argtypes = [ctypes.c_uint32] * n; f.restype = ctypes.c_uint32; return f
taken, not_taken, recon, loopc, anya, demo = (fn("gpu_mm_simt_taken", 2), fn("gpu_mm_simt_not_taken", 2),
    fn("gpu_mm_simt_reconverge", 2), fn("gpu_mm_simt_loop_continue", 2), fn("gpu_mm_simt_any_active", 1), fn("gpu_mm_simt_demo", 2))
hand = [
 ("taken(0xF0F0F0F0,0xFF00FF00)", taken(0xF0F0F0F0, 0xFF00FF00), 0xF000F000),
 ("not_taken(0xF0F0F0F0,0xFF00FF00)", not_taken(0xF0F0F0F0, 0xFF00FF00), 0x00F000F0),
 ("reconverge(0xF000F000,0x00F000F0)", recon(0xF000F000, 0x00F000F0), 0xF0F0F0F0),
 ("reconverge(0x3,0x6) overlapping", recon(0x3, 0x6), 0x7),
 ("loop_continue(0xF,0x5)", loopc(0xF, 0x5), 0x5),
 ("not_taken(0,0) no active lane", not_taken(0, 0), 0),
 ("not_taken(0x80000001,0x1)", not_taken(0x80000001, 0x1), 0x80000000),
 ("taken(0xFFFFFFFF,0x80000000) lane 31", taken(0xFFFFFFFF, 0x80000000), 0x80000000),
 ("any_active(0)", anya(0), 0),
 ("any_active(1)", anya(1), 1),
 ("any_active(0x80000000)", anya(0x80000000), 1),
 ("demo(0,0)", demo(0, 0), 0),
 ("demo(1,0)", demo(1, 0), 1515870810),
 ("demo(1,1)", demo(1, 1), 252645138),
 ("demo(2,5)", demo(2, 5), 21),
 ("demo(3,0x5A5A5A5A) sub wraps", demo(3, 0x5A5A5A5A), 4294967294),
 ("demo(4,2)", demo(4, 2), 13),
 ("demo(6,0xFFFFFFFF) add wraps", demo(6, 0xFFFFFFFF), 125),
 ("demo(7,0)", demo(7, 0), 2273806150),
 ("demo(32,0) lane >= 32", demo(32, 0), 32),
 ("demo(0xFFFFFFFF,1)", demo(0xFFFFFFFF, 1), 2526451374),
]
bad = 0
for name, got, want in hand:
    ok = got == want; bad += (not ok)
    print(("OK  " if ok else "BAD ") + name, got, want)
print("spot_checks", len(hand), "mismatches", bad)
