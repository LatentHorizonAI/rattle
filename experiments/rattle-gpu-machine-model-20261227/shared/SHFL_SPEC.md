# shfl.sync source-lane rule (shared by m2-warp and silicon)

Transcribed from the PTX ISA description of `shfl.sync.mode.b32 d[|p], a, b, c, membermask;`
(mode = up | down | bfly | idx). Implement it independently in each place that uses it.

    lane     = %laneid            (0..31)
    bval     = b & 0x1f
    cval     = c & 0x1f
    segmask  = (c >> 8) & 0x1f
    maxLane  = (lane & segmask) | (cval & ~segmask)      (5-bit values)
    minLane  = (lane & segmask)
    up:    j = lane - bval;  pval = (j >= maxLane)    -- signed: with naturals, pval = (bval + maxLane <= lane)
    down:  j = lane + bval;  pval = (j <= maxLane)
    bfly:  j = lane ^ bval;  pval = (j <= maxLane)
    idx:   j = minLane | (bval & ~segmask);  pval = (j <= maxLane)
    if !pval: j = lane                                   -- copy from own lane
    d = a[j]; p = pval
    Result is undefined if lane j is inactive or not in membermask, or the executing lane is not in membermask.

Mode codes used in every export and data file: up = 0, down = 1, bfly = 2, idx = 3.
CUDA width encoding (width w in {1,2,4,8,16,32}):
  __shfl_up_sync:                      c = (32 - w) << 8
  __shfl_down/xor/sync (down,bfly,idx): c = ((32 - w) << 8) | 0x1f
Packed source result used by oracles and checkers: j | (pval << 5)   (so 0..63).
