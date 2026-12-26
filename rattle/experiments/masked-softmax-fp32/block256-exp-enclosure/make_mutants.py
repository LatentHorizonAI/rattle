from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["omit-tail","finite_tail x t k n ≤ t + t\nfinite_tail_bound","finite_tail x t k n ≤ t\nfinite_tail_bound"],["wrong-range-guard","x ≤ 𝟙 → 𝟘 ≤ t → 1 ≤n k →\n    next_term x t k ≤ t * onehalf","x ≤ 𝟙 + 𝟙 → 𝟘 ≤ t → 1 ≤n k →\n    next_term x t k ≤ t * onehalf"],["wrong-reciprocal-order","(inv (square_steps hi k) ≤ inv (square_steps z k)) ×","(inv (square_steps z k) ≤ inv (square_steps hi k)) ×"],["wrong-cutoff","inv z ≤ inv (rat_power (𝟙 + 𝟙) k)\ntiny_power_bound","inv z ≤ inv (rat_power (𝟙 + 𝟙) (suc k))\ntiny_power_bound"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

