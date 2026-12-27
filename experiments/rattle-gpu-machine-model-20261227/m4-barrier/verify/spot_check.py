#!/usr/bin/env python3
# Hand-computed spot checks of the proved oracle (values worked out from the PTX bar.sync description by hand).
import ctypes, sys
so = sys.argv[1]
L = ctypes.CDLL(so); U32, U64 = ctypes.c_uint32, ctypes.c_uint64
def f(n, a, r):
    g = getattr(L, n); g.argtypes = a; g.restype = r; return g
arrive = f("gpu_mm_barrier_arrive", [U32]*3, U64)
released = f("gpu_mm_barrier_released", [U32]*2, U32)
vcount = f("gpu_mm_barrier_valid_count", [U32]*2, U32)
vid = f("gpu_mm_barrier_valid_id", [U32], U32)
blocks = f("gpu_mm_barrier_blocks", [U32]*3, U32)
race = f("gpu_mm_barrier_pair_race", [U32]*4, U32)
H = 2**32
cases = [
 # 31 threads already arrived at a 32-thread barrier, generation 5: the 32nd arrival completes it -> (0, 6)
 ("arrive(31,32,5)", arrive(31, 32, 5), 6 * H + 0),
 # first arrival of a fresh generation 5 -> (1, 5)
 ("arrive(0,32,5)", arrive(0, 32, 5), 5 * H + 1),
 # 30 arrived, expected 32: 31st arrival does not complete -> (31, 5)
 ("arrive(30,32,5)", arrive(30, 32, 5), 5 * H + 31),
 # expected count 1: every arrival completes; generation 2^32-1 wraps to 0 in the 32-bit report
 ("arrive(0,1,2^32-1)", arrive(0, 1, H - 1), 0),
 # CTA of 1024 threads (default count): 1023 arrived + 1 -> release
 ("arrive(1023,1024,0)", arrive(1023, 1024, 0), 1 * H + 0),
 ("released(31,32)", released(31, 32), 1), ("released(30,32)", released(30, 32), 0),
 ("released(2^32-1,2^32-1)", released(H - 1, H - 1), 1),
 # thread counts: multiple of 32, positive, at most CTA size rounded up to warps
 ("valid_count(32,1)", vcount(32, 1), 1), ("valid_count(64,33)", vcount(64, 33), 1),
 ("valid_count(64,32)", vcount(64, 32), 0), ("valid_count(0,1024)", vcount(0, 1024), 0),
 ("valid_count(1024,1024)", vcount(1024, 1024), 1), ("valid_count(1056,1024)", vcount(1056, 1024), 0),
 ("valid_count(48,1024)", vcount(48, 1024), 0), ("valid_count(2^32-32,2^32-1)", vcount(H - 32, H - 1), 1),
 ("valid_id(15)", vid(15), 1), ("valid_id(16)", vid(16), 0), ("valid_id(0)", vid(0), 1),
 # bar.sync (kind 0) waits unless its own arrival completes; bar.arrive (any other kind) never waits
 ("blocks(0,30,32)", blocks(0, 30, 32), 1), ("blocks(0,31,32)", blocks(0, 31, 32), 0),
 ("blocks(1,0,32)", blocks(1, 0, 32), 0), ("blocks(7,0,64)", blocks(7, 0, 64), 0),
 # 2-thread one-op race: St vs Ld same address races; Ld/Ld, St/Comp, different addresses do not
 ("pair_race(St5,Ld5)", race(1, 5, 0, 5), 1), ("pair_race(Ld5,St5)", race(0, 5, 1, 5), 1),
 ("pair_race(St5,St5)", race(1, 5, 1, 5), 1), ("pair_race(Ld5,Ld5)", race(0, 5, 0, 5), 0),
 ("pair_race(St5,Comp5)", race(1, 5, 2, 5), 0), ("pair_race(St5,Ld6)", race(1, 5, 0, 6), 0),
]
bad = 0
for name, got, want in cases:
    ok = got == want; bad += not ok
    print(f"{name:32s} got={got} want={want} {'ok' if ok else 'MISMATCH'}")
print(f"SPOT_CHECKS={len(cases)} MISMATCHES={bad}")
