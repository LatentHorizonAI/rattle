#!/usr/bin/env python3
# Hand-computed spot checks (from the PTX ISA / CUDA atomicInc/atomicDec/atomicCAS definitions), not from test_native.py.
import ctypes, sys
lib = ctypes.CDLL(sys.argv[1])
def f(name, n=2):
    g = getattr(lib, "gpu_mm_atomics_" + name); g.argtypes = [ctypes.c_uint32] * n; g.restype = ctypes.c_uint32; return g
cases = [
 ("add", (0xFFFFFFFF, 1), 0), ("add", (0x80000000, 0x80000000), 0), ("add", (5, 7), 12), ("add", (0xFFFFFFFF, 0xFFFFFFFF), 0xFFFFFFFE),
 ("min", (0xFFFFFFFF, 1), 1), ("min", (0x80000000, 0x7FFFFFFF), 0x7FFFFFFF), ("max", (0x80000000, 0x7FFFFFFF), 0x80000000), ("max", (3, 3), 3),
 ("exch", (3, 9), 9), ("exch", (0xFFFFFFFF, 0), 0),
 ("inc", (5, 5), 0), ("inc", (4, 5), 5), ("inc", (7, 5), 0), ("inc", (0, 0), 0), ("inc", (0xFFFFFFFE, 0xFFFFFFFF), 0xFFFFFFFF), ("inc", (0xFFFFFFFF, 0xFFFFFFFF), 0), ("inc", (0, 0xFFFFFFFF), 1),
 ("dec", (0, 5), 5), ("dec", (3, 5), 2), ("dec", (6, 5), 5), ("dec", (5, 5), 4), ("dec", (0, 0), 0), ("dec", (1, 0), 0), ("dec", (0, 0xFFFFFFFF), 0xFFFFFFFF), ("dec", (0xFFFFFFFF, 0xFFFFFFFE), 0xFFFFFFFE),
 ("and", (0xF0F0, 0xFF00), 0xF000), ("or", (0xF0F0, 0xFF00), 0xFFF0), ("xor", (0xF0F0, 0xFF00), 0x0FF0), ("xor", (0xFFFFFFFF, 0xFFFFFFFF), 0),
]
bad = 0
for name, args, want in cases:
    got = f(name)(*args)
    ok = got == want; bad += not ok
    print(f"{name}{tuple(hex(a) for a in args)} -> {hex(got)} want {hex(want)} {'ok' if ok else 'MISMATCH'}")
cas = f("cas", 3)
for args, want in [((3, 3, 9), 9), ((3, 4, 9), 3), ((0, 0, 1), 1), ((1, 0, 1), 1), ((0xFFFFFFFF, 0xFFFFFFFF, 0), 0), ((0x80000000, 0, 7), 0x80000000)]:
    got = cas(*args); ok = got == want; bad += not ok
    print(f"cas{tuple(hex(a) for a in args)} -> {hex(got)} want {hex(want)} {'ok' if ok else 'MISMATCH'}")
# inc cycle with b = 3 from 0: returned values 0,1,2,3,0,1,...
inc = f("inc"); m = 0; seq = []
for _ in range(9): seq.append(m); m = inc(m, 3)
print("inc b=3 returned:", seq, "ok" if seq == [0,1,2,3,0,1,2,3,0] else "MISMATCH"); bad += seq != [0,1,2,3,0,1,2,3,0]
dec = f("dec"); m = 0; seq = []
for _ in range(9): seq.append(m); m = dec(m, 3)
print("dec b=3 returned:", seq, "ok" if seq == [0,3,2,1,0,3,2,1,0] else "MISMATCH"); bad += seq != [0,3,2,1,0,3,2,1,0]
print("SPOTCHECK_BAD", bad)
