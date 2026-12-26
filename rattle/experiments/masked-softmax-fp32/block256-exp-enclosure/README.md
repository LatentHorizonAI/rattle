# Rigorous rational exp enclosures for nonpositive softmax shifts

The earlier software replay used finite Decimal exp90 **points**, not certified real exponential values. This distinct mathematical stage replaces those points with exact rational **intervals** enclosing the mathematical real exp, conditional on the standard analytic facts below. It does not certify NVIDIA MUFU instructions, physical GPU arithmetic or actual device scheduling.

## Checked finite mathematics

For 0 <= a <= 1, t_0=1 and t_{k+1}=t_k*a/(k+1). The prefix S_n=sum_{j=0}^{n-1}t_j (n>=1) and next term t_n satisfy:

`S_n <= S_(n+m) <= S_n + 2*t_n` for **every** natural m.

The actual AnTT proof establishes recurrence nonnegativity, next-term ratio at most 1/2 at k>=1, finite-tail bound by two times its first term, and exact prefix concatenation, not an enumerated finite example. The real exponential exp(a) is the supremum of all nonnegative Taylor partial sums (standard real-analysis theorem). Thus exp(a) belongs to [S_n,S_n+2*t_n], since earlier prefixes are no larger by nonnegative terms and every later prefix is bounded by the displayed theorem.

For u=max(logits)-logit>=0, use exact dyadic reduction u=2^k*a with 0<=a<=1. The real addition law exp(u)=exp(a)^(2^k) maps the positive interval through k squarings. The checked rational order theorem establishes monotonic positive squaring and reversal of positive reciprocals. Apply directed rational dyadic rounding to each positive endpoint, then reciprocal to enclose exp(-u). At u=0 the exact anchor is exp(0)=1. For u>=K, real exp(u)>=exp(1)^K>=2^K by monotonicity/addition and exp(1)>=2 (first two Taylor terms), so [0,2^-K] is a conservative interval. Checked rational positive power order and reciprocal bound compose this cutoff under those premises. Negative u, nonfinite input or missing valid max/nonempty row must be rejected.

**Analytic trust boundary:** the usual real exponential Taylor-series supremum, exp addition law including exp(-x)=1/exp(x), exp monotonicity, and the order-preserving embedding of rationals into reals are standard externally justified real-analysis facts, not proved from a real-number foundation in this finite rational Rattle proof. The checked finite inequalities are exact and those facts imply the enclosure for the mathematical exponential. An actual native outward-rounded interval implementation is a separate step.

## Binding interval witnesses to software replay

For each observed dyadic weight v and true weight interval [l,h], use d=max(|v-l|,|v-h|). Checked observed-radius sufficiency ensures any admitted value inside the interval has an absolute residual no larger than d. Every nonempty admitted row includes at least one exact unit anchor, ensuring actual ideal mass >=1. Construct ideal normalized probabilities using complement endpoints:

`p_lo = l_i/(l_i + sum_{j!=i}h_j)`,
`p_hi = h_i/(h_i + sum_{j!=i}l_j)`.

The independent oracle uses these ordered-field inequalities and outward exact rational interval products/sums to bound the ideal mean and gradient. The previous sharp mathematical proof then composes the coordinate/complement bounds using p_hi, 1-p_lo, certified raw weight residual, actual positive rounded mass, supplied software reciprocal and rounding residuals. Correlated theorem and direct interval boxes may have different dependency loss; both are valid enclosures. They are not claims of measured true GPU error. Actual IEEE arithmetic/scheduler assumptions and physical SFU behavior remain separate.

## Evidence

Actual checked theorem, typing, native verdict passed; native exit42 is a constant smoke (not interval arithmetic executed natively). Four deliberate false variants theorem exit1: truncate tail to one first term, admit x<=2 into half bound, reverse reciprocal incorrectly, claim unjustified extra power in tiny cutoff.

Independent Python exact Fraction oracle:
- 512 independently enumerated finite Taylor extension checks against factorial formula;
- 401 edge/random nonnegative dyadic logit distances, including extreme finite distances and tiny cutoff examples, compared against an independently calculated narrower range-reduction/term-count/grid interval;
- 12 exact pinned software replay rows/3072 components, 967 exact unit anchors, no huge cutoff in these captured rows (independent edges exercise it).
- Maximum conditional gradient bound approximately 0.0444139823; maximum direct interval residual upper approximately 0.0146994461; maximum ideal-gradient interval width approximately 2.99201618e-44. Values displayed as floating summaries of exact rational interval calculations; no Decimal point truth oracle and no physical SFU accuracy guarantee.

The coarse interval uses 40 terms/224-bit directed grid and cutoff224, the independent narrower one 56 terms/320-bit grid and cutoff320 with reduction threshold 1/2. These parameters are for a research oracle, not asserted native efficiency. The oracle reads exact pinned prior software trace definitions and verifies hashes, then runs pure exact operations without loading any native executable or changing peer files. `PYTHONDONTWRITEBYTECODE=1 python oracle.py <pinned-peer-row-q48-artifact-dir>` reproduces. For formal proof run `RATTLE_CLOSURE_DIR=<pinned-checked-closure> bash prove.sh`; generate controls with `python make_mutants.py .`. No --unproved fallback.

Previous mathematical and implementation pins: mixed-grid proof public f3fafcf97e35e1ce1fffdfcff4ce0bee1825b134; actual sharp Q48 implementation public c11a710478e1f9c90d790ec43cd573474a170c6b; exact original replay/Q48 directory public c92895eaf952295fe7dde08d276cac8d69944520 (all synthetic/public-safe).
