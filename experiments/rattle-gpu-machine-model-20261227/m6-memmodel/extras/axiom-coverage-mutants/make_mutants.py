#!/usr/bin/env python3
"""Statement mutants of every theorem of extras/axiom-coverage (m6-memmodel review fix, cc-opus55-gpu-mm-f6).

Each mutant changes ONE theorem's statement (its signature line) and keeps its proof, so the checker must
reject that theorem. Two kinds of mutant module:
  AC (theorems of AxiomCoverage): a small module that imports every pub name of the unchanged AxiomCoverage
     except the mutated theorem and restates that theorem, mutated, with its original proof;
  SS (theorems of ScplSubsumed): the same, importing every pub name of the unchanged ScplSubsumed except the
     mutated lemma.
All mutant modules are checked together in ONE project (check/), next to the unchanged theory and modules,
by a single `antt check` (run through tools/gate.sh by the caller); parse_mutants.py reads the result.
usage: python3 -I make_mutants.py [--dry]   (writes mNNN/ and check/; refuses to overwrite; --dry only validates)
"""
import json, os, re, sys

H = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/extras"
SRC = H + "/axiom-coverage/src"
OUT = H + "/axiom-coverage-mutants"
AC = open(SRC + "/AxiomCoverage.antt", encoding="utf-8").read()
SS = open(SRC + "/ScplSubsumed.antt", encoding="utf-8").read()

# (module, theorem, old, new, why the new statement is wrong, extra theory imports)
M = []
def m(mod, thm, old, new, why, imp=""):
    M.append(dict(module=mod, theorem=thm, old=old, new=new, why=why, imports=imp))

