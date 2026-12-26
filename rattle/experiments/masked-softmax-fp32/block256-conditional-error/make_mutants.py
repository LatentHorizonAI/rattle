from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["omit-rcp-budget","(em + v * er + abs_probability_radius w S T d D)","(em + 𝟘 + abs_probability_radius w S T d D)"],["omit-mass-tree","(tree_radius t + abs_delta xs)\nrounded_mass","(abs_delta xs)\nrounded_mass"],["omit-dot-products","(tree_radius t + dot_radius xs)\ndot_tree_budget","(tree_radius t)\ndot_tree_budget"],["omit-center-error","((em + q * es) + (E * (G + G) + q * D))","(em + (E * (G + G) + q * D))"],["omit-constant-error","((da + ds * K) + ek * A)\nscale_constant_error","(da + ds * K)\nscale_constant_error"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

