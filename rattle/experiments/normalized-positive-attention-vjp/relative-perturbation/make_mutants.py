import pathlib,sys
d=pathlib.Path(sys.argv[1]);s=(d/'Attention.antt').read_text()
m={
'wrong-common-scale':('normalize (scale k (x ∷ xs)) ≡ normalize (x ∷ xs)','normalize (scale k (x ∷ xs)) ≡ scale k (normalize (x ∷ xs))'),
'zero-probability-radius':('probability_radius a b w S = inv (a * S) * (b * w) + neg (inv (b * S) * (a * w))','probability_radius a b w S = 𝟘'),
'zero-mean-error':('Bound (mean_q xs + neg (mean_p xs)) (G * error_mass xs)\nmean_error_bound','Bound (mean_q xs + neg (mean_p xs)) 𝟘\nmean_error_bound'),
'omitted-mean-vjp-term':('Bound (q * (g + neg n) + neg (p * (g + neg m))) (E * (G + G) + q * D)\nvjp_component_budget','Bound (q * (g + neg n) + neg (p * (g + neg m))) (E * (G + G))\nvjp_component_budget'),
}
for n,(a,b) in m.items():
 assert s.count(a)==1,(n,s.count(a))
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Attention.antt').write_text(s.replace(a,b))
