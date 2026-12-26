# Exact complement normalization and signed VJP interval theorem

This mathematical refinement is tied to the separately qualified actual native true-exp row chain: public 9535a34fa43b3dbf21e5c81b2a5808c35f1e3a10, sibling `block256-true-exp-chain/row_cert.rt`, SHA256 89bc1a8d1dcc63517bcbdfe44c500ba66426f8e94e1e2b0d72f407cdbb5b2528. The native chain executes exp, normalization and sharp error budgets; this release proves the missing exact complement and signed interval semantics, independently checking pinned source/trace.

## Mathematical result

Given a selected own weight w in [l,u], sum of all other weights o in [L,U], nonnegative lower endpoints and strictly positive total lower mass l+L, the **same true normalized probability** p=w/(w+o) obeys

`l/(l+U) <= p <= u/(u+L)`.

Cross multiplication (positive denominators) proves each inequality for all admissible rational values, not merely sampled values. Exact complementary mass lists are reconstructed structurally: arbitrary before/after lists account for every other row exactly once, and the whole lower/true/upper mass equals selected coordinate plus corresponding other-list mass. A unit lower endpoint anchor anywhere in the row guarantees total lower mass >=1; zero individual weights/zero lower endpoints are allowed, zero mass is not. No invented total subtraction or re-use of upper complementary mass in the upper probability endpoint.

The exact-grid lift uses positive denominators and outward floor/ceil of n*Q/d (Q=2^48). Native lower endpoints use n=l,d=l+U; upper n=u,d=u+L. The radix16 digit invariant q*d+r=n*16^j, r<d, digit<16, after 12 digits transports the exact quotient and remainder; a nonzero remainder needs ceil for the upper. The native denominator bounds [Q,256Q], n<=d, ratio output ≤Q and r*16<2^63 follow from admitted guard values l<=u<=Q,L<=U<=255Q,l+L>=Q. Native accepted bounds cannot be negative, sentinel or outside the range. Source and recorded dynamic results are independently checked; these theorems do not establish all compiled-body/FFI/driver semantics.

For signed upstream g_i and probability interval [p_lo,p_hi], the contribution g_i*p_i takes normal endpoint order for nonnegative g_i and reversed order for negative g_i. The checked finite list induction yields signed mean interval [μ_lo,μ_hi]. Center g−μ has interval [g−μ_hi,g−μ_lo]. Since p>=0, the VJP interval multiplies these center endpoints by the appropriate p bound according to each endpoint's sign. This proves the complete directed conservative interval for any admissible row values (potential dependence loss is safe). The true mean/center/gradient arithmetic here is rational mathematics; actual host must supply the exact same list/endpoint provenance. Prior analytic exp interval assumptions remain the real exponential Taylor-series supremum, addition/reciprocal law, monotonicity and ordered embedding. No physical NVIDIA MUFU, GPU scheduler, kernel or compiler correctness claim.

## Actual qualification and independent checks

- Actual theorem, typing, verdict pass; native exit42 constant smoke, not a newly executed normalizer.
- Five false theorem variants actual exit1: semantic wrong upper denominator u+U, missing positive anchor, floor in upper ratio, wrong sign endpoint, wrong center endpoint.
- Original semantic variant in actual native chain **passed local theorem/typing/verdict**, but for own [1/2,1/2], others [1,2], it returns upper near 1/5 although 1/3 is a feasible point. The stronger theorem and independent exact counterexample reject it. This is a bounded mathematical control, not a claim of full toolchain verification.
- Exact pinned prior trace includes 15,629 chain frames, of which 3,334 are normalizer frames (3,328 accepted,6 rejected), all of these reconstructed independently without new native invocation. All 3,072 captured normalizer inputs checked against exact other-row sums and the 6,144 attainable endpoint extrema; 733 zero lower endpoints, max captured normalized interval width256 Q48 ticks.
- 12,288 exact feasible captured signed-gradient checks and an additional 256 synthetic arbitrary finite rows with 34,008 feasible gradient checks, independently sampled from interval corners/midpoints and interior rational points (exact arithmetic, no assumed distribution). 371,880 radix16 steps checked. Feasibility samples corroborate the general theorem; not a substitute for proof. The exact true-exp interval and SFU surrogate source pins are in the prior release, not a claim of physical observation.

For reproduction use `PYTHONDONTWRITEBYTECODE=1 python oracle.py <pinned-true-exp-chain-dir>`: verifies source, frames, synthetic certificates, exact replay data, and prior semantic mutant hashes. No native subprocess and no writes into the peer directory. `RATTLE_CLOSURE_DIR=<pinned-checked-closure> bash prove.sh` checks theorem; `python make_mutants.py .` creates false variants. No --unproved fallback.
