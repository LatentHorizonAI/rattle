from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["semantic-upper-denominator","(ratio_weight l U ≤ ratio_weight w o) × (ratio_weight w o ≤ ratio_weight u L)\ncomplement_probability_interval","(ratio_weight l U ≤ ratio_weight w o) × (ratio_weight w o ≤ ratio_weight u U)\ncomplement_probability_interval"],["missing-positive-anchor","𝟘 < l + L →\n    (ratio_weight l U ≤ ratio_weight w o)","𝟘 ≤ l + L →\n    (ratio_weight l U ≤ ratio_weight w o)"],["floor-upper-ratio","w * nat Q48 ≡ nat a → T * nat Q48 ≡ nat d → Covers (a *n Q48) d c →","w * nat Q48 ≡ nat a → T * nat Q48 ≡ nat d → Floors (a *n Q48) d c →"],["negative-signed-upper","signed_hi l u g = elim (≤_dec 𝟘 g) [ inl h ↦ g * u | inr h ↦ g * l ]","signed_hi l u g = elim (≤_dec 𝟘 g) [ inl h ↦ g * u | inr h ↦ g * u ]"],["wrong-center-endpoint","(g + neg U ≤ g + neg m) × (g + neg m ≤ g + neg L)\ncenter_interval","(g + neg L ≤ g + neg m) × (g + neg m ≤ g + neg L)\ncenter_interval"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

