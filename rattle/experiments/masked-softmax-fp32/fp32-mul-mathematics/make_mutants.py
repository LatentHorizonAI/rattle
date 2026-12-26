from pathlib import Path
d=Path(__file__).parent;s=(d/'Rne.antt').read_text()
m={
 'ties-down':('tie q = q + q % 2','tie q = q'),
 'normal-grid':('normal_grid_units E l = pow2 (E + l - 25)','normal_grid_units E l = pow2 (E + l - 24)'),
 'subnormal-grid':('subnormal_grid_units = pow2 149','subnormal_grid_units = pow2 148'),
 'early-zero':('p < 281474976710656 → 48 < sh → round_pow2 p sh','p < 281474976710656 → 47 < sh → round_pow2 p sh'),
 'normal-carry':('inl eq ↦ Header s (suc be) zero | inr bad','inl eq ↦ Header s be zero | inr bad'),
}
for n,(a,b) in m.items():
 assert s.count(a)==1,n
 (d/f'mutant-{n}.antt').write_text(s.replace(a,b))
a=s.index('abbrev pub finite_mul_model :');b=s.index('pub finite_mul_no_sentinel :',a)
x=s[a:b];assert x.count('Header (mul_sign a b) zero zero')==2
(d/'mutant-signed-zero.antt').write_text(s[:a]+x.replace('Header (mul_sign a b) zero zero','Header zero zero zero')+s[b:])
