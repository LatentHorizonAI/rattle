from pathlib import Path
d=Path(__file__).parent;s=(d/'Rne.antt').read_text()
changes={
 'gap25':('B + 26 ≤ A → q < 16777216','B + 25 ≤ A → q < 16777216'),
 'full-predecessor-gap':('add_units e q + pow2 (A - 2) ≤ 8388608 * pow2 (A - 1)','add_units e q + pow2 (A - 1) ≤ 8388608 * pow2 (A - 1)'),
 'wrong-normal-grid':('aligned_normal_grid E l = pow2 (E + l - 24)','aligned_normal_grid E l = pow2 (E + l - 23)'),
 'wrong-sub-direction':('inl low ↦ y - x','inl low ↦ x - y'),
 'wrong-cancel-sign':('inl eq ↦ zero | inr high ↦ sa','inl eq ↦ 1 | inr high ↦ sa'),
 'wrong-d24-tie':('pub d24_odd_tie : round_grid 8388609 8388608 16777216 ≡ 8388610','pub d24_odd_tie : round_grid 8388609 8388608 16777216 ≡ 8388609')
}
for n,(a,b) in changes.items():
 assert s.count(a)==1,n
 (d/f'mutant-{n}.antt').write_text(s.replace(a,b))
