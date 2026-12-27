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

