# Sharper conditional softmax/VJP error bounds

This extends the checked conditional error chain (public 9073e73410902f7d74b7890af7d05afbaa8d8141), for the same decoded block256 schedule under its explicit participation, shape, leaf provenance, visibility and arithmetic assumptions.

## Mathematical result

Let p and q be ideal and approximate nonnegative probabilities, E_i a certified absolute difference, upstream g_i with per-coordinate checked radius H_i ≥ |g_i| and H_i ≤ G, m = sum p_j g_j, and n the actual rounded dot. Let ed be the independently certified sum of rounded dot product and tree residuals.

The dot bound is now D = ed + sum H_j E_j, no larger than ed + G sum E_j; choose H_j = |g_j|. A separate independently checked center radius C_i ≥ |g_i−m| replaces 2G and is no worse if C_i ≤ 2G. The final error of the actual rounded gradient y_i obeys

`|y_i−p_i(g_i−m)| ≤ ey_i + q_i es_i + E_i C_i + q_i D`.

Here ey and es are the separately supplied final multiplication and subtraction residuals. Exact ideal probabilities and mean, actual dot leaves and their tree equality, and each component witness must be connected to the same admitted row. A theorem compares the two bounds using identical certified radii and premises.

A further exact identity removes double-counting of the selected weight error in normalization. For ideal mass S>0, actual rounded mass T>0, p=w/S in [0,1], selected raw residual a=v−w with |a|≤d and separately witnessed complement residual o with |o|≤O and T−S=a+o,

`|v/T−p| ≤ ((1−p)d+p O)/T`.

With the supplied reciprocal error er and actual normalization multiply residual em, add em+v er. Choosing O=sum(other raw radii)+mass tree radius yields the complement-aware bound; using that value requires the independent complement provenance, not arbitrarily subtracting d from an unrelated total bound. This is conditional exact rational arithmetic, not a proof of true transcendental exponentiation, physical SFU errors, complete IEEE machine behavior, or actual GPU execution. Both masses must be positive; zero weights are permitted, zero total mass is not.

## Evidence

- Actual checked theorem, typing and verdict pass; native constant42 smoke only. Four false variants rejected: omit coordinate tail, omit sharp-center probability error, omit complementary mass residual, omit dot-rounding residual.
- Independent exact Fraction oracle: original 72 synthetic 256-element rows, plus 24 cancellation/skew rows = 24,576 gradient components. All tightened strictly, median new/old 0.3335699, maximum old 0.15820564 vs new 0.01577665; maximum actual conditional error 0.00586091. Includes 3022 underflows and zero-mass abstention.
- Separate exact pinned peer trace comparison: 12 rows,3072 components. Existing native checker used Q24 **global** bounds; proposed sharper Q24 arithmetic is independently evaluated in Python, not native qualified. Old vs new worst Q24 bound 13.91912645→6.80531043; median new/old of positive bounds 0.423639; 1408 components strict, others unchanged including zero bounds. Maximum actual gradient residual 0.01469945. Exact rational worst old 0.12226958→new 0.04441398; median ratio 0.434549. These are distinct maxima and ratios, not achieved GPU accuracy. For the tiny residual row3, actual 2.62768e−24, exact refined bound 2.62769e−24 but Q24 bound 0.125001, exposing quantization limitations. Decreasing that grid error requires more precise/scale-aware checked arithmetic, not unproved removal of outward rounding.
- Peer ideal reference values are exact rational points derived from finite Decimal exp90 values; NOT certified real exp enclosures. Independent synthetic oracle uses exact dyadic ideal weights and artificial supplied SFU errors. No NVIDIA MUFU/driver or performance claim.

Run `python oracle.py` independently; `peer_compare.py <pinned peer certificate artifact directory>` verifies exact peer source SHA and underlying source/trace pins before reproducing. It does not execute native checker or write to the peer directory; set PYTHONDONTWRITEBYTECODE=1. The peer trace is synthetic and separately published. Run `RATTLE_CLOSURE_DIR=<pinned closure> bash prove.sh`, then generate named mutants using `python make_mutants.py .`. No --unproved fallback.