# ---------------- AxiomCoverage ----------------
m("AC", "sel-all-iff", "(AxSel allOn es c → Consistent es c)", "(AxSel (dropSel 3) es c → Consistent es c)", "the four axioms without Coherence do not give Consistent (S+rel+acq weak candidate)")
m("AC", "sel-all-iff", "(Consistent es c → AxSel allOn es c)", "(AxSel (onlySel 3) es c → AxSel allOn es c)", "Coherence alone does not give all five axioms")
m("AC", "judgeSel-sound", "→ AxSel s es c", "→ AxSel allOn es c", "the checker of a subset does not give every axiom")
m("AC", "judgeSel-sound", "judgeSel s es c ≡ true →", "judgeSel (dropSel 0) es c ≡ true →", "the checker without SC per location does not give AxSel s when s keeps it (a cyclic po-loc candidate)")
m("AC", "judgeSel-complete", "→ judgeSel s es c ≡ true", "→ judgeSel allOn es c ≡ true", "AxSel of a subset does not make the full checker pass")
m("AC", "judgeSel-complete", "AxSel s es c →", "AxSel (dropSel 3) es c →", "four axioms without Coherence do not make every checker pass")
m("AC", "verdictSel-complete", "→ verdictSel s p o k ≡ true", "→ verdictSel allOn p o k ≡ true", "allowed by a subset is not allowed by all axioms (S+rel+acq code 3)")
m("AC", "verdictSel-complete", "→ verdictSel s p o k ≡ true", "→ verdict (mkT p o) k ≡ true", "allowed by a subset is not the theory's verdict")
m("AC", "verdictSel-sound", "→ AllowedSel s p o k", "→ Allowed (mkT p o) k", "a code computed allowed by a subset is not allowed by the full model")
m("AC", "verdictSel-sound", "verdictSel s p o k ≡ true →", "verdictSel (dropSel 3) p o k ≡ true →", "computed allowed without Coherence does not give AllowedSel s for s keeping Coherence")
m("AC", "allowed-to-sel", "Allowed (mkT p o) k → AllowedSel s p o k", "AllowedSel s p o k → Allowed (mkT p o) k", "the converse is false (S+rel+acq code 3 with Coherence dropped)")
m("AC", "allowed-to-sel", "→ AllowedSel s p o k", "→ AllowedSel s (upProg p) o k", "making every access acquire/release changes verdicts (MP code 1)", "upProg")
for pre, t, p, o, codes, wrongcodes, sc, wrongsc, n, wn, weak, okcode, relaxed, rimp in [
        ("sra", "tSra", "pSra", "oSra", "[ 0, 1, 2 ] 4", ("[ 0, 1, 2, 3 ] 4", "[ 0, 1 ] 4"), "[ 0, 1, 2 ] 4", ("[ 0, 1, 2, 3 ] 4", "[ 1, 2 ] 4"), "4", ("3", "8"), 3, 2,
         "Allowed (mkT [ [ ST rlx 0 2, ST rlx 1 1 ], [ LD rlx 1, ST rlx 0 1 ] ] oSra) 3 → ⊥", ""),
        ("w2fsc", "tW2fsc", "pW2fsc", "oW2fsc", "[ 0, 1, 2 ] 4", ("[ 0, 1, 2, 3 ] 4", "[ 0, 1 ] 4"), "[ 0, 1, 2 ] 4", ("[ 0, 1, 2, 3 ] 4", "[ 0, 2 ] 4"), "8", ("7", "4"), 3, 0,
         "Allowed t2p2W 3 → ⊥", "t2p2W"),
        ("rfsc", "tRfsc", "pRfsc", "oRfsc", "[ 0, 1, 2 ] 4", ("[ 0, 1, 2, 3 ] 4", "[ 0, 1 ] 4"), "[ 0, 1, 2 ] 4", ("[ 0, 1, 2, 3 ] 4", "[ 0, 1 ] 4"), "8", ("7", "4"), 3, 1,
         "Allowed (mkT [ [ ST rlx 0 1, FN far, ST rlx 1 1 ], [ ST rlx 1 2, FN far, LD rlx 0 ] ] oRfsc) 3 → ⊥", "")]:
    m("AC", pre + "-codes", "[ 0, 1, 2 ] 4", wrongcodes[0], "claims the weak code 3 allowed")
    m("AC", pre + "-codes", "[ 0, 1, 2 ] 4", wrongcodes[1], "drops an allowed SC code")
    m("AC", pre + "-closed", "closedAll %s ≡ true" % t, "closedAll %s ≡ false" % t, "the certificate holds")
    m("AC", pre + "-closed", "closedAll %s ≡ true" % t, "allProd (opts (evsOf %s)) (λ c. not (closedC (evsOf %s) c)) ≡ true" % (p, p), "claims no candidate is certified", "allProd")
    m("AC", pre + "-weak-verdict", "verdict %s 3 ≡ false" % t, "verdict %s 3 ≡ true" % t, "the weak code is forbidden")
    m("AC", pre + "-weak-verdict", "verdict %s 3 ≡ false" % t, "verdict %s %d ≡ false" % (t, okcode), "code %d is allowed (an SC code)" % okcode)
    m("AC", pre + "-weak-forbidden", "Allowed %s 3 → ⊥" % t, "Allowed %s %d → ⊥" % (t, okcode), "code %d is allowed" % okcode)
    m("AC", pre + "-weak-forbidden", "Allowed %s 3 → ⊥" % t, relaxed, "the weakened test (no rel/acq, no F.sc) allows code 3 (Python reference)", rimp)
    m("AC", pre + "-sc-set", "[ 0, 1, 2 ] 4", wrongsc[0], "no interleaving gives code 3")
    m("AC", pre + "-sc-set", "[ 0, 1, 2 ] 4", wrongsc[1], "drops an SC code")
    m("AC", pre + "-sc-allowed", "memN k (scCodes %s) ≡ true" % t, "memN k [ 0, 1, 2, 3 ] ≡ true", "code 3 is not allowed")
    m("AC", pre + "-sc-allowed", "memN k (scCodes %s) ≡ true" % t, "memN k (scCodes %s) ≡ false" % t, "code 3 is not SC and not allowed")
    m("AC", pre + "-sane", "saneAll %s ≡ true" % t, "saneAll %s ≡ false" % t, "every candidate is sane")
    m("AC", pre + "-sane", "saneAll %s ≡ true" % t, "allProd (opts (evsOf %s)) (λ c. not (saneC (evsOf %s) c)) ≡ true" % (p, p), "claims no candidate is sane", "allProd, saneC")
    m("AC", pre + "-candidates", "nWF %s ≡ %s" % (t, n), "nWF %s ≡ %s" % (t, wn[0]), "off by one")
    m("AC", pre + "-candidates", "nWF %s ≡ %s" % (t, n), "nWF %s ≡ %s" % (t, wn[1]), "wrong count")
dp = {"sra": "[ false, false, false, true, false ]", "w2fsc": "[ false, false, false, true, false ]", "rfsc": "[ false, true, false, true, false ]"}
op = {"sra": "[ true, true, true, false, true ]", "w2fsc": "[ true, true, true, false, true ]", "rfsc": "[ true, true, true, true, true ]"}
dpw = {"sra": ("[ false, false, false, false, false ]", "[ false, true, false, true, false ]"),
       "w2fsc": ("[ false, false, false, false, false ]", "[ false, false, true, true, false ]"),
       "rfsc": ("[ false, false, false, true, false ]", "[ false, true, false, false, false ]")}
