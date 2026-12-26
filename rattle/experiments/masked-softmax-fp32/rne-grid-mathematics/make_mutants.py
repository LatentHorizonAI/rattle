from pathlib import Path
d=Path(__file__).parent; s=(d/'Rne.antt').read_text()
changes={
 'tie-down':('tie q = q + q % 2','tie q = q'),
 'wrong-low':('inl low ↦ q','inl low ↦ suc q'),
 'quarter-ulp':('(2 * diff (scaled q r d) (z * d) ≤ d)','(4 * diff (scaled q r d) (z * d) ≤ d)'),
 'sign-field':('Header sign exp frac = sign * 2147483648','Header sign exp frac = sign * 1073741824'),
 'overflow-carry':('exp ≡ 254 → ¬ (suc exp < 255)','exp ≡ 253 → ¬ (suc exp < 255)'),
}
for n,(a,b) in changes.items():
 assert s.count(a)==1,n
 (d/f'mutant-{n}.antt').write_text(s.replace(a,b))
