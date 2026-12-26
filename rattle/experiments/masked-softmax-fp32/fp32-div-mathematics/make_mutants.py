from pathlib import Path
d=Path(__file__).parent;s=(d/'Rne.antt').read_text()
changes={
 'ties-down':('tie q = q + q % 2','tie q = q'),
 'wrong-rb-bias':('native_t rb ea eb = rb + ea + 254 - eb','native_t rb ea eb = rb + ea + 253 - eb'),
 'premature-t128-zero':('inl eq ↦ round_div n (2 * d) | inr hi ↦ round_div (n * pow2 (t - 129)) d','inl eq ↦ zero | inr hi ↦ round_div (n * pow2 (t - 129)) d'),
 'wrong-normalization-scale':('n * B * pow2 rb ≡ A * d * pow2 24','n * B * pow2 rb ≡ A * d * pow2 23'),
 'wrong-normal-grid':('pow2 (t - 129) ≡ 8388608 * pow2 (t - 152)','pow2 (t - 130) ≡ 8388608 * pow2 (t - 152)'),
 'omit-rounding-error':('Bound (y +q neg (a *q native.Rat.inv b)) (delta +q a *q eps)','Bound (y +q neg (a *q native.Rat.inv b)) (a *q eps)')
}
for n,(a,b) in changes.items():
 assert s.count(a)==1,n
 (d/f'mutant-{n}.antt').write_text(s.replace(a,b))
a=s.index('abbrev pub finite_div_model :');b=s.index('-- Separate conditional approximate-reciprocal path.',a)
x=s[a:b];assert x.count('inl eq ↦ 4294967296')==1
(d/'mutant-allow-zero-den.antt').write_text(s[:a]+x.replace('inl eq ↦ 4294967296','inl eq ↦ zero')+s[b:])
