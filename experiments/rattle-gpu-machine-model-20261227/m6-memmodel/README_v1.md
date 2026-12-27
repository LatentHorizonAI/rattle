# M6: a scoped PTX memory-consistency fragment with litmus verdicts (`gpu_mm_memmodel`)

Part of the cc-gpu-machine-model suite (agent `cc-opus55-gpu-mm-m6`, 2026-12-27). Folder:
`/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/`.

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
  entry from each list, and `wfB` that co and S are transitive.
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
* `Allowed t k`: some candidate execution of test t whose outcome code is k satisfies every axiom
  (`Consistent`). The outcome code is the catalogue's: sum over observables o_i of (o_i holds) << i;
  a read's value is its rf source's value, a final value is the co-last write's value.

## Theorems (AnTT names in `GpuMemoryModel.antt`), in plain words

General (for every test, not by computation):

* `clo-sound`: every entry of a computed closure matrix is a real path (`TC`).
* `clo-complete`: if the closure passes the fixed-point check `closedB`, every path is an entry.
* `checkM-complete` / `judgeC-complete`: if a candidate satisfies the axioms, the Boolean checker
  says so (no side condition).
* `checkM-sound` / `judgeC-sound`: if the checker says consistent and the candidate's closures pass
  the fixed-point check, the candidate satisfies the axioms.
* `collect-i`: the enumeration visits every candidate in the product of the option lists, i.e.
  every rf / co / S choice; `collect-e`: every code it collects comes from such a candidate;
  `allProd-e`: a computed "for all candidates" fact holds of each candidate.
* `verdict-complete`: `Allowed t k → verdict t k ≡ true`. So a code computed as forbidden has
  **no** consistent candidate execution (no side condition).
* `verdict-sound`: `closedAll t ≡ true → verdict t k ≡ true → Allowed t k`.
* `table-all`: for every test id t and code k < `tcount t`, `vtable t k ≡ cond (verdict (testOf t) k) 1 0`;
  `table-all-meaning`: for those t, k, `vtable t k ≡ 1` gives `Allowed (testOf t) k` and
  `vtable t k ≡ 0` gives its negation; `table-unknown`, `table-out-of-range`, `count-unknown`,
  `count-zero`: unknown ids (0 and above 15) and codes at or above 2^observables give 2.

Per catalogue test (prefixes `mp`, `mp-rel-acq`, `mp-far`, `mp-fsc`, `sb`, `sb-fsc`, `sb-far`, `lb`,
`lb-acq-rel`, `corr`, `w2p2` (2+2W), `iriw`, `iriw-fsc`, `wrc-rel-acq`, `wrc`), each by evaluation:

* `P-codes`: the computed allowed codes are exactly the listed set; `P-verdicts`: the verdict of each
  code; `P-closed`: the closure certificate holds for every candidate.
* Required theorem 1: `P-weak-verdict` (computed verdict of the weak outcome equals
  `expected_weak_verdict`) and its propositional form `P-weak-allowed : Allowed T w` or
  `P-weak-forbidden : Allowed T w → ⊥`.
* Required theorem 2: `P-sc-set` (the SC interleaving machine `scCodes` yields exactly the listed SC
  codes) and `P-sc-allowed : (k : ℕ) → memN k (scCodes T) ≡ true → Allowed T k`.
* Required theorem 3 (checker meaning) is the general list above, plus `P-sane` (every enumerated
  candidate has one rf source per read, co total with the initial write first, S total, both
  irreflexive) and `P-candidates` (the number of well-formed candidates, equal to the independent
  Python count).
