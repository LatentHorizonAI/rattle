# M6: a scoped PTX memory-consistency fragment with litmus verdicts (`gpu_mm_memmodel`)

Part of the cc-gpu-machine-model suite (built by agent `cc-opus55-gpu-mm-m6`, 2026-12-27; independently
verified by `cc-opus55-gpu-mm-v6`; fixed after review by `cc-opus55-gpu-mm-f6`, the same day). Folder:
`/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/`.

This README is maintained by hand since the review. `make_readme.py` and `README.template.md` still produce
the pre-review text, so do not run `make_readme.py` over this file. The two sections at the end,
"Independent verification (2026-12-27)" and "Changes after review", say what the review found and what was
done about it.

## What this is, and what it is not

This is a **specification-level model**: an axiomatic (herd-style) formalization, in AnTT, of a
fragment of the memory consistency model that the PTX ISA documents (chapter "Memory Consistency
Model"), which Turing sm_75 GPUs (GTX 1650 / GTX 1660 SUPER) implement through the CUDA toolchain.
It is **not** a proof about NVIDIA hardware or its RTL (proprietary), and it is **not** NVIDIA's own
formal model: it is our formalization of the published text. NVIDIA's authors formalized the PTX
model themselves in Alloy and Coq (D. Lustig, S. Sahasrabuddhe, O. Giroux, "A Formal Analysis of the
NVIDIA PTX Memory Consistency Model", ASPLOS 2019); this work does not reuse or check against that
artifact. Whether real silicon matches the computed verdicts is a separate step (the suite's
`silicon` part), not done here.

## Trusted base, and what each kind of evidence covers

* **AnTT proofs.** `antt check` elaborates and checks them; `antt-core --kernel both` rechecks the
  result with two kernels. **Both kernels accept answers from the native ℕ extension**
  (`"native-extensions": ["nat"]` in the project file, `--allow-native-ext nat` for antt-core): its
  arithmetic on numerals is trusted, not checked. In `receipts/dual_kernel.txt` (the theory),
  847 of the 4823 kernel items took an answer from native code. In
  `receipts/v2/extras_dual_kernel.txt` (the review extras) the figure is 1199 of
  5313. Every by-evaluation proof relies on it: the theory's `P-*` theorems and the computed
  theorems of the extras.
* **Rattle.** The Rattle compiler, its core-library contracts, and the backend, the link and libc are
  trusted. The build receipt checks the export contracts and the AnTT proofs with this compiler build. It
  does not prove the compiler, the CUDA driver, ptxas or the GPU.
* **The compiled library is tested, not proved.** `runs/final/gpu_mm_memmodel_proved.so` is TESTED against
  independent references (`test_native.py`). Rattle's verdict covers the source bodies of `memmodel.rt`.
  Its own output says no theorem covers the executable: `runs/final/object.stderr` says "this code is
  specialized, so no theorem covers it", and `runs/final/verdict.stderr` and
  `runs/final/gpu_mm_memmodel_proved.so.axioms` say "No theorem covers the executable" (it also trusts the
  backend, the link and libc).
* **The Python references.**
  * `herd_ref.py` (embedded in `test_native.py`) is a **second implementation of the same formalization**,
    not an independent reading of PTX: it copies the AnTT's decomposition and choices.
  * The per-axiom variant in `extras/axiom-coverage/crosscheck.py` copies that formulation too.
  * The verifier's `verify/my_ref.py` was written separately from the PTX text, with deliberately
    different literal choices. It still implements the same fragment and axiom list.

## The fragment

* Instructions: `ld.relaxed.gpu`, `ld.acquire.gpu`, `st.relaxed.gpu`, `st.release.gpu`,
  `fence.acq_rel.gpu` (F.ar), `fence.sc.gpu` (F.sc). Two locations x (0) and y (1), initially 0.
  Every access is strong, at .gpu scope, all threads on one GPU, same proxy, same size, so every
  pair of operations is morally strong and no execution has a data race.
* Events (`Ev`): thread id, program-order index, kind (R, W, F), location, value, semantics. Event 0
  and 1 are the initial writes of x and y; they belong to no thread and are first in coherence
  order. Thread t of the catalogue (0-based) has thread id t+1.
* A candidate execution chooses rf (each read reads exactly one same-location write, the initial
  write included), co (a strict total order on the writes of each location, initial write first)
  and S (a strict total order on the fence.sc events). It is encoded as one chosen ordered pair per
  option list (`opts`): `(w, r)` per read, `(a, b)` or `(b, a)` per pair of non-initial writes to a
  location, `(f, g)` or `(g, f)` per pair of fence.sc events; `InProd` says the choice picks one
  entry from each list, and `wfB` that co and S are transitive. That these choices are exactly the
  candidate executions holds by construction of `opts`; it is not a theorem (see "What is proved").
* Derived relations, as n x n Boolean matrices: po, po-loc, fr = rf⁻¹ ; co, external rf (`rfeOf`),
  release patterns (`relpatF`: st.release; st.release then a strong write to the same location;
  fence.acq_rel or fence.sc then a strong write), acquire patterns (`acqpatF`: ld.acquire; a strong
  read then ld.acquire of the same location; a strong read then fence.acq_rel or fence.sc),
  synchronizes-with `sw = S ∪ (relpat ; rfe ; acqpat)` (observation order is rf since there are no
  RMWs; sw goes from the first instruction of the release pattern to the last of the acquire
  pattern), base causality = TC(po ∪ sw) (`baseM` is one step, `TC` the inductive transitive
  closure), causality = base ∪ (rf ; base) (`CausM`). The second form of each pattern is in the PTX
  text though the task list named only the first and third; it changes no catalogue verdict.
* Axioms, stated as propositions over these relations (section 3 of the theory):
  * `AxScPerLoc`: acyclic(po-loc ∪ rf ∪ co ∪ fr) (SC per location);
  * `AxCausalityFr`: irreflexive(causality ; fr);
  * `AxCausalityRf`: no read reads from a write that it causally precedes;
  * `AxCoherence`: irreflexive(causality ; co) on same-location writes;
  * `AxFenceSc`: for fence.sc F1, F2, F1 causality F2 implies F1 S F2 (S does not contradict causality);
  * No thin air: the fragment has no dependencies, so this axiom constrains nothing; load buffering
    without dependencies (catalogue test LB) is allowed.
* `Allowed t k`: some candidate execution of test t (a member of the option-list product with `wfB`)
  whose outcome code is k satisfies every axiom (`Consistent`). The outcome code is the catalogue's: sum
  over observables o_i of (o_i holds) << i; a read's value is its rf source's value, a final value is the
  co-last write's value.

## Theorems (AnTT names in `GpuMemoryModel.antt`), in plain words

Each line keeps the hypotheses of its AnTT statement.

General (for every test, not by computation):

* `clo-sound`: every entry of a computed closure matrix `clo n k m` is a real path of `m` (`TC`); no
  hypothesis.
* `clo-complete`: if every entry of `m` lies below n and the closure `cl` passes the fixed-point check
  `closedB n m cl`, every path of `m` is an entry of `cl`.
* `checkM-complete` / `judgeC-complete`: if a candidate satisfies the five axioms, the Boolean checker
  returns true (no side condition).
* `checkM-sound`: if the matrices of po-loc ∪ rf ∪ co ∪ fr, rf and base have no entry outside n x n, both
  closures pass the fixed-point check (`closedM`) and the checker returns true, the candidate satisfies the
  five axioms. `judgeC-sound` is the same for the matrices of a test's candidate (there the range
  conditions hold by construction of `tab` and are discharged in the proof), given `closedC`.
* `collect-i`: the enumeration visits every member of the product of the option lists, that is (by
  construction, not by a theorem) every rf / co / S choice; `collect-e`: every code it collects comes from
  such a member; `allProd-e`: a computed "for all members" fact holds of each member of the product.
* `verdict-complete`: `Allowed t k → verdict t k ≡ true`, no side condition. So a code computed as
  forbidden has **no** consistent candidate execution among the encoded candidates (by construction, all
  candidate executions).
* `verdict-sound`: `closedAll t ≡ true → verdict t k ≡ true → Allowed t k`.
* `table-all`: for every test id t and code k < `tcount t`, `vtable t k ≡ cond (verdict (testOf t) k) 1 0`;
  `table-all-meaning`: for those t, k, `vtable t k ≡ 1` gives `Allowed (testOf t) k` and
  `vtable t k ≡ 0` gives its negation; `table-unknown` (if `tcount t ≡ 0`), `table-out-of-range` (if
  `tcount t ≤ k`), `count-unknown` (ids above 15), `count-zero` (id 0): unknown ids and codes at or above
  2^observables give 2.

Per catalogue test (prefixes `mp`, `mp-rel-acq`, `mp-far`, `mp-fsc`, `sb`, `sb-fsc`, `sb-far`, `lb`,
`lb-acq-rel`, `corr`, `w2p2` (2+2W), `iriw`, `iriw-fsc`, `wrc-rel-acq`, `wrc`), each by evaluation:

* `P-codes`: the computed allowed codes are exactly the listed set, compared on every code below
  2^observables (`codesMatch`); `P-verdicts`: the verdict of each such code; `P-closed`: the closure
  certificate holds for every candidate.
* Required theorem 1: `P-weak-verdict` (computed verdict of the weak outcome equals
  `expected_weak_verdict`) and its propositional form `P-weak-allowed : Allowed T w` (via
  `verdict-sound` and `P-closed`) or `P-weak-forbidden : Allowed T w → ⊥` (via `verdict-complete`).
* Required theorem 2: `P-sc-set` (the SC interleaving machine `scCodes` yields exactly the listed SC
  codes, compared below 2^observables) and `P-sc-allowed : (k : ℕ) → memN k (scCodes T) ≡ true → Allowed T k`.
* Required theorem 3 (checker meaning) is the general list above, plus `P-sane` (every enumerated
  candidate has one rf source per read, co total with the initial write first, S total, both
  irreflexive) and `P-candidates` (the number of well-formed candidates the enumeration visits; the Python
  reference prints the same counts, a cross-check of receipts, not part of the AnTT statement).
* Optional theorem 4, refined: with every load ld.acquire and every store st.release (`upRA`),
  `P-ra-is-sc` proves allowed = SC exactly (on the codes below 2^observables) for 11 tests (MP, MP+rel+acq,
  MP+F.ar, MP+F.sc, SB+F.sc, LB, LB+acq+rel, CoRR, IRIW+F.sc, WRC+rel+acq, WRC). **The statement as posed is
  false** for 4 tests: `sb-ra-not-sc`, `sb-far-ra-not-sc`, `w2p2-ra-not-sc`, `iriw-ra-not-sc` (with
  `P-ra-allows-non-sc : Allowed (upRA T) x`) show that SB (code 0), SB+F.ar (0), 2+2W (3) and IRIW (5)
  still allow a non-SC outcome: acquire/release alone does not restore SC in PTX (as in C++); fence.sc
  does (SB+F.sc, IRIW+F.sc).
* `P-table`, `P-table-meaning`, `P-count`, `P-weak-code`: row P of the export table.

Computed verdicts (the oracle's column equals the expected verdict for all 15; no disagreement
between the axioms and the catalogue):

| id | test | weak code | expected | computed | allowed codes | SC codes | candidates |
|---|---|---|---|---|---|---|---|
| 1 | MP | 1 | allowed | allowed | [0, 1, 2, 3] | [0, 2, 3] | 4 |
| 2 | MP+rel+acq | 1 | forbidden | forbidden | [0, 2, 3] | [0, 2, 3] | 4 |
| 3 | MP+F.ar | 1 | forbidden | forbidden | [0, 2, 3] | [0, 2, 3] | 4 |
| 4 | MP+F.sc | 1 | forbidden | forbidden | [0, 2, 3] | [0, 2, 3] | 8 |
| 5 | SB | 0 | allowed | allowed | [0, 1, 2, 3] | [1, 2, 3] | 4 |
| 6 | SB+F.sc | 0 | forbidden | forbidden | [1, 2, 3] | [1, 2, 3] | 8 |
| 7 | SB+F.ar | 0 | allowed | allowed | [0, 1, 2, 3] | [1, 2, 3] | 4 |
| 8 | LB | 3 | allowed | allowed | [0, 1, 2, 3] | [0, 1, 2] | 4 |
| 9 | LB+acq+rel | 3 | forbidden | forbidden | [0, 1, 2] | [0, 1, 2] | 4 |
| 10 | CoRR | 1 | forbidden | forbidden | [0, 2, 3] | [0, 2, 3] | 4 |
| 11 | 2+2W | 3 | allowed | allowed | [0, 1, 2, 3] | [0, 1, 2] | 4 |
| 12 | IRIW | 5 | allowed | allowed | [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] | [0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] | 16 |
| 13 | IRIW+F.sc | 5 | forbidden | forbidden | [0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] | [0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] | 32 |
| 14 | WRC+rel+acq | 3 | forbidden | forbidden | [0, 1, 2, 4, 5, 6, 7] | [0, 1, 2, 4, 5, 6, 7] | 8 |
| 15 | WRC | 3 | allowed | allowed | [0, 1, 2, 3, 4, 5, 6, 7] | [0, 1, 2, 4, 5, 6, 7] | 8 |

## Which axiom decides a verdict (review extras, `extras/axiom-coverage/`)

The verifier found that in the 15-test catalogue only the Causality axiom ever decides a verdict, so a
copy of the theory with Coherence deleted from the axioms and from the checker (`verify/mutants/w01`)
still passed every theorem. The extras project `extras/axiom-coverage/` closes that gap without touching
the frozen theory. Its `src/GpuMemoryModel.antt` is a byte copy of the theory (sha256
`b519010522448dc9c2c303d3dfbeb6de93628773bbd2bdb89519ebad1f61ac4a`, recorded in
`receipts/v2/extras_theory_sha256.txt`), imported as `gpumodel.GpuMemoryModel`. Two new modules sit
beside it (pattern of `m1-grid/extras/sentinels`).

**`AxiomCoverage.antt`**

* The model with any chosen subset of the five axioms (`Sel`; `dropSel i` drops axiom i, `onlySel i`
  keeps axiom i alone, in AxiomsM order 0 SC per location, 1 Causality-fr, 2 Causality-rf, 3 Coherence,
  4 Fence-SC). It defines `AxSel`, `judgeSel`, `verdictSel` and `AllowedSel`, built from the theory's own
  `opts`, `wfB`, `outcome`, `irrB`, `noCycB`, `fscB` and `causOf`, and proves them as the theory does for
  all five:
  * `judgeSel-sound` (given `closedC`) and `judgeSel-complete`;
  * `verdictSel-sound` (given `closedAll`) and `verdictSel-complete`;
  * `allowed-to-sel` and `sel-monotone` (dropping axioms never forbids an allowed outcome);
  * `sel-all-iff`: with all five kept, `AxSel` is exactly the theory's `Consistent`.

  The theory's record fields are private to its file, so a test is passed as program and observables
  (`mkT p o`).
* Three theory-only litmus tests, in the theory's own `Test`, `verdict` and `Allowed`. They are not in the
  export table, so the `.so` and the native test are unchanged.

| test | threads | observables (weak code) | allowed | SC | candidates | weak verdict with one axiom dropped (0 1 2 3 4) | with one axiom alone (0 1 2 3 4) |
|---|---|---|---|---|---|---|---|
| S+rel+acq (`tSra`) | `st.rlx x=2; st.rel y=1` ‖ `r0=ld.acq y; st.rlx x=1` | r0==1, final x==2 (3) | [0, 1, 2] | [0, 1, 2] | 4 | F F F **T** F | T T T **F** T |
| 2+2W+F.sc (`tW2fsc`) | `st.rlx x=1; F.sc; st.rlx y=2` ‖ `st.rlx y=1; F.sc; st.rlx x=2` | final x==1, final y==1 (3) | [0, 1, 2] | [0, 1, 2] | 8 | F F F **T** F | T T T **F** T |
| R+F.sc (`tRfsc`) | `st.rlx x=1; F.sc; st.rlx y=1` ‖ `st.rlx y=2; F.sc; r0=ld.rlx x` | final y==2, r0==0 (3) | [0, 1, 2] | [0, 1, 2] | 8 | F **T** F **T** F | T T T T T |

  T means the weak outcome is allowed in that reduced model, F that it is forbidden. Axioms are numbered as
  above. The full model forbids all three weak outcomes.

  Per test (prefixes `sra`, `w2fsc`, `rfsc`):
  * by evaluation: `-codes`, `-closed`, `-weak-verdict` (computed false), `-sc-set`, `-sane`,
    `-candidates`, `-drop-profile` and `-only-profile` (the table's last two columns);
  * `-weak-forbidden : Allowed T 3 → ⊥` (via `verdict-complete`, no side condition);
  * `-sc-allowed` (every SC outcome is allowed).

  Which axiom decides, in Prop:
  * `sra-no-coherence-allows : AllowedSel (dropSel 3) pSra oSra 3`. Without Coherence, some well-formed
    candidate producing the weak outcome satisfies the other four axioms.
  * `sra-coherence-alone-forbids : AllowedSel (onlySel 3) pSra oSra 3 → ⊥`. Every well-formed candidate
    producing it violates Coherence.
  * The same two theorems for 2+2W+F.sc.
  * For R+F.sc, `rfsc-no-coherence-allows` and `rfsc-no-causality-fr-allows`: Coherence and Causality-fr
    are each necessary, and neither alone suffices (the S order picks which one fails).
* The catalogue:
  * `catalogue-programs` checks that the copied programs are the theory's tests.
  * `*-drop-profile` gives the weak verdict of each of the 8 forbidden catalogue tests with each single
    axiom dropped. Dropping Causality-fr flips MP+rel+acq, MP+F.ar, MP+F.sc, SB+F.sc, IRIW+F.sc and
    WRC+rel+acq. Dropping Causality-rf flips LB+acq+rel. No single drop flips CoRR. Dropping SC per
    location, Coherence or Fence-SC flips none.
  * `corr-only-profile`: SC per location alone forbids CoRR's weak outcome, and so does Causality-fr alone.
  * The 7 allowed weak outcomes stay allowed (`sel-monotone`).

**`ScplSubsumed.antt`: SC per location is subsumed (proved), so no test where it decides exists**

* `scpl-subsumed`: take a candidate whose rf gives every read exactly one source and whose co is total on
  the writes of each location (`saneC`) and transitive (`wfB`). For it, Causality-fr, Causality-rf and
  Coherence imply SC per location.
* Proof idea: anchor each read at its rf source. Every edge of po-loc ∪ rf ∪ co ∪ fr then either moves the
  anchor forward in co, or keeps it and goes write→read or read→read along po. Each backward po-loc case
  is excluded by Coherence, irreflexive(causality;fr) or the rf part of Causality, since po is in base
  causality.
* Corollaries:
  * `drop-scpl-allowed`: for a test with `saneAll`, a code allowed without SC per location is allowed.
  * `drop-scpl-verdict`: with `saneAll` and `closedAll`, the computed verdict without SC per location
    equals the theory's verdict.
* The 15 catalogue tests have `P-sane` and `P-closed`, and the three new tests have `-sane` and `-closed`.
  So SC per location decides no verdict of any of the 18. More generally it cannot decide one for any
  test whose candidates are sane: the requested "SC-per-location decides" test does not exist in this
  fragment.

**Fence-SC** is not subsumed per candidate, but it was never decisive in the 18 tests:
* Not subsumed per candidate: with two fence.sc in one thread, S can contradict po while the other four
  axioms hold.
* The 18 tests: dropping it flips no weak verdict (the drop profiles above).
* A Python search over 20,000 random small programs (`receipts/v2/crosscheck.json`, seed 20261227,
  1,053,920 candidates):
  * 358,457 candidates violated Fence-SC without violating Causality-rf, all of them in the 6,666 programs
    with two fence.sc in a thread; none did in the programs with at most one fence.sc per thread;
  * no candidate violated SC per location without violating Causality or Coherence;
  * dropping Fence-SC changed the set of allowed outcomes of no program, while dropping Coherence changed
    116, Causality-fr 131, Causality-rf 57 and SC per location 0.
* A paper argument, NOT proved in AnTT, says Fence-SC can never change a verdict in this fragment. Given
  a candidate that satisfies the other four axioms, re-order S inside each strongly connected component of
  po ∪ sw, following po ∪ (release/acquire sw). The result has the same rf and co (so the same outcome),
  no more causality, and satisfies Fence-SC. So no litmus test can pin Fence-SC here, and its statement is
  pinned only by the checker-meaning theorems.

**The gap is closed.** The verifier's `verify/mutants/w01` theory replaces Coherence by a duplicate of
Causality-fr in AxiomsM and in the checker. Checked with the unchanged extras modules
(`extras/axiom-coverage-w01/`), it is now **REJECTED**: ANTT_CHECK_RC=1. The w01 theory itself still admits
all 466 of its declarations. 9 theorems of the extras are rejected outright: the computed verdicts of all
three new tests (`sra-codes`, `sra-weak-verdict`, `w2fsc-codes`, `w2fsc-weak-verdict`, `rfsc-codes`,
`rfsc-weak-verdict`; under w01 the theory's own `verdict` allows each weak outcome), and the bridges that tie
the extras to the theory's `Consistent` (`sel-all-iff`, `allowed-to-sel`, `drop-scpl-allowed`). 8 more
declarations that depend on them were not checked
(`receipts/v2/w01_extras_check.txt`, `receipts/v2/w01_extras.json`).

**Cross-check.** `extras/axiom-coverage/crosscheck.py` writes `receipts/v2/crosscheck.json` (and
`crosscheck.log`):
* It imports, unchanged, the module's reference `herd_ref.py` and the verifier's `verify/my_ref.py`. On
  the three new tests both agree with the AnTT allowed sets, SC sets and candidate counts, and so do the
  15 catalogue rows (`all_references_agree: true`).
* A per-axiom variant of the same formalization reproduces every drop and only profile proved in AnTT.

**Mutants.** `extras/axiom-coverage-mutants/` holds 232 statement mutants: two wrong variants of
each of the 116 theorems of the two modules (53 in AxiomCoverage, 63 in ScplSubsumed), in `mNNN/`
(`mutant.antt`, and `mutation.json` with
the reason the statement is wrong). They were checked together in one project (`check/`) by one gated
`antt check`: all 232 REJECTED, each at its mutated theorem (210 TypeMismatch, 17 TacticRefused, 4
NoProofFound, 1 ConstructorOfWrongType), while the unchanged theory and modules stayed fully admitted. In the
first run (m001-m232, `receipts/v2/extras_mutants_run1.json`), m003-m006 (`judgeSel-sound`,
`judgeSel-complete`) failed only through a Scope error: restated in a separate module, their proofs name the
private fields of `Sel`, so they tested nothing. They are superseded by m233-m236, the same four edits in full
copies of the module (`check-b/`, `receipts/v2/extras_mutants_b_check.txt`), which are all REJECTED by
TypeMismatch (`receipts/v2/extras_mutants.json`, `receipts/v2/extras_mutants_check.txt`).

**Receipts.**
* `receipts/v2/extras_check.txt`: fresh-cache `antt check` of the extras, run through `tools/gate.sh`:
  `src/GpuMemoryModel.antt` 466, `src/AxiomCoverage.antt` 92 and `src/ScplSubsumed.antt` 75 declarations
  admitted, 0 rejected, 0 with holes (633 in all, 17.01 s), ANTT_CHECK_RC=0.
  `receipts/v2/extras_theory_sha256.txt` records the copied theory's sha256 next to the frozen one: `EQUAL`.
* `receipts/v2/extras_dual_kernel.txt`: `antt-core --kernel both --allow-native-ext nat` over that cache:
  40 modules checked, `checked: 5313 items`, `native extensions enabled: nat; items that took an answer from
  native code: 1199`, `passed`, ANTT_CORE_DUAL_RC=0.

## Findings

* No disagreement: for all 15 catalogue tests the verdict computed from the axioms equals
  `expected_weak_verdict` (theorems `P-weak-verdict`, `P-weak-allowed` / `P-weak-forbidden`). The Python
  reference, a second implementation of the same formalization, agrees on every (test, code) pair
  (`receipts/native_test.json`). So does the verifier's own reference, which makes different literal
  choices (`verify/my_ref.json`).
* In every test, the allowed codes are the SC codes plus the weak code when it is allowed
  (compare the `P-codes` and `P-sc-set` sets in the table above).
* The optional statement "with every access acquire/release, the allowed outcomes are exactly the SC
  ones" is false for SB, SB+F.ar, 2+2W and IRIW (theorems `P-ra-not-sc`, `P-ra-allows-non-sc`) and
  true for the other 11 tests (`P-ra-is-sc`). In the weak outcomes of SB and SB+F.ar every load
  returns the initial value and 2+2W has no loads, so no synchronizes-with edge forms. In IRIW the
  acquire loads do synchronize with the release stores they read, but that orders each reader after
  one writer and never orders the two independent stores, so the two readers may still see them in
  opposite orders. fence.sc is what forbids these weak outcomes (SB+F.sc, IRIW+F.sc).
* Axiom coverage (review): in the catalogue only Causality decides a verdict. In the extras:
  * Coherence alone decides S+rel+acq and 2+2W+F.sc, and is jointly decisive with Causality-fr in R+F.sc;
  * SC per location is subsumed (proved);
  * Fence-SC was never decisive.

## Related work in this repository

* The earlier fixed-program CTA model (`origin/experiments/gpu-execution-proof`, `specs/Lib.antt`)
  orders shared memory by barrier epochs, operationally; the Lean OpenRattle `ptx-model` runs
  threads sequentially with phase-scoped race checks (`RaceCheck.lean`, `Barrier.lean`). Neither has
  release / acquire / fence ordering or an axiomatic consistency model, so this module does not
  duplicate them; it covers inter-CTA ordering of strong .gpu accesses, which they do not.
* Dot's published warp-collective-agreement and simt-generation-trace proofs concern warp
  collectives and barrier generations, not memory ordering; there is no overlap to cite beyond the
  shared catalogue conventions.

## The oracle (C-ABI exports of `memmodel.rt`)

| export | contract (`ensures exact`) |
|---|---|
| `gpu_mm_memmodel_allowed(test_id: u32, code: u32) -> u32` | `result ≡ vtable test_id code` (1 allowed, 0 forbidden, 2 unknown id or code out of range) |
| `gpu_mm_memmodel_weak_code(test_id: u32) -> u32` | `result ≡ tweak test_id` (4294967295 for an unknown id) |
| `gpu_mm_memmodel_outcome_count(test_id: u32) -> u32` | `result ≡ tcount test_id` (2^observables, 0 for an unknown id) |

The chain of meaning has three links:
* the Rattle theorem stage proves each source body against its contract;
* `table-all` and `table-all-meaning` prove that the table rows equal the verdicts computed from the
  axioms;
* `verdict-sound` (given `closedAll`, proved per catalogue test as `P-closed`) and `verdict-complete` tie
  those verdicts to `Allowed`.

The chain stops at the Rattle source bodies. The compiled `.so` is covered by the native test, not by a
theorem.

## Receipts

* Final crate build `runs/final/build_receipt.json`: status **passed**, every stage
  (bodies, object, imports, shared-image, theorem, typing, verdict -O3 --no-fallback) exit 0,
  forbidden_token_scan `[]`, library sha256 `53db2faba81a527654dcd66fc29a52604dcbd4f48043d03f9e494e146fcba9ad`.
* Dual kernel `receipts/dual_kernel.txt` (fresh cache, then antt-core `--kernel both`): passed
  (ANTT_CHECK_RC=0, ANTT_CORE_DUAL_RC=0); `src/Lib.antt: 466 declaration(s) admitted, 0 rejected, 0 with
  holes`; `checked: 4823 items`; `native extensions enabled: nat; items that took an answer from native
  code: 847`.
* Mutants `receipts/mutants.json` (`mutants.py`, run tag `c`, copies in `mutants/mNN-c/`): 17 of 17 REJECTED.
  Earlier runs left in `mutants/` are superseded: tag `a` (16 mutants, all rejected, against the
  theory before its last 6 table theorems were added; its m06 edit missed `clo-sound n 4`), tag `b`
  (stopped after m02 because each theory mutant kept a 6.9 MB cache; tag `c` checks with the cache off).
  Note: theory mutant m05 (the checker drops Fence-SC) is rejected only through the checker-meaning proofs
  `checkM-complete` / `checkM-sound`, not by any verdict (see the review extras).
* Native test `receipts/native_test.json` (`python3 -I test_native.py`): 242492 cases, 0 mismatches.
* Review receipts are in `receipts/v2/` (see the extras section and "Changes after review").

| mutant | kind | edit | status | exit | first error line |
|---|---|---|---|---|---|
| m01 | theory | relpat-no-fence: drop pattern 3 (fence then strong write) from release patterns | REJECTED | 1 | src/Lib.antt:1095:16: TypeMismatch: in `mp-far-codes`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch  ... |
| m02 | theory | acqpat-no-acquire-load: an ld.acquire alone is no acquire pattern | REJECTED | 1 | src/Lib.antt:1025:15: TypeMismatch: in `mp-ra-is-sc`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch ( ... |
| m03 | theory | sw-without-S: fence.sc order S no longer synchronizes | REJECTED | 1 | src/Lib.antt:1266:16: TypeMismatch: in `sb-fsc-codes`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch  ... |
| m04 | theory | fr-co-reversed: fr = rf⁻¹ ; co⁻¹ instead of rf⁻¹ ; co | REJECTED | 1 | src/Lib.antt:985:12: TypeMismatch: in `mp-codes`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch (allo ... |
| m05 | theory | checker-drops-fence-sc: the Boolean checker skips the Fence-SC axiom | REJECTED | 1 | src/Lib.antt:567:10: TypeMismatch: in `checkM-complete`: as printed, the two types differ only where one has `fscB n es (causOf n rfm (clo n 4 bm)) sm ... |
| m06 | theory | closure-one-squaring: closures by 1 squaring (paths <= 2) instead of 4 | REJECTED | 1 | src/Lib.antt:1025:15: TypeMismatch: in `mp-ra-is-sc`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch ( ... |
| m07 | theory | po-off-by-one: program order uses pos a <= pos b (reflexive) | REJECTED | 1 | src/Lib.antt:985:12: TypeMismatch: in `mp-codes`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch (allo ... |
| m08 | theory | outcome-weight-off-by-one: observable i weighted 2^(i+1) | REJECTED | 1 | src/Lib.antt:985:12: TypeMismatch: in `mp-codes`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch (allo ... |
| m09 | theory | wrong-expected-verdict: claim the SB weak outcome is forbidden | REJECTED | 1 | src/Lib.antt:1214:19: TypeMismatch: in `sb-weak-verdict`: expected type `verdict tSB 0 ≡ false`, but this has type `verdict tSB 0 ≡ memN 0 (0 ∷ 1 ∷ 2  ... |
| m10 | theory | dropped-hypothesis: verdict-sound without the closure certificate | REJECTED | 1 | src/Lib.antt:811:133: TypeMismatch: in `verdict-sound`: as printed, the two types differ only where one has `true` (expected), right after `allProd (o ... |
| m11 | theory | table-wrong-mask: export table row 13 (IRIW+F.sc) claims code 5 allowed | REJECTED | 1 | src/Lib.antt:1713:95: TypeMismatch: in `iriw-fsc-table`: expected type `false ≡ true`, but this has type `false ≡ false` |
| m12 | theory | sc-machine-reads-zero: the SC interleaving machine's loads always return 0 | REJECTED | 1 | src/Lib.antt:1014:13: TypeMismatch: in `mp-sc-set`: as printed, the two types differ only where one has `true` (expected), right after `codesMatch (sc ... |
| m17 | theory | transcription-error: MP+rel+acq transcribed with ld.relaxed y instead of ld.acquire y | REJECTED | 1 | src/Lib.antt:1040:20: TypeMismatch: in `mp-rel-acq-codes`: as printed, the two types differ only where one has `true` (expected), right after `codesMa ... |
| m13 | crate | rt-inverted-bit: gpu_mm_memmodel_allowed returns 1 - bit | REJECTED | 1 | error: `gpu_mm_memmodel_allowed` has goals that its tactic doesn't prove |
| m14 | crate | rt-off-by-one-bound: code <= count instead of code < count | REJECTED | 1 | error: `gpu_mm_memmodel_allowed` has goals that its tactic doesn't prove |
| m15 | crate | rt-wrong-weak-code: weak_code(13) returns 3 instead of 5 | REJECTED | 1 | error: `gpu_mm_memmodel_weak_code` has goals that its tactic doesn't prove |
| m16 | crate | rt-wrong-mask: mask_of(6) (SB+F.sc) returns 15 instead of 14 | REJECTED | 1 | error: `mask_of` has goals that its tactic doesn't prove |

sha256 of the deliverables (unchanged by the review):

| file | sha256 |
|---|---|
| `GpuMemoryModel.antt` | `b519010522448dc9c2c303d3dfbeb6de93628773bbd2bdb89519ebad1f61ac4a` |
| `memmodel.rt` | `526cdaf66d22ca7e0bc6de3419daf7a7b5d1a46fe913973dfb4b9a621958a06f` |
| `Lib.antt` | `1bf218a6362d36c4f46c6d7a69db9fd6a07f463f7ce9509c79ed5b8aed5491ab` |
| `SpecLib.antt` | `6606c6345f8330c88edaaa6504125554e91a4d76ed42e3f3df943e799a87adc5` |
| `crate.json` | `3f6a4912d7461984e8aec03700dde733a554dd876efaedebce616dd0b3341dd1` |
| `theory_head.antt` | `74a45c0469c4e29b96a2a11af78d6bf2f84d1bfe0bd37b8e9424cc907a84f848` |
| `gen_tests.py` | `1348e13bfb74f4c87f6cf7a4b65352dcebee98803df00818d702713dbcc37e08` |
| `herd_ref.py` | `e9ba3c5181a0062005556bbc09414f31912d6797cdbab95d234a62aa935e603c` |
| `test_native.py` | `0192b538809c8b8027f18297a8ae58640fd7ead3323aba3c156ee15986b92066` |
| `mutants.py` | `82fc0a184dd2cf819e948f6affb49c434da5775932ceac9244b5b89d8b9e7517` |
| `make_readme.py` | `b7ca43416c77037894282ebbf8b78c9a6d301fc9b19a6057ede7058448f3133c` |
| `receipts/dual_kernel.txt` | `af8b3a3897475a841150705a87415796b4b66f279c97a0b58fe185a3df0ffb28` |
| `receipts/mutants.json` | `604343a7ee7755425a4f9e0f2342db6536245f7acbbcc1cc8c766401d40819d5` |
| `receipts/native_test.json` | `20d2bab76d332a44f95eefb615ea3613036754bcce1810f6b9786c73abb50db1` |
| `runs/final/build_receipt.json` | `d76b2bda9890bb92f7f36b8e01fb226a44d2c6eb9f2956b2b1903e783fe86919` |
| `runs/final/gpu_mm_memmodel_proved.so` | `53db2faba81a527654dcd66fc29a52604dcbd4f48043d03f9e494e146fcba9ad` |

sha256 of the review files:

| file | sha256 |
|---|---|
| `extras/axiom-coverage/antt-project.json` | `c0aadd4aaec3c21c77609c33f3de3a4d3df6dff33c6682da46afc09f72aa8b57` |
| `extras/axiom-coverage/src/Lib.antt` | `7a2a65bacf9f2ac5baa3d34014f96161f696717776a7750be7b4e1d080ba0721` |
| `extras/axiom-coverage/src/GpuMemoryModel.antt` (byte copy of the theory) | `b519010522448dc9c2c303d3dfbeb6de93628773bbd2bdb89519ebad1f61ac4a` |
| `extras/axiom-coverage/src/AxiomCoverage.antt` | `7300640f2599140cf62117e1759d990ae32b7201e50de27942c0406f98096b48` |
| `extras/axiom-coverage/src/ScplSubsumed.antt` | `1116d4944b3ac84e5596f15713909b9c5e423b78cd8aad51a537848c90bd84fd` |
| `extras/axiom-coverage/crosscheck.py` | `9dd5b0194d41e73e10d614592dc93b0dd56a9455cb1a5529ddad262885417782` |
| `extras/axiom-coverage/final_check.sh` | `69a953a5e461b33fa65242c0b26db7f00469cc7e3d5efaa7e4077643089107f0` |
| `extras/axiom-coverage/w01_check.sh` | `c5dcb46607377d0e4a8f275902498ffd219bbe793de183a210d0e03a57189033` |
| `extras/axiom-coverage/parse_w01.py` | `672f09ec06c850ef81490c4aa5eb23d23e4cb7fd1249e8918f187588ae9bc4a8` |
| `extras/axiom-coverage-mutants/make_mutants.py` | `19ff64a1597c21fe7eb22d316ca130ea3f1d90e8c45954ba402cf4b0ce8a8206` |
| `extras/axiom-coverage-mutants/make_mutants_b.py` | `fba5c6b12a293356e661bcd389624a6613f2e8e6afdd1aba6ff59ab078484b87` |
| `extras/axiom-coverage-mutants/parse_mutants.py` | `1f8b9b04d2112a2ee04798a5dbfbe4c1c99147c59a7d70c0a9615d1f0dbee10d` |
| `extras/axiom-coverage-mutants/run_check.sh` | `17011544c93ca2ce96e373f1667f141cdac2efd4f462e505ce830d1fd0010dd8` |
| `extras/axiom-coverage-w01/src/GpuMemoryModel.antt` (= `verify/mutants/w01/GpuMemoryModel.antt`) | `72fcdb8fd0f8c6d01f76114fbc6acceab5c5f7cb1992664ac7e402cfb8100dea` |
| `receipts/v2/crosscheck.json` | `05066314706a6969ac132631535c3a20433584ccf1c4f01fc4db79ef9f0b112b` |
| `receipts/v2/extras_check.txt` | `71fc72df637a8fcf8b846f31a7fbf3066944fffa829cab297bacbc11d1a4d11e` |
| `receipts/v2/extras_dual_kernel.txt` | `acfcd3ccc204935d131a1e16bd2d6bbd32f9b3a3d147e842fcaf57ad7fd44385` |
| `receipts/v2/extras_theory_sha256.txt` | `9126089bd3a0024a6b276d89e7296bce14c325c143ce033348ee15872dadec6d` |
| `receipts/v2/w01_extras_check.txt` | `6a2b01dc8132b4ba8733e3b49b3fd1d8eff617ad9d228fdccc5518141edf363f` |
| `receipts/v2/w01_extras.json` | `781dc0eec1c532698e7406d757d6010be4a402a2fdd265197c8bf897f9379bf0` |
| `receipts/v2/extras_mutants_check.txt` | `283b9f9de8273c1dd934852ae523412d137bd17b3efde7a1cbad5f82d94348aa` |
| `receipts/v2/extras_mutants_b_check.txt` | `56d30feec3f78bac1b23100420d8daee9bc1065deb00ccc90a94c43a9452ba59` |
| `receipts/v2/extras_mutants_run1.json` | `7c8c4f20b1ac7794b24a5ef042e19a01af47734a34b74ea0f0a4c030381833ab` |
| `receipts/v2/extras_mutants.json` | `b221ef75ab4429c0782b2f6387021ebe56c087aeee3ee654b2c2011051cae08d` |

## What is proved, what is computed, what is tested

* Proved in AnTT and rechecked by antt-core with both kernels (trusting the native ℕ extension): every
  general theorem above, with its hypotheses, for all tests, all candidates and all matrices.
* Proved by evaluation: every `P-*` theorem, and the computed theorems of the extras. The elaborator and
  both kernels compute them, with ℕ arithmetic answered by the native extension. These are proofs,
  specific to the tests named.
  * The closure fixed point is certified per test (`P-closed`), not proved for arbitrary programs.
  * The SC-implies-allowed fact (`P-sc-allowed`) is per test, not a general theorem.
* Proved in AnTT in the review extras (`extras/axiom-coverage/`, rechecked by antt-core with both kernels,
  trusting the native ℕ extension):
  * in general, with their hypotheses: the selection-model theorems (`judgeSel-*`, `verdictSel-*`,
    `allowed-to-sel`, `sel-monotone`, `sel-all-iff`) and `scpl-subsumed` with its two corollaries;
  * by evaluation: the theorems of the three new tests and the catalogue drop profiles.
* Proved by the Rattle theorem stage: the three exports' source bodies meet their contracts (receipt above).
  No theorem covers the compiled `.so`.
* Tested, not proved: the compiled `.so`, against a Python herd-style enumerator (`test_native.py`, the same
  reference as `herd_ref.py`).
  * What the reference is: independent code that parses the catalogue's thread strings itself. It is a
    second implementation of the same formalization: it copies the AnTT formalization's decomposition and
    choices (sw over external rf only, Coherence as irreflexive(causality;co), causality = base ∪ rf;base,
    the same three pattern forms). So it checks the implementation and the hand transcription, not the
    reading of PTX. Both readings of the PTX text are by the same author. The verifier's
    `verify/my_ref.py` makes other literal choices and agrees on every pair.
  * What is tested: every catalogue (test, code) pair; edge cases around them (ids 0..39 and 8 large ids,
    codes 0..39 and 8 large codes); 220,000 random u32 inputs (240,000 checks); the catalogue's expected
    weak verdicts and every SC outcome. 242,492 cases in all.
* By construction, not proved: that the pair-choice encoding (`opts`, `InProd`) lists every candidate
  execution. It is supported by `P-sane` and by `P-candidates` matching the Python count.

## Limits

* A fragment:
  * one scope (.gpu; no .cta / .cluster / .sys scope differences);
  * no proxies, and no mixed sizes or partial overlap;
  * no non-strong (weak) accesses, and so no data races;
  * no RMW / atomics (the atomicity axiom is not modeled);
  * no dependencies (no thin air is vacuous);
  * no bar.sync / mbarrier synchronization;
  * two locations, at most 16 events per test (the checker squares 4 times; `P-closed` certifies the fixed
    point for each catalogue test).
* Base causality is TC(po ∪ sw); PTX's proxy-preserved base causality coincides with it without
  proxies. sw uses external rf; internal rf is already ordered by po.
* **Axiom coverage.** In the 15-test catalogue Coherence is never violated by any candidate, and SC per
  location and Fence-SC are never the only violated axiom. Dropping any one of the three changes no
  catalogue verdict, and a theory with Coherence deleted from the axioms and the checker passes all 466
  declarations of the theory. Only Causality is exercised by the catalogue's computed verdicts, by the
  export table and by the native test. The review extras add three theory-only tests where Coherence
  decides, and with them that deletion is rejected (`receipts/v2/w01_extras.json`).
  * SC per location is proved redundant for sane candidates (`scpl-subsumed`), and Fence-SC was never
    decisive (on paper it cannot be). So no verdict theorem can pin either.
  * Their statements are pinned only by the checker-meaning theorems: `checkM-complete` / `checkM-sound`
    in the theory, and `judgeSel-sound` / `judgeSel-complete` / `sel-all-iff` in the extras.
  * A consistent rewrite of both the proposition and its Boolean check would go unnoticed by every verdict.
* It is our formalization of the published PTX model, checked only against the 15-test catalogue and the
  three review tests. It is not NVIDIA's formal model and not a statement about any GPU's hardware design.
  The build receipt's own scope applies: it checks the contracts and AnTT proofs with this compiler build,
  and does not prove the compiler, the CUDA driver, ptxas or GPU hardware.
* Stale text in frozen files, noted here instead of edited (the receipts certify those exact bytes):
  * The "Layout of the file" comment at the top of `GpuMemoryModel.antt` (lines 10-15) is stale. It lists
    5 items, and its items for sections 2 and 5 are wrong. The file's real sections are: 0 small Boolean
    and counting lemmas; 1 relations as n x n Boolean matrices and their transitive closure; 2 events,
    litmus tests and the model's relations; 3 the axioms as propositions; 4 the Boolean checker and what it
    means; 5 candidate executions, their enumeration, outcomes and verdicts; 6 the litmus catalogue,
    verdicts, SC outcomes and the export table.
  * `sec6_final.antt` is the live section 6: `theory_head.antt` + `sec6_final.antt` is
    `GpuMemoryModel.antt`, and `gen_tests.py` regenerates `sec6_final.antt` byte for byte. `sec6.antt`
    (44,151 bytes) is an older, superseded draft, kept because nothing may be deleted.

## Reproduce

```
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m6-memmodel
python3 $M/gen_tests.py | cmp - $M/sec6_final.antt               # section 6 regenerates byte for byte
cat $M/theory_head.antt $M/sec6_final.antt | cmp - $M/GpuMemoryModel.antt
$W/tools/antt_check.sh $M/antt $M/GpuMemoryModel.antt
$W/tools/antt_check.sh --fresh --dual $M/antt $M/GpuMemoryModel.antt
python3 $W/tools/build_crate.py $M $M/runs/NEW_DIR
python3 -I $M/test_native.py $M/runs/final/gpu_mm_memmodel_proved.so OUT.json
python3 $M/mutants.py NEW_TAG
# review extras (cache dirs must be new and absolute; nothing is deleted)
cd $M/extras/axiom-coverage && ANTT_CACHE_DIR=$PWD/cache-NEW $W/tools/gate.sh antt /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src
$W/tools/gate.sh antt /mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core --kernel both --allow-native-ext nat --hashes $PWD/cache-NEW
python3 -I -B $M/extras/axiom-coverage/crosscheck.py OUT.json 20000 20261227
```

## Independent verification (2026-12-27)

An independent verifier (agent `cc-opus55-gpu-mm-v6`) reviewed the module and returned
**confirmed_with_notes**: every claim it checked holds, and no theorem is overstated or wrong. Its outputs
are in `verify/` (`verify_receipt.json` is the summary).

* **Rebuild: byte-identical.** All stages passed (bodies, object, imports, shared-image, theorem,
  typing, verdict -O3 --no-fallback) and the forbidden-token scan was empty. The rebuilt library's sha256
  `53db2faba81a527654dcd66fc29a52604dcbd4f48043d03f9e494e146fcba9ad` equals `runs/final`'s
  (`verify/rebuild/`, `verify/rebuild.log`).
* **Dual kernel: passed.** Fresh cache: 466 declarations admitted, 0 rejected, 0 with holes;
  `checked: 4823 items`; 847 items answered by native code; ANTT_CHECK_RC=0, ANTT_CORE_DUAL_RC=0. These are
  the same figures as `receipts/dual_kernel.txt` (`verify/dual_kernel.txt`).
* **Extra mutants: 6 of 6 rejected** (`verify/mutants/v01`-`v06`, `verify/mutants.json`).
  * v01-v05 are wrong export bodies; each fails at its exact-contract goal.
  * v06 changes the theory table and the oracle consistently; the theory's `wrc-rel-acq-table`
    (GpuMemoryModel.antt:1768) catches it.
  * Separately, the theory experiment `verify/mutants/w01` (Coherence deleted from the axioms and the
    checker) **survived**: all 466 declarations were admitted. That is the main finding, closed by the
    review extras.
* **Native re-test: 242,492 cases, 0 mismatches**, run with `python3 -I test_native.py` on the builder's
  `.so` and on the rebuilt one (same sha256). The per-test data equal the builder's receipt
  (`verify/native_test_final.json`, `verify/native_test_rebuild.json`, `verify/native_final.log`).
* **Own reference.** `verify/my_ref.py` was written from the PTX text with deliberately different literal
  choices: sw from any rf, base causality as a fixpoint, reflexive Coherence and Fence-SC, rule-by-rule
  Causality, DFS cycle search. It agrees with the AnTT lists and the `.so` on every (test, code) pair
  (`verify/my_ref.json`, disagreements `[]`), and 33 hand spot-checks agree. `gen_tests.py` regenerates
  section 6 byte for byte (`verify/scratch/sec6_regen.antt` equals `sec6_final.antt`).
* **Axiom usage** (`verify/axiom_usage.py`): no catalogue candidate violates Coherence, and only Causality
  (fr part: 6 tests; rf part: LB+acq+rel) is ever the only violated axiom.
* **Audit counts.**
  * Theorem audit: 15 entries, all confirmed.
  * Defects: 6 (1 should_fix, 5 notes).
  * README fixes: 5.

  Every item is listed in "Changes after review".
* **The verifier's own slip.** Before creating `verify/`, it wrote one 9 KB scratch file outside the
  folder, `/tmp/m6v_s4.txt` on geth (a sed copy of theory lines 520-615). The no-delete rule means it
  stays; `verify/scratch/s4.txt` is the in-folder copy.

## Changes after review

Review fixes by agent `cc-opus55-gpu-mm-f6`, 2026-12-27.

**Frozen files.** Nothing frozen was changed: the theory, `memmodel.rt`, `SpecLib.antt`, `Lib.antt`,
`crate.json`, `runs/`, `mutants/` and the existing `receipts/` keep their bytes and sha256 (table above).

**New files.**
* New proofs: `extras/axiom-coverage/`.
* New mutants: `extras/axiom-coverage-mutants/`.
* The w01 re-run: `extras/axiom-coverage-w01/`.
* New receipts: `receipts/v2/`.
* The pre-review README is kept as `README_v1.md`.
* No test or harness script was edited, so no `_v1` copy was needed. The cross-check is a new script,
  `extras/axiom-coverage/crosscheck.py`, which imports `herd_ref.py` and `verify/my_ref.py` unchanged.
* Disk: the new files take about 20 MB (`extras/` 19 MB, most of it the two AnTT caches; `receipts/v2/` 0.7 MB).

| # | verifier finding (severity) | what was done |
|---|---|---|
| D1 | Only Causality ever decides a verdict in the 15-test catalogue; Coherence is never violated, SC per location and Fence-SC are never decisive, and a theory with Coherence deleted passes every theorem (should_fix). | **Lemmas added** (`extras/axiom-coverage/`): (1) the model with any subset of the axioms, sound and complete (`judgeSel-*`, `verdictSel-*`, `sel-all-iff`); (2) S+rel+acq and 2+2W+F.sc, whose weak outcomes Coherence alone forbids, and R+F.sc, where Coherence and Causality-fr are jointly decisive, each with computed verdicts, SC sets, candidates and drop/only profiles and the Prop theorems `*-no-coherence-allows` / `*-coherence-alone-forbids`; (3) the drop profiles of the 8 forbidden catalogue tests; (4) `scpl-subsumed` with `drop-scpl-allowed` / `drop-scpl-verdict`: SC per location is proved redundant for sane candidates, so the requested "SC per location decides" test cannot exist. Fence-SC: never decisive in any test or in a 20,000-program search; the paper argument is stated, not proved. **Closed:** the verifier's w01 against the extras is now REJECTED (`receipts/v2/w01_extras.json`). **README:** the limits sentence on axiom decisiveness. |
| D2 | The native-test reference is independent code but copies the AnTT formalization's choices (note). | **README fixed:** it is called a second implementation of the same formalization (sections "Trusted base", "Findings", "What is proved"), naming the copied choices, with the verifier's differing reference as the extra check. |
| D3 | The by-evaluation proofs also trust the native nat extension (note). | **README fixed:** "Trusted base" says both kernels accept answers from `native-extensions: nat`, with the counts: 847 of 4823 items in `receipts/dual_kernel.txt`, and 1199 of 5313 for the extras. |
| D4 | The `.so` is covered by testing, not by a theorem (note). | **README fixed:** "Trusted base", "The oracle" and "What is proved" say the `.so` is tested, not proved, quoting Rattle's own "no theorem covers the executable". |
| D5 | Stale "Layout of the file" comment in the theory; stale `sec6.antt`; the Reproduce line writes a file of that name (note). | **Documented limit:** the theory is frozen, so the comment stays. "Limits" gives the real sections 0-6, names `sec6_final.antt` as the live section 6 and `sec6.antt` as superseded. **README fixed:** the Reproduce lines now compare with `cmp` and write nothing. |
| D6 | "enumeration covers every rf/co/S choice (collect-i/collect-e)" reads stronger than the theorem (note). | **README fixed:** "(by construction)" added. The theorem list says `collect-i` covers the option-list product, and that the product is every candidate execution by construction, not by a theorem. |
| R1-R5 | The five README fixes of the verdict (limits sentence; native nat; `.so` not covered by a theorem; second implementation; stale header and `sec6_final.antt`). | Done as D1-D5 above (R1 with D1, R2 with D3, R3 with D4, R4 with D2, R5 with D5). |
| T1 | Claims keep the hypotheses of their AnTT statements (review task). | **README fixed:** the theorem list was rewritten to carry them: the range and `closedB` hypotheses of `clo-complete`; the ranges and `closedM` of `checkM-sound`; `closedAll` of `verdict-sound`; `codesMatch` compares codes below 2^observables; "no consistent execution among the encoded candidates"; the Python count equality is a receipt cross-check; the oracle chain stops at the Rattle source bodies. |
| T2 | Cross-check the new verdicts with the Python references (review task). | `receipts/v2/crosscheck.json`: `herd_ref.py` and `verify/my_ref.py` agree with the AnTT allowed sets, SC sets and candidate counts of the 3 new tests (and of the 15 catalogue tests). The per-axiom variant reproduces every drop/only profile. The random search supports the subsumption remarks. |
| T3 | Every new theorem gets at least 2 wrong variants (review task). | 232 statement mutants (two for each of the 116 theorems), all REJECTED at the mutated theorem. m003-m006 were rejected only by a Scope error and were replaced by m233-m236, which are REJECTED (`receipts/v2/extras_mutants.json`). |

**Open items.**
* Fence-SC's non-decisiveness is supported by computation and a paper argument only, not by an AnTT
  theorem. A consistent rewrite of Fence-SC or SC per location (proposition and Boolean check together)
  would not change any verdict.
* The three review tests are theory-only. They are not in the export table, the `.so` or the native test,
  and silicon has not run them.
* The stale comment in the frozen theory remains.
