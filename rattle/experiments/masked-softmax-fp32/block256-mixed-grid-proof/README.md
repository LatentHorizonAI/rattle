# Mixed Q48/Q24 outward arithmetic refinement

This is exact AnTT mathematics refining the split-ceiling arithmetic in the pinned **actual native Q48** row-checker (public c92895eaf952295fe7dde08d276cac8d69944520, sibling block256-row-q48, row_cert.rt SHA 101cb2ada134ab6276df1b827ec851e99b6f52ecedbb8196d54ed9d7165c057d). It integrates the checked sharp conditional rational bounds from public 38a95c2050defb79bf70091ac2ae1e61291d3380. The new sharper native checker is not implemented in this release.

## Checked obligations

- Exact ceiling certificate `Covers(n,d,c) := n <= c*d < n+d`, positive denominator, least integer and uniqueness; exact native quotient-plus-one iff nonzero remainder; shift and nested ceiling identities.
- With B=2^24 and Q=B^2=2^48, the actual high/low multiplication identity produces exactly ceil(a*b/Q), and the mixed magnitude/radius identity exactly ceil(g*e/B). The mass ratio split exactly produces ceil(n*B/t). The native limb-check fallback conditions are unreachable for their exact admitted natural operand bounds. The native local machine width/overflow contracts are separately checked in the sibling source; this theorem is a natural/rational lift of those equations rather than a compiler-to-machine refinement. The oracle checks intermediate arithmetic bounds.
- Rational upper grid `x*scale <= integer` and lower grid reversed. Products use correct output rescaling and nonnegative operands; denominator Q24 uses the lower endpoint and is strictly positive. Addition stays exact at the same grid.
- For the complement factor 1−p, the endpoint must be Q48−floor(p*Q48), not Q48−ceil(p*Q48). Given separately witnessed complement radius O, the sharp conditional bound uses the outward products for (1−p)*d and p*O, then the outward ratio with lower T. It includes both reciprocal and multiply residuals.
- Weighted dot coordinate terms use Q24 magnitude upper endpoint and Q48 error radius. The finite-list aggregate covers the exact rational sum. Final component uses the Q24 sharp center and Q48 probability error, separate center and multiplication terms, and rounded-dot error bound.
- Exact bounded accumulator: append only if next nonnegative term fits cap minus current sum (cap 2^58), otherwise reject or choose an *independently valid, qualified* original bound. Never clip a >cap result and call it valid. The 2^63 sentinel cannot satisfy an accepted claim <=2^58. These are arithmetic guard theorems, not a claim of executable integration of the new sharp mode.

The mathematical proof requires the existing positive-mass/row/tree/coordinate provenance, finite representability and independent supplied raw weight and reciprocal error envelopes. The supplied Decimal point policy in the prior actual replay is not an enclosure of true transcendental exp. No actual NVIDIA MUFU accuracy, GPU scheduler, physical memory correctness, or hardware performance claim.

## Independent evidence

Actual checked theorem, typing and verdict passed, and native constant42 smoke exit42 (not a dynamic sharp checker). Five deliberately false variants actual theorem exit1: floor instead of ceil, wrong mul48 scale, complement uses wrong endpoint, accept cap overflow, omit final sharp dot term.

Python exact natural/Fraction oracle independently validates 12,435 edge/random cases for native split formulas against exact integer ceil and intermediate arithmetic bounds. The pinned peer trace is 12 rows/3072 components. For the proposed sharp mixed-grid arithmetic with guarded sums and separately valid original fallback:
- worst prior Q48 bound 0.1222703327 → sharp 0.0444143479; actual maximum conditional residual 0.0146994461; exact sharp max 0.0444139823.
- median positive new/old 0.4221184; 1408 components strictly tighter, remaining equal (including zero), zero fallback on these rows.
- Tiny row3 residual 2.62768e−24, new grid bound 7.45059e−9. Quantization still matters near zero; no claim of universally close relative error.
- Out-of-range guard and deliberately incorrect arithmetic controls checked. Native execution of the newly proposed sharp Q48 mode remains open.

For reproduction, `PYTHONDONTWRITEBYTECODE=1 python oracle.py <pinned-peer-row-q48-artifact-dir>` verifies the exact peer source and prior trace pins. It uses the peer reference definitions without calling its native executable or altering its artifacts. `RATTLE_CLOSURE_DIR=<pinned-checked-closure> bash prove.sh` checks source; generate controls with `python make_mutants.py .`. No --unproved fallback.
