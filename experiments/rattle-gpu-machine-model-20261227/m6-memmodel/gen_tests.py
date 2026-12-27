#!/usr/bin/env python3
"""Generates section 6 of GpuMemoryModel.antt (the catalogue tests and their per-test theorems).
Test programs are transcribed by hand below from shared/litmus_catalogue.json; the allowed sets
are the statements to be checked by AnTT (they were cross-checked against herd_ref.py)."""
import sys
# id, antt name, theorem prefix, program, observables, weak code, expected allowed?, allowed set
T = [
 (1, "tMP", "mp", "[ [ ST rlx 0 1, ST rlx 1 1 ], [ LD rlx 1, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 2 1 1 ]", 1, True, [0,1,2,3]),
 (2, "tMPra", "mp-rel-acq", "[ [ ST rlx 0 1, ST rel 1 1 ], [ LD acq 1, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 2 1 1 ]", 1, False, [0,2,3]),
 (3, "tMPfar", "mp-far", "[ [ ST rlx 0 1, FN far, ST rlx 1 1 ], [ LD rlx 1, FN far, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 2 2 1 ]", 1, False, [0,2,3]),
 (4, "tMPfsc", "mp-fsc", "[ [ ST rlx 0 1, FN fsc, ST rlx 1 1 ], [ LD rlx 1, FN fsc, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 2 2 1 ]", 1, False, [0,2,3]),
 (5, "tSB", "sb", "[ [ ST rlx 0 1, LD rlx 1 ], [ ST rlx 1 1, LD rlx 0 ] ]", "[ oreg 1 1 1, oreg 2 1 1 ]", 0, True, [0,1,2,3]),
 (6, "tSBfsc", "sb-fsc", "[ [ ST rlx 0 1, FN fsc, LD rlx 1 ], [ ST rlx 1 1, FN fsc, LD rlx 0 ] ]", "[ oreg 1 2 1, oreg 2 2 1 ]", 0, False, [1,2,3]),
 (7, "tSBfar", "sb-far", "[ [ ST rlx 0 1, FN far, LD rlx 1 ], [ ST rlx 1 1, FN far, LD rlx 0 ] ]", "[ oreg 1 2 1, oreg 2 2 1 ]", 0, True, [0,1,2,3]),
 (8, "tLB", "lb", "[ [ LD rlx 0, ST rlx 1 1 ], [ LD rlx 1, ST rlx 0 1 ] ]", "[ oreg 1 0 1, oreg 2 0 1 ]", 3, True, [0,1,2,3]),
 (9, "tLBar", "lb-acq-rel", "[ [ LD acq 0, ST rel 1 1 ], [ LD acq 1, ST rel 0 1 ] ]", "[ oreg 1 0 1, oreg 2 0 1 ]", 3, False, [0,1,2]),
 (10, "tCoRR", "corr", "[ [ ST rlx 0 1 ], [ LD rlx 0, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 2 1 1 ]", 1, False, [0,2,3]),
 (11, "t2p2W", "w2p2", "[ [ ST rlx 0 1, ST rlx 1 2 ], [ ST rlx 1 1, ST rlx 0 2 ] ]", "[ ofin 0 1, ofin 1 1 ]", 3, True, [0,1,2,3]),
 (12, "tIRIW", "iriw", "[ [ ST rlx 0 1 ], [ ST rlx 1 1 ], [ LD rlx 0, LD rlx 1 ], [ LD rlx 1, LD rlx 0 ] ]", "[ oreg 3 0 1, oreg 3 1 1, oreg 4 0 1, oreg 4 1 1 ]", 5, True, list(range(16))),
 (13, "tIRIWfsc", "iriw-fsc", "[ [ ST rlx 0 1 ], [ ST rlx 1 1 ], [ LD rlx 0, FN fsc, LD rlx 1 ], [ LD rlx 1, FN fsc, LD rlx 0 ] ]", "[ oreg 3 0 1, oreg 3 2 1, oreg 4 0 1, oreg 4 2 1 ]", 5, False, [k for k in range(16) if k != 5]),
 (14, "tWRCra", "wrc-rel-acq", "[ [ ST rlx 0 1 ], [ LD rlx 0, ST rel 1 1 ], [ LD acq 1, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 3 0 1, oreg 3 1 1 ]", 3, False, [0,1,2,4,5,6,7]),
 (15, "tWRC", "wrc", "[ [ ST rlx 0 1 ], [ LD rlx 0, ST rlx 1 1 ], [ LD rlx 1, LD rlx 0 ] ]", "[ oreg 2 0 1, oreg 3 0 1, oreg 3 1 1 ]", 3, True, list(range(8))),
]
SC = {1:[0,2,3],2:[0,2,3],3:[0,2,3],4:[0,2,3],5:[1,2,3],6:[1,2,3],7:[1,2,3],8:[0,1,2],9:[0,1,2],10:[0,2,3],
      11:[0,1,2],12:[k for k in range(16) if k != 5],13:[k for k in range(16) if k != 5],14:[0,1,2,4,5,6,7],15:[0,1,2,4,5,6,7]}