opw = {"sra": ("[ true, true, true, true, true ]", "[ true, false, true, false, true ]"),
       "w2fsc": ("[ true, true, true, true, true ]", "[ false, true, true, false, true ]"),
       "rfsc": ("[ true, true, true, false, true ]", "[ true, false, true, true, true ]")}
for pre in ("sra", "w2fsc", "rfsc"):
    m("AC", pre + "-drop-profile", dp[pre], dpw[pre][0], "wrong entry for a decisive axiom")
    m("AC", pre + "-drop-profile", dp[pre], dpw[pre][1], "wrong entry for a non-decisive axiom")
    m("AC", pre + "-only-profile", op[pre], opw[pre][0], "wrong entry for Coherence alone")
    m("AC", pre + "-only-profile", op[pre], opw[pre][1], "wrong entry for another single axiom")
for pre, p, o in (("sra", "pSra", "oSra"), ("w2fsc", "pW2fsc", "oW2fsc")):
    m("AC", pre + "-no-coherence-allows", "AllowedSel (dropSel 3) %s %s 3" % (p, o), "AllowedSel (dropSel 1) %s %s 3" % (p, o), "dropping Causality-fr keeps code 3 forbidden")
    m("AC", pre + "-no-coherence-allows", "AllowedSel (dropSel 3) %s %s 3" % (p, o), "AllowedSel (dropSel 4) %s %s 3" % (p, o) if pre == "w2fsc" else "AllowedSel allOn %s %s 3" % (p, o), "that model forbids code 3")
    m("AC", pre + "-coherence-alone-forbids", "AllowedSel (onlySel 3) %s %s 3 → ⊥" % (p, o), "AllowedSel (onlySel 1) %s %s 3 → ⊥" % (p, o), "Causality-fr alone allows code 3")
    m("AC", pre + "-coherence-alone-forbids", "AllowedSel (onlySel 3) %s %s 3 → ⊥" % (p, o), "AllowedSel (onlySel 3) %s %s %d → ⊥" % (p, o, 2 if pre == "sra" else 1), "Coherence alone allows that code")
m("AC", "rfsc-no-coherence-allows", "AllowedSel (dropSel 3) pRfsc oRfsc 3", "AllowedSel (dropSel 0) pRfsc oRfsc 3", "dropping SC per location keeps code 3 forbidden")
m("AC", "rfsc-no-coherence-allows", "AllowedSel (dropSel 3) pRfsc oRfsc 3", "AllowedSel (dropSel 4) pRfsc oRfsc 3", "dropping Fence-SC keeps code 3 forbidden")
m("AC", "rfsc-no-causality-fr-allows", "AllowedSel (dropSel 1) pRfsc oRfsc 3", "AllowedSel (dropSel 2) pRfsc oRfsc 3", "dropping Causality-rf keeps code 3 forbidden")
m("AC", "rfsc-no-causality-fr-allows", "AllowedSel (dropSel 1) pRfsc oRfsc 3", "AllowedSel allOn pRfsc oRfsc 3", "the full model forbids code 3")
m("AC", "sel-monotone", "→ verdictSel s p o k ≡ true", "→ verdictSel s p o k ≡ false", "monotonicity says true")
m("AC", "sel-monotone", "Allowed (mkT p o) k → verdictSel s p o k ≡ true", "AllowedSel s p o k → verdict (mkT p o) k ≡ true", "the converse is false")
m("AC", "catalogue-programs", "(tMPra ≡ mkT pMPra oMPra)", "(tMPra ≡ mkT pMPfar oMPra)", "MP+rel+acq has no fences")
m("AC", "catalogue-programs", "(tLBar ≡ mkT pLBar oLBar)", "(tLBar ≡ mkT pLBar oSBfsc)", "LB+acq+rel observes positions 0, not 2")
for thm, base, wa, wb in [
        ("mp-rel-acq-drop-profile", "[ false, true, false, false, false ]", "[ false, false, false, false, false ]", "[ false, true, false, true, false ]"),
        ("mp-far-drop-profile", "[ false, true, false, false, false ]", "[ false, false, false, false, false ]", "[ false, true, false, true, false ]"),
        ("mp-fsc-drop-profile", "[ false, true, false, false, false ]", "[ false, false, false, false, false ]", "[ false, true, false, true, false ]"),
        ("sb-fsc-drop-profile", "[ false, true, false, false, false ]", "[ false, false, false, false, false ]", "[ false, true, false, false, true ]"),
        ("lb-acq-rel-drop-profile", "[ false, false, true, false, false ]", "[ false, false, false, false, false ]", "[ false, false, true, true, false ]"),
        ("corr-drop-profile", "[ false, false, false, false, false ]", "[ true, false, false, false, false ]", "[ false, true, false, false, false ]"),
        ("iriw-fsc-drop-profile", "[ false, true, false, false, false ]", "[ false, false, false, false, false ]", "[ false, true, false, false, true ]"),
        ("wrc-rel-acq-drop-profile", "[ false, true, false, false, false ]", "[ false, false, false, false, false ]", "[ false, true, false, true, false ]"),
        ("corr-only-profile", "[ false, false, true, true, true ]", "[ true, false, true, true, true ]", "[ false, true, true, true, true ]")]:
    m("AC", thm, base, wa, "wrong entry for the decisive axiom")
    m("AC", thm, base, wb, "wrong entry for a non-decisive axiom")

