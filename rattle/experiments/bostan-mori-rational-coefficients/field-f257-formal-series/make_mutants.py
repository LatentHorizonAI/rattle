from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Field.antt').read_text()
mutants=[["wrong-odd-projection","prod F D (idx n 1) ≡ prod (project F 1) (project D zero) n\ndecimate_odd","prod F D (idx n 1) ≡ prod (project F zero) (project D zero) n\ndecimate_odd"],["missing-alternating-sign","signed_term x false = negC x","signed_term x false = x"],["wrong-residual-sign","let v = (N (suc n) +f negC (prod F (shift D) n)) *f invC (D zero) in","let v = (N (suc n) +f prod F (shift D) n) *f invC (D zero) in"],["zero-denominator-unit","pub denominator_unit : (q : List F257) → ¬ (at q zero ≡ fzero) →","pub denominator_unit : (q : List F257) → Unit {0} →"],["wrong-inverse","invC (suc a,h) =\n    let (i,li,hi,eq) = canonical_inverse (suc a) grind_qf h in (i,hi)","invC (suc a,h) = (suc a,h)"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Field.antt').write_text(s.replace(a,b,1))