NCAND = {1:4,2:4,3:4,4:8,5:4,6:8,7:4,8:4,9:4,10:4,11:4,12:16,13:32,14:8,15:8}
# all accesses acquire/release: allowed == SC except these tests, where this code stays allowed
RA_EXTRA = {5:0, 7:0, 11:3, 12:5}
NAMES = {1:"MP",2:"MP+rel+acq",3:"MP+F.ar",4:"MP+F.sc",5:"SB",6:"SB+F.sc",7:"SB+F.ar",8:"LB",9:"LB+acq+rel",
         10:"CoRR",11:"2+2W",12:"IRIW",13:"IRIW+F.sc",14:"WRC+rel+acq",15:"WRC"}

def lst(xs):
    return "[ " + ", ".join(str(x) for x in xs) + " ]"

def nobs(o):
    return o.count("oreg") + o.count("ofin")

out = []
w = out.append
w("""
------------------------------------------------------------------------------------------------
-- 6. The litmus catalogue (shared/litmus_catalogue.json), verdicts, SC outcomes, export table
------------------------------------------------------------------------------------------------
-- Locations: x = 0, y = 1. Thread t of the catalogue (0-based) has thread id t + 1 here.

abbrev pub mkT : List (List Ins) → List Obs → Test
mkT p o = record { prog = p; obs = o }

abbrev pub nObs : List Obs → ℕ
nObs [] = 0
nObs (o ∷ os) = suc (nObs os)

-- Sequential consistency, operationally: every interleaving of the threads on one memory.
abbrev pub idxRange : ℕ → ℕ → List ℕ
idxRange s zero = []
idxRange s (suc k) = s ∷ idxRange (suc s) k

abbrev pub lenI : List Ins → ℕ
lenI [] = 0
lenI (i ∷ is) = suc (lenI is)

abbrev pub thrIdx : List (List Ins) → ℕ → List (List ℕ)
thrIdx [] s = []
thrIdx (th ∷ ths) s = idxRange s (lenI th) ∷ thrIdx ths (s + lenI th)

abbrev pub mapC : ((ℕ × List (List ℕ)) → (ℕ × List (List ℕ))) → List (ℕ × List (List ℕ)) → List (ℕ × List (List ℕ))
mapC g [] = []
mapC g (p ∷ ps) = g p ∷ mapC g ps

-- every way to take the next instruction of one thread: (event, remaining threads)
abbrev pub choices : List (List ℕ) → List (ℕ × List (List ℕ))
choices [] = []
choices ([] ∷ ts) = mapC (λ p. (p.0, [] ∷ p.1)) (choices ts)
choices ((e ∷ es) ∷ ts) = (e, es ∷ ts) ∷ mapC (λ p. (p.0, (e ∷ es) ∷ p.1)) (choices ts)

abbrev pub stepMem : List Ev → ℕ → (ℕ → ℕ) → ℕ → ℕ
stepMem es e mem l = cond (isW es e && eqb l (ev es e).loc) (ev es e).val (mem l)

abbrev pub stepReg : List Ev → ℕ → (ℕ → ℕ) → (ℕ → ℕ) → ℕ → ℕ
stepReg es e mem regs i = cond (isR es e && eqb i e) (mem (ev es e).loc) (regs i)

abbrev pub scHit : List Ev → (ℕ → ℕ) → (ℕ → ℕ) → Obs → Bool
scHit es mem regs (oreg t p v) = eqb (regs (idxOf es t p (nE es))) v
scHit es mem regs (ofin l v) = eqb (mem l) v

abbrev pub scCode : List Ev → (ℕ → ℕ) → (ℕ → ℕ) → List Obs → ℕ → ℕ
scCode es mem regs [] w = 0
scCode es mem regs (o ∷ os) w = cond (scHit es mem regs o) w 0 + scCode es mem regs os (2 * w)

abbrev pub flatC : ((ℕ × List (List ℕ)) → List ℕ) → List (ℕ × List (List ℕ)) → List ℕ
flatC g [] = []
flatC g (p ∷ ps) = g p ++ flatC g ps

abbrev pub isNil : List (ℕ × List (List ℕ)) → Bool
isNil [] = true
isNil (p ∷ ps) = false

abbrev pub scRun : List Ev → List Obs → ℕ → List (List ℕ) → (ℕ → ℕ) → (ℕ → ℕ) → List ℕ
scRun es os zero ts mem regs = scCode es mem regs os 1 ∷ []
scRun es os (suc f) ts mem regs = cond (isNil (choices ts)) (scCode es mem regs os 1 ∷ []) (flatC (λ p. scRun es os f p.1 (stepMem es p.0 mem) (stepReg es p.0 mem regs)) (choices ts))

-- the outcome codes of all interleavings (sequentially consistent outcomes)
abbrev pub scCodes : Test → List ℕ
scCodes t = scRun (evsOf t.prog) t.obs (nE (evsOf t.prog)) (thrIdx t.prog 2) (λ l. 0) (λ i. 0)

abbrev pub codesMatch : List ℕ → List ℕ → ℕ → Bool
codesMatch l s m = allb m (λ k. bEq (memN k l) (memN k s))

pub codesMatch-e : (l s : List ℕ) (m : ℕ) → codesMatch l s m ≡ true → (k : ℕ) → k < m → memN k l ≡ memN k s
codesMatch-e l s m h k lk = bEq-e (memN k l) (memN k s) (allb-e m (λ j. bEq (memN j l) (memN j s)) h k lk)

abbrev pub allBelowIn : List ℕ → List ℕ → ℕ → Bool
allBelowIn [] s m = true
allBelowIn (x ∷ xs) s m = (ltb x m && memN x s) && allBelowIn xs s m

pub abi-hit : (s : List ℕ) (m x k : ℕ) → x ≡ k → (ltb x m && memN x s) ≡ true → (k < m) × (memN k s ≡ true)
abi-hit s m x k p e = subst (λ z. (z < m) × (memN z s ≡ true)) p ((ltb-eq-true_iff x m).0 (and-l (ltb x m) (memN x s) e), and-r (ltb x m) (memN x s) e)

pub allBelowIn-e : (xs s : List ℕ) (m k : ℕ) → allBelowIn xs s m ≡ true → memN k xs ≡ true → (k < m) × (memN k s ≡ true)
allBelowIn-e [] s m k h e = absurd (false≢true e)
allBelowIn-e (x ∷ xs) s m k h e = elim (or-e (eqb x k) (memN k xs) e) [ inl q ↦ abi-hit s m x k ((eqb-eq-true_iff x k).0 q) (and-l (ltb x m && memN x s) (allBelowIn xs s m) h) | inr q ↦ allBelowIn-e xs s m k (and-r (ltb x m && memN x s) (allBelowIn xs s m) h) q ]

-- every SC outcome is allowed, from the computed facts of one test
pub sc-gen : (T : Test) (s : List ℕ) (m : ℕ) → closedAll T ≡ true → ((k : ℕ) → k < m → verdict T k ≡ memN k s) → allBelowIn (scCodes T) s m ≡ true → (k : ℕ) → memN k (scCodes T) ≡ true → Allowed T k
sc-gen T s m hc hv hs k h = verdict-sound T k hc (hv k (allBelowIn-e (scCodes T) s m k hs h).0 ∙ (allBelowIn-e (scCodes T) s m k hs h).1)

-- The export table: 1 allowed, 0 forbidden, 2 unknown test id or code out of range.
""")
mask = {i: sum(1 << k for k in s) for (i, _, _, _, _, _, _, s) in T}
count = {i: 1 << nobs(o) for (i, _, _, _, o, _, _, _) in T}
weak = {i: wc for (i, _, _, _, _, wc, _, _) in T}
def ladder(d, default):
    s = str(default)
    for i in sorted(d, reverse=True):
        s = "cond (eqb t %d) %d (%s)" % (i, d[i], s)
    return s
