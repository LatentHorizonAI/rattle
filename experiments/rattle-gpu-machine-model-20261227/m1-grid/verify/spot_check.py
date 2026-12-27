#!/usr/bin/env python3
"""Verifier spot checks of the m1-grid oracle: values worked out by hand from the CUDA guide
(thread ID x + y*Dx + z*Dx*Dy, warps of 32 consecutive IDs, lane mask = existing threads,
grid-stride loop for (k = g; k < n; k += P), CC 7.5 limits) and exact sentinel boundaries."""
import ctypes, json, sys
U32, U64 = ctypes.c_uint32, ctypes.c_uint64
M64, M32 = (1 << 64) - 1, (1 << 32) - 1
lib = ctypes.CDLL(sys.argv[1])
def f(name, argt, rt):
    g = getattr(lib, name); g.argtypes = argt; g.restype = rt; return g
tl = f("gpu_mm_grid_thread_linear", [U32]*6, U64); cl = f("gpu_mm_grid_cta_linear", [U32]*6, U64)
tx = f("gpu_mm_grid_thread_x", [U64, U32, U32, U32], U32); ty = f("gpu_mm_grid_thread_y", [U64, U32, U32, U32], U32)
tz = f("gpu_mm_grid_thread_z", [U64, U32, U32, U32], U32); gid = f("gpu_mm_grid_global_id", [U64]*3, U64)
wp = f("gpu_mm_grid_warp", [U64], U64); ln = f("gpu_mm_grid_lane", [U64], U32); wpc = f("gpu_mm_grid_warps_per_cta", [U64], U64)
al = f("gpu_mm_grid_active_lanes", [U64]*2, U32); lm = f("gpu_mm_grid_lane_mask", [U64]*2, U32)
so = f("gpu_mm_grid_stride_owner", [U64]*2, U64); si = f("gpu_mm_grid_stride_iter", [U64]*2, U64)
st = f("gpu_mm_grid_stride_trips", [U64]*3, U64)
bo = f("gpu_mm_grid_sm75_block_ok", [U32]*3, U32); go = f("gpu_mm_grid_sm75_grid_ok", [U32]*3, U32)
A, B = 3570783445, 1722007169          # A * B * 3 == 2^64 - 1 exactly
assert A * B * 3 == M64
cases = [
 ("thread_linear (1,2,1) in (4,3,2) = 1+2*4+1*12", tl(1,2,1,4,3,2), 21),
 ("thread_linear last thread (3,2,1) in (4,3,2)", tl(3,2,1,4,3,2), 23),
 ("thread_linear x out of range", tl(4,0,0,4,3,2), M64),
 ("thread_linear zero extent", tl(0,0,0,0,1,1), M64),
 ("thread_linear T = 2^64-1 exactly, first thread", tl(0,0,0,A,B,3), 0),
 ("thread_linear T = 2^64-1 exactly, last thread", tl(A-1,B-1,2,A,B,3), M64-1),
 ("thread_linear T > 2^64-1 (ntz=4)", tl(0,0,0,A,B,4), M64),
 ("cta_linear T = 2^64-1 exactly, last CTA", cl(A-1,B-1,2,A,B,3), M64-1),
 ("cta_linear (2,1,0) in grid (3,2,1) = 2+1*3", cl(2,1,0,3,2,1), 5),
 ("thread_x of 21 in (4,3,2)", tx(21,4,3,2), 1), ("thread_y of 21", ty(21,4,3,2), 2), ("thread_z of 21", tz(21,4,3,2), 1),
 ("thread_x of 24 = T (out of range)", tx(24,4,3,2), M32),
 ("thread_x of 2^64-2 in (A,B,3)", tx(M64-1,A,B,3), A-1), ("thread_y of 2^64-2", ty(M64-1,A,B,3), B-1),
 ("thread_z of 2^64-2", tz(M64-1,A,B,3), 2),
 ("thread_z with nty = 0", tz(0,1,0,1), M32),
 ("global_id CTA 5 thread 7 of 256", gid(5,7,256), 1287),
 ("global_id t = T", gid(0,256,256), M64), ("global_id T = 0", gid(0,0,0), M64),
 ("global_id largest valid 2^64-2", gid(M64-1,0,1), M64-1), ("global_id 2^64-1 (sentinel range)", gid(M64,0,1), M64),
 ("warp 37", wp(37), 1), ("lane 37", ln(37), 5), ("warp 2^64-1", wp(M64), (1 << 59) - 1), ("lane 2^64-1", ln(M64), 31),
 ("warps_per_cta 0", wpc(0), 0), ("warps_per_cta 1", wpc(1), 1), ("warps_per_cta 32", wpc(32), 1),
 ("warps_per_cta 33", wpc(33), 2), ("warps_per_cta 1024", wpc(1024), 32), ("warps_per_cta 2^64-1", wpc(M64), 1 << 59),
 ("active_lanes T=33 w=0", al(33,0), 32), ("active_lanes T=33 w=1", al(33,1), 1), ("active_lanes T=33 w=2", al(33,2), 0),
 ("active_lanes T=70 w=2", al(70,2), 6),
 ("lane_mask T=33 w=1", lm(33,1), 0x1), ("lane_mask T=70 w=2", lm(70,2), 0x3F), ("lane_mask T=64 w=1", lm(64,1), 0xFFFFFFFF),
 ("lane_mask T=64 w=2", lm(64,2), 0), ("lane_mask T=31 w=0", lm(31,0), 0x7FFFFFFF), ("lane_mask T=0 w=0", lm(0,0), 0),
 ("lane_mask T=2^64-1 w=T/32", lm(M64, M64 // 32), 0x7FFFFFFF), ("lane_mask huge w", lm(5, M64), 0),
 ("stride_owner k=37 P=10", so(37,10), 7), ("stride_iter k=37 P=10", si(37,10), 3),
 ("stride_owner k=2^64-2 P=2^64-1", so(M64-1,M64), M64-1), ("stride_iter k=2^64-2 P=2^64-1", si(M64-1,M64), 0),
 ("stride_iter k=2^64-2 P=1", si(M64-1,1), M64-1), ("stride_owner P=0", so(3,0), M64), ("stride_iter k=2^64-1", si(M64,1), M64),
 ("stride_trips n=37 P=10 g=7: 7,17,27", st(37,10,7), 3), ("stride_trips n=37 P=10 g=6: 6,16,26,36", st(37,10,6), 4),
 ("stride_trips g = n", st(37,10,37), 0), ("stride_trips n=2^64-2 P=1 g=0", st(M64-1,1,0), M64-1),
 ("stride_trips P=0", st(5,0,0), M64), ("stride_trips g >= P still counted", st(100,10,15), 9),
 ("sm75_block 1024x1x1", bo(1024,1,1), 1), ("sm75_block 32x32x1", bo(32,32,1), 1), ("sm75_block 32x32x2 (2048 thr)", bo(32,32,2), 0),
 ("sm75_block 1x1x64", bo(1,1,64), 1), ("sm75_block 1x1x65", bo(1,1,65), 0), ("sm75_block 1025x1x1", bo(1025,1,1), 0),
 ("sm75_block 0x1x1", bo(0,1,1), 0), ("sm75_block 16x16x4", bo(16,16,4), 1),
 ("sm75_grid max", go(2147483647,65535,65535), 1), ("sm75_grid x=2^31", go(2147483648,1,1), 0),
 ("sm75_grid y=65536", go(1,65536,1), 0), ("sm75_grid z=65536", go(1,1,65536), 0), ("sm75_grid x=0", go(0,1,1), 0),
]
bad = [(n, g, w) for n, g, w in cases if g != w]
for n, g, w in cases:
    print(("OK  " if g == w else "BAD ") + n, g, w)
print(json.dumps({"cases": len(cases), "mismatches": len(bad), "bad": bad}))