# ---------------- ScplSubsumed ----------------
S = [
 ("rw-kind", "kindW k ≡ true → ⊥", "kindR k ≡ true → ⊥", "kR is a read"),
 ("rw-kind", "kindR k ≡ true → kindW k ≡ true", "kindR k ≡ false → kindW k ≡ false", "kF is neither"),
 ("rw-excl", "isW es a ≡ true → ⊥", "isR es a ≡ true → ⊥", "a read is a read"),
 ("rw-excl", "isR es a ≡ true → isW es a ≡ true", "isR es a ≡ false → isW es a ≡ false", "a fence is neither"),
 ("bool-false", "→ b ≡ false", "→ b ≡ true", "b = false"),
 ("bool-false", "(b ≡ true → ⊥)", "(b ≡ false → ⊥)", "b = true"),
 ("bool-ext", "→ x ≡ y", "→ x ≡ not y", "x = y = true"),
 ("bool-ext", "(y ≡ true → x ≡ true)", "(y ≡ true → y ≡ true)", "x = false, y = true"),
 ("eq-dec", "(a ≡ b) ⊎ (a ≡ b → ⊥)", "(a ≡ b) ⊎ (a ≡ suc b)", "a = 0, b = 5"),
 ("eq-dec", "(a ≡ b) ⊎ (a ≡ b → ⊥)", "(a ≡ b) × (a ≡ b → ⊥)", "contradictory"),
 ("xor-e", "(x ≡ true) ⊎ (y ≡ true)", "(x ≡ true) × (y ≡ true)", "x = true, y = false"),
 ("xor-e", "xorB x y ≡ true →", "xorB x y ≡ false →", "x = y = false"),
 ("eqb-sym", "→ eqb b a ≡ true", "→ eqb b (suc a) ≡ true", "a = b"),
 ("eqb-sym", "eqb a b ≡ true →", "eqb a b ≡ false →", "a = 0, b = 1"),
 ("eqb-trans", "→ eqb a d ≡ true", "→ eqb a (suc d) ≡ true", "a = b = d"),
 ("eqb-trans", "eqb b d ≡ true →", "eqb b d ≡ false →", "a = b = 0, d = 1"),
 ("sl-sym", "→ sameLoc es y x ≡ true", "→ sameLoc es y x ≡ false", "same location"),
 ("sl-sym", "sameLoc es x y ≡ true →", "sameLoc es x y ≡ false →", "different locations"),
 ("sl-trans", "→ sameLoc es x z ≡ true", "→ sameLoc es x z ≡ false", "one location"),
 ("sl-trans", "sameLoc es y z ≡ true →", "sameLoc es y z ≡ false →", "x, y on one location, z on another"),
 ("le-one-plus", "1 ≤ 1 + x", "2 ≤ 1 + x", "x = 0"),
 ("le-one-plus", "1 ≤ 1 + x", "1 ≤ 0 + x", "x = 0"),
 ("le-plus-r", "→ 1 ≤ 1 + x", "→ 3 ≤ 1 + x", "x = 1"),
 ("le-plus-r", "1 ≤ x → 1 ≤ 1 + x", "1 ≤ 1 + x → 1 ≤ x", "x = 0"),
 ("le-zero-plus", "→ 1 ≤ 0 + x", "→ 2 ≤ 0 + x", "x = 1"),
 ("le-zero-plus", "1 ≤ x → 1 ≤ 0 + x", "0 ≤ x → 1 ≤ 0 + x", "x = 0"),
 ("from-zero-plus", "→ x ≡ 1", "→ x ≡ 0", "x = 1"),
 ("from-zero-plus", "0 + x ≡ 1 →", "0 + x ≡ 2 →", "x = 2"),
 ("from-one-plus", "→ x ≡ 0", "→ x ≡ 1", "x = 0"),
 ("from-one-plus", "1 + x ≡ 1 →", "1 + x ≡ 2 →", "x = 1"),
 ("not-pos-zero", "x ≡ 0 →", "x ≡ 1 →", "x = 1"),
 ("not-pos-zero", "1 ≤ x → ⊥", "0 ≤ x → ⊥", "x = 0"),
 ("lt-tr", "→ p < r", "→ r < p", "0 < 1 < 2"),
 ("lt-tr", "q < r →", "r < q →", "p = 0, q = 2, r = 1 gives 0 < 1 true; p = 1, q = 2, r = 0 false"),
 ("lt-irr", "p < p → ⊥", "p ≤ p → ⊥", "p ≤ p holds"),
 ("lt-irr", "p < p → ⊥", "p < suc p → ⊥", "p < suc p holds"),
 ("po-shape-trans", "(i1 && (i3 && (eqb t1 t3 && ltb p1 p3))) ≡ true", "(i1 && (i3 && (eqb t1 t3 && ltb p3 p1))) ≡ true", "positions increase"),
 ("po-shape-trans", "(i2 && (i3 && (eqb t2 t3 && ltb p2 p3))) ≡ true", "(i2 && (i3 && (eqb t2 t3 && ltb p3 p2))) ≡ true", "p1 < p2, p3 < p2 does not order p1, p3"),
 ("po-shape-irr", "ltb p1 p1", "ltb p1 (suc p1)", "the premise is satisfiable"),
 ("po-shape-irr", "≡ true → ⊥", "≡ false → ⊥", "the premise is satisfiable"),
 ("po-trans", "→ poF es x z ≡ true", "→ poF es z x ≡ true", "po is not symmetric"),
 ("po-trans", "poF es y z ≡ true →", "poF es z y ≡ true →", "x and z need not be ordered"),
 ("po-irr", "poF es x x ≡ true", "poF es x x ≡ false", "poF es x x is false, so the premise holds"),
 ("po-irr", "poF es x x ≡ true", "isAcc es x ≡ true", "accesses exist"),
 ("countb-pos", "→ 1 ≤ countb k p", "→ 2 ≤ countb k p", "one true point"),
 ("countb-pos", "z < k →", "z < suc k →", "z = k is not counted"),
 ("countb-zero-e", "countb k p ≡ 0 →", "countb k p ≡ 1 →", "one true point"),
 ("countb-zero-e", "z < k →", "z < suc k →", "z = k is not counted"),
 ("countb-one-ex", "countb k p ≡ 1 →", "countb k p ≡ 0 →", "k = 0"),
 ("countb-one-ex", "(p z ≡ true)", "(p z ≡ false)", "p constantly true, k = 1"),
 ("countb-one-uniq", "countb k p ≡ 1 →", "countb k p ≡ 2 →", "two true points"),
 ("countb-one-uniq", "p y ≡ true → z ≡ y", "p y ≡ false → z ≡ y", "y a false point"),
 ("tc-inv", "→ J a b", "→ J b a", "J = r, a non-symmetric step"),
 ("tc-inv", "((x y : ℕ) → r x y ≡ true → J x y)", "((x y : ℕ) → r x y ≡ true → J y x)", "steps reversed"),
 ("srcIx-is", "→ w ≡ s)", "→ w ≡ w)", "two sources: srcIx gives the larger"),
 ("srcIx-is", "→ srcIx rfm r k ≡ s", "→ srcIx rfm r k ≡ suc s", "off by one"),
 ("q-trans", "→ QRel es x z", "→ QRel es z x", "write before read is not read before write"),
 ("q-trans", "QRel es y z →", "QRel es z y →", "x, z need not be related"),
 ("q-irr", "QRel es x x", "QRel es x (suc x)", "a write followed by a read"),
 ("q-irr", "QRel es x x → ⊥", "QRel es (suc x) x → ⊥", "a write followed by a read"),
 ("j-trans", "→ JRel es rfm cm n x z", "→ JRel es rfm cm n z x", "co is not symmetric"),
 ("j-trans", "→ mget cm x z ≡ true)", "→ mget cm z x ≡ true)", "a cyclic co (3-cycle) satisfies the new hypothesis"),
 ("j-irr", "mget cm x x ≡ true → ⊥)", "mget cm x x ≡ false → ⊥)", "a reflexive cm satisfies the new hypothesis"),
 ("j-irr", "JRel es rfm cm n x x → ⊥", "JRel es rfm cm n x (suc x) → ⊥", "co x (suc x) can hold"),
 ("rf-W", "→ isW es w ≡ true", "→ isW es r ≡ true", "r is a read"),
 ("rf-W", "→ isW es w ≡ true", "→ isR es w ≡ true", "w is a write"),
 ("rf-R", "→ isR es r ≡ true", "→ isR es w ≡ true", "w is a write"),
 ("rf-R", "→ isR es r ≡ true", "→ isW es r ≡ true", "r is a read"),
 ("rf-loc", "→ sameLoc es w r ≡ true", "→ sameLoc es w r ≡ false", "same location"),
 ("rf-loc", "→ sameLoc es w r ≡ true", "→ isW es r ≡ true", "r is a read"),
 ("co-W1", "→ isW es x ≡ true", "→ isR es x ≡ true", "x is a write"),
 ("co-W1", "→ isW es x ≡ true", "→ isInit es x ≡ true", "two thread writes can be ordered"),
 ("co-W2", "→ isW es y ≡ true", "→ isR es y ≡ true", "y is a write"),
 ("co-W2", "→ isW es y ≡ true", "→ isInit es y ≡ true", "y is never an initial write"),
 ("co-irr", "mget (coM es c) x x ≡ true → ⊥", "mget (coM es c) x x ≡ false → ⊥", "co x x is false"),
 ("co-irr", "mget (coM es c) x x ≡ true → ⊥", "mget (coM es c) x (suc x) ≡ true → ⊥", "co x (suc x) can hold"),
 ("co-trans", "→ mget (coM es c) x z ≡ true", "→ mget (coM es c) z x ≡ true", "co is not symmetric"),
 ("co-trans", "wfB es c ≡ true →", "saneC es c ≡ true →", "a total but cyclic co is sane, not transitive"),
 ("sane-1", "→ sA1 es c ≡ true", "→ sA1 es c ≡ false", "sane candidates exist"),
 ("sane-1", "saneC es c ≡ true →", "wfB es c ≡ true →", "transitivity does not give one source per read"),
 ("sane-2", "→ sA2 es c ≡ true", "→ sA2 es c ≡ false", "sane candidates exist"),
 ("sane-2", "saneC es c ≡ true →", "wfB es c ≡ true →", "transitivity does not give totality"),
 ("one-src", "w r) ≡ 1", "w r) ≡ 2", "one source"),
 ("one-src", "isR es r ≡ true →", "isW es r ≡ true →", "a write has no source"),
 ("src-ex", "(mget (rfM es c) w r ≡ true)", "(mget (rfM es c) r w ≡ true)", "a read is no rf source"),
 ("src-ex", "isR es r ≡ true →", "isW es r ≡ true →", "a write has no source"),
 ("src-uniq", "→ w ≡ y", "→ w ≡ suc y", "w = y"),
 ("src-uniq", "mget (rfM es c) y r ≡ true → w ≡ y", "mget (rfM es c) y r ≡ false → w ≡ y", "y a non-source"),
 ("anc-R", "→ ancC es c r ≡ w", "→ ancC es c r ≡ r", "a read's anchor is its source"),
 ("anc-R", "mget (rfM es c) w r ≡ true → ancC es c r ≡ w", "mget (rfM es c) w r ≡ false → ancC es c r ≡ w", "w a non-source"),
 ("anc-W", "isW es w ≡ true → ancC es c w ≡ w", "isR es w ≡ true → ancC es c w ≡ w", "a read's anchor is its source"),
 ("anc-W", "→ ancC es c w ≡ w", "→ ancC es c w ≡ suc w", "off by one"),
 ("tot", "(mget (coM es c) u v ≡ true) ⊎ (mget (coM es c) v u ≡ true)", "(mget (coM es c) u v ≡ true) × (mget (coM es c) v u ≡ true)", "co is antisymmetric"),
 ("tot", "sameLoc es u v ≡ true →", "sameLoc es u v ≡ false →", "co orders one location only"),
 ("tri", "(u ≡ v) ⊎ ((mget (coM es c) u v ≡ true) ⊎ (mget (coM es c) v u ≡ true))", "(u ≡ v) ⊎ (mget (coM es c) u v ≡ true)", "v may be co-before u"),
 ("tri", "sameLoc es u v ≡ true →", "sameLoc es u v ≡ false →", "co orders one location only"),
 ("po-base", "→ mget (baseM es c) x y ≡ true", "→ mget (baseM es c) y x ≡ true", "base causality is not symmetric"),
 ("po-base", "poF es x y ≡ true →", "poF es y x ≡ true →", "the reverse of po is not in base"),
 ("fr-i", "→ mget (frM es c) r w ≡ true", "→ mget (frM es c) w r ≡ true", "fr goes from reads to writes"),
 ("fr-i", "mget (coM es c) s w ≡ true →", "mget (coM es c) w s ≡ true →", "w co-before the source is not fr"),
 ("co-anc", "→ mget (coM es c) (ancC es c x) (ancC es c y) ≡ true", "→ mget (coM es c) (ancC es c y) (ancC es c x) ≡ true", "co is not symmetric"),
 ("co-anc", "ancC es c y ≡ v →", "ancC es c y ≡ u →", "the anchors need not be co-ordered"),
 ("e-rf", "→ JC es c x y", "→ JC es c y x", "an rf edge does not go backwards"),
 ("e-rf", "mget (rfM es c) x y ≡ true → JC", "mget (rfM es c) y x ≡ true → JC", "reversed edge"),
 ("e-co", "→ JC es c x y", "→ JC es c y x", "a co edge does not go backwards"),
 ("e-co", "mget (coM es c) x y ≡ true → JC", "mget (coM es c) y x ≡ true → JC", "reversed edge"),
 ("e-fr", "→ JC es c x y", "→ JC es c y x", "an fr edge does not go backwards"),
 ("e-fr", "mget (frM es c) x y ≡ true → JC", "mget (frM es c) y x ≡ true → JC", "reversed edge"),
 ("case-ww", "→ JC es c x y", "→ JC es c y x", "po-loc W->W goes forward in co"),
 ("case-ww", "AxCoherence (rfM es c) (baseM es c) (coM es c)", "AxCoherence (rfM es c) (baseM es c) (frM es c)", "without Coherence (as in verify/mutants/w01) a W->W po-loc edge may go backwards in co"),
 ("case-wr", "→ JC es c x y", "→ JC es c y x", "po-loc W->R goes forward"),
 ("case-wr", "AxCausalityFr (rfM es c) (baseM es c) (frM es c)", "AxCausalityFr (rfM es c) (baseM es c) (coM es c)", "without irreflexive(causality;fr) the read may read a co-earlier write"),
 ("case-rw", "→ JC es c x y", "→ JC es c y x", "po-loc R->W goes forward"),
 ("case-rw", "AxCoherence (rfM es c) (baseM es c) (coM es c)", "AxCoherence (rfM es c) (baseM es c) (frM es c)", "without Coherence the write may be co-before the read's source"),
 ("case-rr", "→ JC es c x y", "→ JC es c y x", "po-loc R->R goes forward"),
 ("case-rr", "AxCausalityFr (rfM es c) (baseM es c) (frM es c)", "AxCausalityFr (rfM es c) (baseM es c) (coM es c)", "without irreflexive(causality;fr) the second read may read a co-earlier write (CoRR)"),
 ("e-poloc", "→ JC es c x y", "→ JC es c y x", "po-loc goes forward"),
 ("e-poloc", "AxCoherence (rfM es c) (baseM es c) (coM es c)", "AxCoherence (rfM es c) (baseM es c) (frM es c)", "without Coherence po-loc W->W may go backwards"),
 ("edge", "→ JC es c x y", "→ JC es c y x", "edges go forward"),
 ("edge", "AxCoherence (rfM es c) (baseM es c) (coM es c)", "AxCoherence (rfM es c) (baseM es c) (frM es c)", "without Coherence po-loc W->W may go backwards"),
 ("scpl-subsumed", "AxCoherence (rfM es c) (baseM es c) (coM es c)", "AxCoherence (rfM es c) (baseM es c) (frM es c)", "Coherence replaced by a duplicate of Causality-fr (verify/mutants/w01's edit): st x=1; st x=2 with x final 1 violates SC per location only"),
 ("scpl-subsumed", "→ AxScPerLoc (scplM es c)", "→ AxScPerLoc (baseM es c)", "base causality can be cyclic (F.sc; F.sc with S against po) while the other axioms hold"),
 ("drop-scpl-allowed", "AllowedSel (dropSel 0) p o k → Allowed (mkT p o) k", "AllowedSel (dropSel 3) p o k → Allowed (mkT p o) k", "dropping Coherence does change verdicts (S+rel+acq)"),
 ("drop-scpl-allowed", "→ Allowed (mkT p o) k", "→ Allowed (mkT p o) (suc k)", "wrong code"),
 ("drop-scpl-verdict", "verdictSel (dropSel 0) p o k ≡ verdict (mkT p o) k", "verdictSel (dropSel 3) p o k ≡ verdict (mkT p o) k", "dropping Coherence does change verdicts (S+rel+acq)"),
 ("drop-scpl-verdict", "≡ verdict (mkT p o) k", "≡ verdict (mkT p o) (suc k)", "wrong code"),
]
for thm, old, new, why in S:
    m("SS", thm, old, new, why)