w("-- bit k of tmask t is the verdict of code k of test t")
w("abbrev pub tmask : ℕ → ℕ")
w("tmask t = " + ladder(mask, 0))
w("")
w("-- 2^(number of observables), 0 for an unknown test id")
w("abbrev pub tcount : ℕ → ℕ")
w("tcount t = " + ladder(count, 0))
w("")
w("-- the catalogue's weak outcome code, 4294967295 for an unknown test id")
w("abbrev pub tweak : ℕ → ℕ")
w("tweak t = " + ladder(weak, 4294967295))
w("")
w("abbrev pub vtable : ℕ → ℕ → ℕ")
w("vtable t k = cond (ltb k (tcount t)) ((tmask t / 2 ^ k) % 2) 2")
w("""
pub row-gen : (i m : ℕ) (T : Test) (s : List ℕ) → allb m (λ j. eqb (vtable i j) (cond (memN j s) 1 0)) ≡ true → ((k : ℕ) → k < m → verdict T k ≡ memN k s) → (k : ℕ) → k < m → vtable i k ≡ cond (verdict T k) 1 0
row-gen i m T s hv hs k lk = (eqb-eq-true_iff (vtable i k) (cond (memN k s) 1 0)).0 (allb-e m (λ j. eqb (vtable i j) (cond (memN j s) 1 0)) hv k lk) ∙ ap (λ b. cond b 1 0) (sym (hs k lk))

pub one-ne-zero : ◌≡◌ {A = ℕ} 1 0 → ⊥
one-ne-zero e = absurd omega

pub zero-ne-one : ◌≡◌ {A = ℕ} 0 1 → ⊥
zero-ne-one e = absurd omega

-- what an entry of the table means, in terms of the axioms
pub meaning-gen : (i m : ℕ) (T : Test) → closedAll T ≡ true → ((k : ℕ) → k < m → vtable i k ≡ cond (verdict T k) 1 0) → (k : ℕ) → k < m → ((vtable i k ≡ 1) → Allowed T k) × ((vtable i k ≡ 0) → Allowed T k → ⊥)
meaning-gen i m T hc hr k lk = mg (verdict T k) refl
  where
    mg : (b : Bool) → verdict T k ≡ b → ((vtable i k ≡ 1) → Allowed T k) × ((vtable i k ≡ 0) → Allowed T k → ⊥)
    mg true e = (λ o. verdict-sound T k hc e, λ z a. one-ne-zero (sym (hr k lk ∙ ap (λ b. cond b 1 0) e) ∙ z))
    mg false e = (λ o. absurd (zero-ne-one (sym (hr k lk ∙ ap (λ b. cond b 1 0) e) ∙ o)), λ z a. false≢true (sym e ∙ verdict-complete T k a))
""")
for (i, nm, pre, prog, o, wc, allowed, s) in T:
    m = 1 << nobs(o)
    S = lst(s)
    w("-- test %d: %s; weak code %d, expected %s" % (i, NAMES[i], wc, "allowed" if allowed else "forbidden"))
    w("abbrev pub %s : Test" % nm)
    w("%s = mkT %s %s" % (nm, prog, o))
    w("")
    w("-- the computed allowed codes of %s are exactly %s (by evaluation)" % (NAMES[i], S))
    w("pub %s-codes : codesMatch (allowedL %s) %s %d ≡ true" % (pre, nm, S, m))
    w("%s-codes = refl" % pre)
    w("")
    w("pub %s-closed : closedAll %s ≡ true" % (pre, nm))
    w("%s-closed = refl" % pre)
    w("")
    w("pub %s-verdicts : (k : ℕ) → k < %d → verdict %s k ≡ memN k %s" % (pre, m, nm, S))
    w("%s-verdicts = codesMatch-e (allowedL %s) %s %d %s-codes" % (pre, nm, S, m, pre))
    w("")
    if allowed:
        w("pub %s-weak-verdict : verdict %s %d ≡ true" % (pre, nm, wc))
        w("%s-weak-verdict = %s-verdicts %d omega" % (pre, pre, wc))
        w("")
        w("pub %s-weak-allowed : Allowed %s %d" % (pre, nm, wc))
        w("%s-weak-allowed = verdict-sound %s %d %s-closed %s-weak-verdict" % (pre, nm, wc, pre, pre))
    else:
        w("pub %s-weak-verdict : verdict %s %d ≡ false" % (pre, nm, wc))
        w("%s-weak-verdict = %s-verdicts %d omega" % (pre, pre, wc))
        w("")
        w("pub %s-weak-forbidden : Allowed %s %d → ⊥" % (pre, nm, wc))
        w("%s-weak-forbidden a = false≢true (sym %s-weak-verdict ∙ verdict-complete %s %d a)" % (pre, pre, nm, wc))
    w("")
    w("pub %s-sc-codes : allBelowIn (scCodes %s) %s %d ≡ true" % (pre, nm, S, m))
    w("%s-sc-codes = refl" % pre)
    w("")
    w("-- every sequentially consistent outcome of %s is allowed" % NAMES[i])
    w("pub %s-sc-allowed : (k : ℕ) → memN k (scCodes %s) ≡ true → Allowed %s k" % (pre, nm, nm))
    w("%s-sc-allowed = sc-gen %s %s %d %s-closed %s-verdicts %s-sc-codes" % (pre, nm, S, m, pre, pre, pre))
    w("")
    w("pub %s-count : tcount %d ≡ 2 ^ nObs %s.obs" % (pre, i, nm))
    w("%s-count = refl" % pre)
    w("")
    w("pub %s-weak-code : tweak %d ≡ %d" % (pre, i, wc))
    w("%s-weak-code = refl" % pre)
    w("")
    SCS = lst(SC[i])
    w("-- the SC outcomes of %s (all interleavings) are exactly %s" % (NAMES[i], SCS))
    w("pub %s-sc-set : codesMatch (scCodes %s) %s %d ≡ true" % (pre, nm, SCS, m))
    w("%s-sc-set = refl" % pre)
    w("")
    w("-- every enumerated candidate of %s is well formed; %d of them are visited" % (NAMES[i], NCAND[i]))
    w("pub %s-sane : saneAll %s ≡ true" % (pre, nm))
    w("%s-sane = refl" % pre)
    w("")
    w("pub %s-candidates : nWF %s ≡ %d" % (pre, nm, NCAND[i]))
    w("%s-candidates = refl" % pre)
    w("")
    if i in RA_EXTRA:
        x = RA_EXTRA[i]
        w("-- with every load ld.acquire and every store st.release, %s still allows the non-SC code %d" % (NAMES[i], x))
        w("pub %s-ra-closed : closedAll (upRA %s) ≡ true" % (pre, nm))
        w("%s-ra-closed = refl" % pre)
        w("")
        w("pub %s-ra-not-sc : (verdict (upRA %s) %d ≡ true) × (memN %d (scCodes %s) ≡ false)" % (pre, nm, x, x, nm))
        w("%s-ra-not-sc = (refl, refl)" % pre)
        w("")
        w("pub %s-ra-allows-non-sc : Allowed (upRA %s) %d" % (pre, nm, x))
        w("%s-ra-allows-non-sc = verdict-sound (upRA %s) %d %s-ra-closed %s-ra-not-sc.0" % (pre, nm, x, pre, pre))
        w("")
    else:
        w("-- with every load ld.acquire and every store st.release, the allowed codes of %s are exactly the SC ones" % NAMES[i])
        w("pub %s-ra-is-sc : codesMatch (allowedL (upRA %s)) %s %d ≡ true" % (pre, nm, SCS, m))
        w("%s-ra-is-sc = refl" % pre)
        w("")
    w("-- row %d of the export table is the computed verdict of %s" % (i, NAMES[i]))
    w("pub %s-table : (k : ℕ) → k < %d → vtable %d k ≡ cond (verdict %s k) 1 0" % (pre, m, i, nm))
    w("%s-table = row-gen %d %d %s %s refl %s-verdicts" % (pre, i, m, nm, S, pre))
    w("")
    w("pub %s-table-meaning : (k : ℕ) → k < %d → ((vtable %d k ≡ 1) → Allowed %s k) × ((vtable %d k ≡ 0) → Allowed %s k → ⊥)" % (pre, m, i, nm, i, nm))
    w("%s-table-meaning = meaning-gen %d %d %s %s-closed %s-table" % (pre, i, m, nm, pre, pre))
    w("")

