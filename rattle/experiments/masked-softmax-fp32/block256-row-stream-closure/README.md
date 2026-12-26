# Streaming row closure for 256-lane interval certificates

Exact mathematical prefix and final-provenance refinement for the separately qualified native streaming verifier, public ffd698d96e7870feae5bbed89a2fdd8243f55729, sibling block256-row-aggregate/row_cert.rt, SHA256 38284723215184817460a1cb11c591a4d1aba54472be755902b618e3b54220d6. The actual native source recomputes mass/mean/coordinate claims and emits only after final closure. This release verifies finite rational/natural semantics of that design and binds exact recorded frames; it is not a theorem about all compiled machine code or the trusted getchar/putchar interface.

## Checked prefix/final invariant

The native state consists of seven fields: exact integer sums sl,su,pL,pU,nL,nU and maximum upstream magnitude G. Each decoded lane supplies lower/upper raw weight, sign, magnitude bounds, and locally computed directed product terms. Positive and negative magnitudes accumulate separately. Checked monoid merge and arbitrary finite-list induction show every prefix state equals exact sum/max of its constituent decoded lanes. Concatenating prefixes preserves all terms exactly; complete row state equals its full list.

The per-lane proposed complements ol=SL−l and ou=SU−u remain provisional until final equality sl=SL and su=SU. The arbitrary-position selected-coordinate theorem then proves both complement claims equal sums of the other lanes, without duplication or omission. Prior exact complement-normalization theorem provides the probability interval.

For the signed Q24 mean, locally checked directed Q48×Q24 multiplication yields per-lane lower/upper product magnitudes. Positive contributions preserve endpoint order; negative contributions reverse order. Exact finite-list induction proves

pL−nU <= μ*2^24 <= pU−nL,

where μ is the same true normalized weighted mean. If normalized weights sum to 1 and local signed magnitude bounds are valid, running max G proves independent −G <= μ*2^24 <= G clamp. Thus actual integer encoding ML=max(Bias+pL−nU,Bias−G), MU=min(Bias+pU−nL,Bias+G), Bias=2^54, must equal independently recomputed mean interval. Final claimed ML/MU equalities are explicit in the complete acceptance theorem; bounded nonnegative magnitude sums ensure subtraction exact. Accepted-center theorem proves native max(|ga−MU|,|gb−ML|) is valid absolute centered radius for each admitted coordinate. The separately proved signed VJP endpoint theorem gives conservative coordinate intervals under same true weights/mean and upstream evidence.

Exact modeled framing: mode1, 4 header uint64 values, 256 complete records of 5 input fields and 7 compared claims, exact EOF, 24,609 bytes. Acceptance model requires all decoded lanes valid, precise count/end of frame, final mass/mean equality and explicit supported magnitude/cap guards. Truncated/extra decoded rows, invalid admitted lanes and omitted local claims fail. Trusted native I/O must faithfully implement this mapping; we do not prove byte parser machine semantics. Native checked_sum arithmetic rejects before exceeding cap, never accepts a clipped sum.

## Qualification

Actual theorem, typing and verdict passed. Native exit42 is constant smoke, not a newly executed streaming verifier. Five deliberately false theorem variants each actual exit1: omit final mass, omit final mean, accept255 lanes, omit negative sign, omit seven-claim equality.

Prior actual semantic omitted-final mutant passed local theorem/typing/verdict and accepted two internally coherent fabricated witnesses, one wrong mass, one wrong mean. Stronger semantics exclude both. Independent exact integer/Fraction reconstruction of all 55 pinned native frames reproduced 36 accepted/19 rejected with 12,404 prefix state checks and 9,216 finalized complementary mass checks. Both coherent wrong witnesses pass every provisional lane calculation but fail appropriate final equality; removal in the independent model reproduced exact actual mutant output. Other rejections: 7 wrong local claims, 5 invalid input lanes, 5 frame/shape failures.

For accepted rows, 36,864 independent exact rational feasible-gradient checks and 36,864 centered-radius checks covered endpoint/midpoint/interior assignments. Additional 256 arbitrary finite stream cases gave 31,752 reconstructed prefix checks. Examples corroborate the general theorem; finite tests alone are not proof. Exact prior native true-exp bounds and standard externally justified real-exp assumptions remain pinned; physical NVIDIA SFU, actual GPU memory/ordering, full compiler-body and host input provenance remain outside scope.

Run PYTHONDONTWRITEBYTECODE=1 python oracle.py <pinned-native-row-aggregate-dir> to reproduce independent model, verifying source, frames, semantic mutant and sharp-center receipt hashes. No native executable invocation or peer directory changes. Run RATTLE_CLOSURE_DIR=<pinned-checked-closure> bash prove.sh for proof; python make_mutants.py . creates named negative controls. No --unproved fallback.