* Optional theorem 4, refined: with every load ld.acquire and every store st.release (`upRA`),
  `P-ra-is-sc` proves allowed = SC exactly for 11 tests (MP, MP+rel+acq, MP+F.ar, MP+F.sc,
  SB+F.sc, LB, LB+acq+rel, CoRR, IRIW+F.sc, WRC+rel+acq, WRC). **The statement as posed is false**
  for 4 tests: `sb-ra-not-sc`, `sb-far-ra-not-sc`, `w2p2-ra-not-sc`, `iriw-ra-not-sc` (with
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

## Findings

* No disagreement: for all 15 catalogue tests the verdict computed from the axioms equals
  `expected_weak_verdict` (theorems `P-weak-verdict`, `P-weak-allowed` / `P-weak-forbidden`), and the
  independent Python enumerator agrees on every (test, code) pair (`receipts/native_test.json`).
* In every test, the allowed codes are the SC codes plus the weak code when it is allowed
  (compare the `P-codes` and `P-sc-set` sets in the table above).
* The optional statement "with every access acquire/release, the allowed outcomes are exactly the SC
  ones" is false for SB, SB+F.ar, 2+2W and IRIW (theorems `P-ra-not-sc`, `P-ra-allows-non-sc`) and
  true for the other 11 tests (`P-ra-is-sc`). In the weak outcomes of SB and SB+F.ar every load
  returns the initial value and 2+2W has no loads, so no synchronizes-with edge forms. In IRIW the
  acquire loads do synchronize with the release stores they read, but that orders each reader after
  one writer and never orders the two independent stores, so the two readers may still see them in
  opposite orders. fence.sc is what forbids these weak outcomes (SB+F.sc, IRIW+F.sc).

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

The chain of meaning: the Rattle theorem stage proves each body against its contract; `table-all`
and `table-all-meaning` prove the table rows equal the verdicts computed from the axioms;
`verdict-sound` and `verdict-complete` tie those verdicts to `Allowed`.

## Receipts

* Final crate build `runs/final/build_receipt.json`: status **passed**, every stage
  (bodies, object, imports, shared-image, theorem, typing, verdict -O3 --no-fallback) exit 0,
  forbidden_token_scan `[]`, library sha256 `53db2faba81a527654dcd66fc29a52604dcbd4f48043d03f9e494e146fcba9ad`.
* Dual kernel `receipts/dual_kernel.txt` (fresh cache, then antt-core `--kernel both`): passed (ANTT_CHECK_RC=0, ANTT_CORE_DUAL_RC=0);
  `src/Lib.antt: 466 declaration(s) admitted, 0 rejected, 0 with holes`; `checked: 4823 items`.
* Mutants `receipts/mutants.json` (`mutants.py`, run tag `c`, copies in `mutants/mNN-c/`): 17 of 17 REJECTED.
  Earlier runs left in `mutants/` are superseded: tag `a` (16 mutants, all rejected, against the
  theory before its last 6 table theorems were added; its m06 edit missed `clo-sound n 4`), tag `b`
  (stopped after m02 because each theory mutant kept a 6.9 MB cache; tag `c` checks with the cache off).
* Native test `receipts/native_test.json` (`python3 -I test_native.py`): 242492 cases, 0 mismatches.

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

sha256 of the deliverables:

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

## What is proved, what is computed, what is tested

* Proved in AnTT (and rechecked by antt-core with both kernels): every general theorem above, for
  all tests, all candidates and all matrices.
* Proved by evaluation (the kernel computes it; these are proofs, specific to the 15 catalogue
  tests): every `P-*` theorem. The closure fixed point is certified per test (`P-closed`), not proved
  for arbitrary programs; the SC-implies-allowed fact (`P-sc-allowed`) is per test, not a general
  theorem.
* Proved by the Rattle theorem stage: the three exports meet their contracts (receipt above).
* Tested, not proved: the compiled `.so` against an independent Python herd-style enumerator
  (`test_native.py`, the same reference as `herd_ref.py`) that parses the catalogue's thread strings
  itself and was written from the PTX text, not from the AnTT code: every catalogue (test, code)
  pair, edge cases around them (ids 0..39, large ids, codes 0..39, large codes) and 220,000 random
  u32 inputs; plus the catalogue's expected weak verdicts and every SC outcome. Independence is of
  code; both readings of the PTX text are by the same author.
* By construction, not proved: that the pair-choice encoding (`opts`, `InProd`) lists every
  candidate execution; supported by `P-sane` and by `P-candidates` matching the Python count.

## Limits

* A fragment: one scope (.gpu; no .cta / .cluster / .sys scope differences), no proxies, no mixed
  sizes or partial overlap, no non-strong (weak) accesses and so no data races, no RMW / atomics
  (the atomicity axiom is not modeled), no dependencies (no thin air is vacuous), no bar.sync /
  mbarrier synchronization, two locations, at most 16 events per test (the checker squares 4 times;
  `P-closed` certifies the fixed point for each catalogue test).
* Base causality is TC(po ∪ sw); PTX's proxy-preserved base causality coincides with it without
  proxies. sw uses external rf; internal rf is already ordered by po.
* It is our formalization of the published PTX model, checked only against the 15-test catalogue.
  It is not NVIDIA's formal model and not a statement about any GPU's hardware design; the build
  receipt's own scope applies (it checks the contracts and AnTT proofs with this compiler build, and
  does not prove the compiler, the CUDA driver, ptxas or GPU hardware).

## Reproduce

```
W=/mnt/geth-vol1/cc-gpu-machine-model-20261227; M=$W/m6-memmodel
python3 $M/gen_tests.py > sec6.antt; cat $M/theory_head.antt sec6.antt   # = GpuMemoryModel.antt
$W/tools/antt_check.sh $M/antt $M/GpuMemoryModel.antt
$W/tools/antt_check.sh --fresh --dual $M/antt $M/GpuMemoryModel.antt
python3 $W/tools/build_crate.py $M $M/runs/NEW_DIR
python3 -I $M/test_native.py $M/runs/final/gpu_mm_memmodel_proved.so OUT.json
python3 $M/mutants.py NEW_TAG
```