EXTRA = """
pub vt-zero : (c m k : ℕ) → c ≡ 0 → cond (ltb k c) m 2 ≡ 2
vt-zero c m k h = grind

-- every code of an unknown test id (tcount 0) gets 2
pub table-unknown : (t k : ℕ) → tcount t ≡ 0 → vtable t k ≡ 2
table-unknown t k h = vt-zero (tcount t) ((tmask t / 2 ^ k) % 2) k h

pub vt-out : (c m k : ℕ) → c ≤ k → cond (ltb k c) m 2 ≡ 2
vt-out c m k h = grind

-- a code at or above 2^(number of observables) gets 2
pub table-out-of-range : (t k : ℕ) → tcount t ≤ k → vtable t k ≡ 2
table-out-of-range t k h = vt-out (tcount t) ((tmask t / 2 ^ k) % 2) k h

-- test id 0 and every id above 15 are unknown
pub count-zero : tcount 0 ≡ 0
count-zero = refl

pub count-unknown : (t : ℕ) → 15 < t → tcount t ≡ 0
count-unknown t h = grind
"""
w(EXTRA)
names = [nm for (_, nm, _, _, _, _, _, _) in T]
pres = [pre for (_, _, pre, _, _, _, _, _) in T]
def sucs(i, inner="zero"):
    s = inner
    for _ in range(i):
        s = "(suc %s)" % s
    return s