def sig_index(lines, name):
    pat = re.compile(r"^(?:abbrev )?(?:pub )?" + re.escape(name) + r" :")
    idx = [i for i, l in enumerate(lines) if pat.match(l)]
    assert len(idx) == 1, (name, idx)
    return idx[0]

def block(lines, i, name):
    j = i + 1
    while j < len(lines) and (lines[j].startswith(name + " ") or lines[j].startswith(" ")):
        j += 1
    return lines[i:j]

def header(text):
    out = []
    started = False
    for l in text.splitlines():
        if l.startswith("from "):
            started = True
            out.append(l)
        elif started and l.startswith("    ") and out:
            out.append(l)
        elif started:
            break
    return out

def pub_names(text):
    return [mm.group(1) for mm in re.finditer(r"^(?:abbrev )?pub (?:record )?([^\s:]+) :", text, re.M)]

def main():
    dry = "--dry" in sys.argv
    if os.path.exists(OUT + "/check") and not dry:
        sys.exit("check/ exists; refusing to overwrite (nothing may be deleted)")
    ac_lines = AC.splitlines()
    ss_lines = SS.splitlines()
    ac_head = header(AC)
    ac_pub = pub_names(AC)
    ss_head = header(SS)
    ss_pub = pub_names(SS)
    thms = {}
    rows = []
    for k, mu in enumerate(M, 1):
        mid = "m%03d" % k
        lines = ac_lines if mu["module"] == "AC" else ss_lines
        i = sig_index(lines, mu["theorem"])
        sig = lines[i]
        assert sig.count(mu["old"]) == 1, (mid, mu["theorem"], mu["old"])
        new_sig = sig.replace(mu["old"], mu["new"])
        assert new_sig != sig
        extra = ["from gpumodel.GpuMemoryModel use " + mu["imports"]] if mu["imports"] else []
        head, pubs, modname = (ac_head, ac_pub, "AxiomCoverage") if mu["module"] == "AC" else (ss_head, ss_pub, "ScplSubsumed")
        names = [n for n in pubs if n != mu["theorem"]]
        body = block(lines, i, mu["theorem"])
        text = "\n".join(["-- %s: statement mutant of %s.%s (%s)" % (mid, modname, mu["theorem"], mu["why"])] + head + extra +
                         ["from gpumodel.%s use " % modname + ", ".join(names), "", new_sig] + body[1:]) + "\n"
        d = OUT + "/" + mid
        if not dry:
            os.makedirs(d)
            open(d + "/mutant.antt", "w", encoding="utf-8").write(text)
        rec = dict(id=mid, module={"AC": "AxiomCoverage", "SS": "ScplSubsumed"}[mu["module"]], theorem=mu["theorem"],
                   original_statement=sig, mutated_statement=new_sig, edit=dict(old=mu["old"], new=mu["new"]),
                   why_wrong=mu["why"], file=mid + "/mutant.antt", check_module="M%03d" % k)
        if not dry:
            json.dump(rec, open(d + "/mutation.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        rows.append(rec)
        thms.setdefault((rec["module"], mu["theorem"]), 0)
        thms[(rec["module"], mu["theorem"])] += 1
    # every theorem of both modules has at least two mutants
    def theorem_names(text):
        out = []
        for l in text.splitlines():
            mm = re.match(r"^(?:pub )?([A-Za-z][\w\-]*) : ", l)
            if mm and not l.startswith("abbrev") and not l.startswith("pub record"):
                out.append(mm.group(1))
        return out
    missing = [("AxiomCoverage", n) for n in theorem_names(AC) if thms.get(("AxiomCoverage", n), 0) < 2]
    missing += [("ScplSubsumed", n) for n in theorem_names(SS) if thms.get(("ScplSubsumed", n), 0) < 2]
    if dry:
        print("DRY: mutants", len(rows), "theorems", len(thms), "missing", missing)
        return
    c = OUT + "/check"
    os.makedirs(c + "/src")
    open(c + "/antt-project.json", "w").write(open(H + "/axiom-coverage/antt-project.json").read())
    for f in ("GpuMemoryModel.antt", "AxiomCoverage.antt", "ScplSubsumed.antt"):
        os.link(SRC + "/" + f, c + "/src/" + f)
    for r in rows:
        os.link(OUT + "/" + r["file"], c + "/src/" + r["check_module"] + ".antt")
    open(c + "/src/Lib.antt", "w").write("pub mod GpuMemoryModel\npub mod AxiomCoverage\npub mod ScplSubsumed\n" + "".join("pub mod %s\n" % r["check_module"] for r in rows))
    json.dump(dict(agent="cc-opus55-gpu-mm-f6", total=len(rows), theorems=len(thms), missing_two=missing, mutants=rows),
              open(OUT + "/mutants_plan.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("mutants", len(rows), "theorems", len(thms), "missing", missing)

if __name__ == "__main__":
    main()
