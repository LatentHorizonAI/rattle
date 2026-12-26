from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["omit-coordinate-tail","(weighted_err xs)\ncoord_mean_error","(𝟘)\ncoord_mean_error"],["omit-sharp-center","(E * C + q * D)\nsharp_vjp_ideal","(q * D)\nsharp_vjp_ideal"],["omit-complement-mass","((𝟙 + neg p) * d + p * O)\n\npub complement_probability","((𝟙 + neg p) * d)\n\npub complement_probability"],["omit-dot-rounding","(E * C + q * ((tree_radius t + dot_radius ds) + weighted_err xs)))\nsharp_final","(E * C + q * weighted_err xs))\nsharp_final"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

