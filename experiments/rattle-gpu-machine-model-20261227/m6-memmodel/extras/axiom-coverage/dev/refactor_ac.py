import re, sys
p='AxiomCoverage.antt'
s=open(p,encoding='utf-8').read()
s=s.replace('clo, clo-sound, closedB, clo-complete, tc-range, Ev, rlx, acq, rel, fsc, LD, ST, FN, oreg, ofin, Test, mkT,',
            'clo, clo-sound, closedB, clo-complete, tc-range, Ev, Ins, Obs, rlx, acq, rel, far, fsc, LD, ST, FN, oreg, ofin, Test, mkT,')
old_start=s.index('-- the allowed codes and the verdict of a test under the kept axioms')
old_end=s.index('-- the verdict of code k with each single axiom dropped')
new_mid=open('../dev/mid.txt',encoding='utf-8').read()
s=s[:old_start]+new_mid+s[old_end:]
s=s.replace('''abbrev pub dropProfile : Test → ℕ → List Bool
dropProfile t k = [ verdictSel (dropSel 0) t k, verdictSel (dropSel 1) t k, verdictSel (dropSel 2) t k, verdictSel (dropSel 3) t k, verdictSel (dropSel 4) t k ]

abbrev pub onlyProfile : Test → ℕ → List Bool
onlyProfile t k = [ verdictSel (onlySel 0) t k, verdictSel (onlySel 1) t k, verdictSel (onlySel 2) t k, verdictSel (onlySel 3) t k, verdictSel (onlySel 4) t k ]''',
'''abbrev pub dropProfile : List (List Ins) → List Obs → ℕ → List Bool
dropProfile p o k = [ verdictSel (dropSel 0) p o k, verdictSel (dropSel 1) p o k, verdictSel (dropSel 2) p o k, verdictSel (dropSel 3) p o k, verdictSel (dropSel 4) p o k ]

abbrev pub onlyProfile : List (List Ins) → List Obs → ℕ → List Bool
onlyProfile p o k = [ verdictSel (onlySel 0) p o k, verdictSel (onlySel 1) p o k, verdictSel (onlySel 2) p o k, verdictSel (onlySel 3) p o k, verdictSel (onlySel 4) p o k ]''')
tests = [('tSra','pSra','oSra','[ [ ST rlx 0 2, ST rel 1 1 ], [ LD acq 1, ST rlx 0 1 ] ]','[ oreg 2 0 1, ofin 0 2 ]'),
         ('tW2fsc','pW2fsc','oW2fsc','[ [ ST rlx 0 1, FN fsc, ST rlx 1 2 ], [ ST rlx 1 1, FN fsc, ST rlx 0 2 ] ]','[ ofin 0 1, ofin 1 1 ]'),
         ('tRfsc','pRfsc','oRfsc','[ [ ST rlx 0 1, FN fsc, ST rlx 1 1 ], [ ST rlx 1 2, FN fsc, LD rlx 0 ] ]','[ ofin 1 2, oreg 2 2 0 ]')]
for t,pp,oo,prog,obs in tests:
    old='abbrev pub %s : Test\n%s = mkT %s %s' % (t,t,prog,obs)
    assert old in s, t
    s=s.replace(old,'abbrev pub %s : List (List Ins)\n%s = %s\n\nabbrev pub %s : List Obs\n%s = %s\n\nabbrev pub %s : Test\n%s = mkT %s %s' % (pp,pp,prog,oo,oo,obs,t,t,pp,oo))
    for f in ('dropProfile','onlyProfile'):
        s=s.replace('%s %s '%(f,t),'%s %s %s '%(f,pp,oo))
    for d in ('dropSel 3','onlySel 3','dropSel 1'):
        for g in ('AllowedSel','verdictSel-sound','verdictSel-complete','verdictSel'):
            s=s.replace('%s (%s) %s '%(g,d,t),'%s (%s) %s %s '%(g,d,pp,oo))
i=s.index('------------------------------------------------------------------------------------------------\n-- 3. The catalogue')
s=s[:i]+open('../dev/sec3.txt',encoding='utf-8').read()
bad=[l for l in s.splitlines() if '.prog' in l and not l.lstrip().startswith('--')]
assert not bad, bad[:3]
bad2=[l for l in s.splitlines() if re.search(r'(Profile|AllowedSel \(|verdictSel \(|verdictSel-sound \(|verdictSel-complete \() [^\n]*\b(tSra|tW2fsc|tRfsc)\b', l)]
assert not bad2, bad2[:3]
open(p,'w',encoding='utf-8').write(s)
print('ok')