lad = "tMP"
for i in range(15, 0, -1):
    lad = "cond (eqb t %d) %s (%s)" % (i, names[i-1], lad)
w("-- the test of each id of the export table (an unknown id maps to MP; its count is 0)")
w("abbrev pub testOf : ℕ → Test")
w("testOf t = " + lad)
w("")
w("pub lt-of-zero : (k c : ℕ) → k < c → c ≡ 0 → ⊥")
w("lt-of-zero k c h e = absurd omega")
w("")
w("-- Theorem: for every test id and every code in range, the export table is the computed verdict")
w("pub table-all : (t k : ℕ) → k < tcount t → vtable t k ≡ cond (verdict (testOf t) k) 1 0")
w("table-all zero k h = absurd (lt-of-zero k (tcount 0) h count-zero)")
for i in range(1, 16):
    w("table-all %s k h = %s-table k h" % (sucs(i), pres[i-1]))
w("table-all %s k h = absurd (lt-of-zero k (tcount %s) h (count-unknown %s omega))" % (sucs(16, "n"), sucs(16, "n"), sucs(16, "n")))
w("")
w("-- Theorem: what every in-range entry of the export table means, in terms of the axioms")
w("pub table-all-meaning : (t k : ℕ) → k < tcount t → ((vtable t k ≡ 1) → Allowed (testOf t) k) × ((vtable t k ≡ 0) → Allowed (testOf t) k → ⊥)")
w("table-all-meaning zero k h = absurd (lt-of-zero k (tcount 0) h count-zero)")
for i in range(1, 16):
    w("table-all-meaning %s k h = %s-table-meaning k h" % (sucs(i), pres[i-1]))
w("table-all-meaning %s k h = absurd (lt-of-zero k (tcount %s) h (count-unknown %s omega))" % (sucs(16, "n"), sucs(16, "n"), sucs(16, "n")))

sys.stdout.write("\n".join(out) + "\n")
