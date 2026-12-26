import pathlib,sys
d=pathlib.Path(sys.argv[1]);s=(d/'OddCancellation.antt').read_text()
mutants={
'zero-count-positive':('count_steps (suc f) (suc n) = suc (count_steps f (half (suc n)))','count_steps (suc f) (suc n) = count_steps f (half (suc n))'),
'wrong-projection-cost':('projection_terms (suc m) side = suc (idx m side) + projection_terms m side','projection_terms (suc m) side = idx m side + projection_terms m side'),
'underestimate-cap':('per_step_cap m = m * suc m + m * m','per_step_cap m = m * m'),
'wrong-term-count':('(signed_term (at p (suc k) *q at q j) side +q rest.0,suc rest.1)','(signed_term (at p (suc k) *q at q j) side +q rest.0,rest.1)'),
}
for n,(a,b) in mutants.items():
 assert s.count(a)==1
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'OddCancellation.antt').write_text(s.replace(a,b))
