from pathlib import Path
import sys
D=Path(sys.argv[1]);s=(D/'Field.antt').read_text()
mutants=[
("wrong-degree-parity","take_series (project (signed_product p q) (parity_nat side)) (degree_cap p q)","take_series (project (signed_product p q) zero) (degree_cap p q)"),
("short-denominator","degree_step_q q = take_series (project (denominator q) zero) (length q)","degree_step_q q = take_series (project (denominator q) zero) (length q - 1)"),
("wrong-half","half (suc (suc n)) = suc (half n)","half (suc (suc n)) = half n"),
("zero-positive-count","count_steps (suc f) (suc n) = suc (count_steps f (half (suc n)))","count_steps (suc f) (suc n) = count_steps f (half (suc n))"),
("underestimate-cost","per_step_cap m = m * suc m + m * m","per_step_cap m = m * m"),
("wrong-terminal-value","run_degree (suc f) p q zero = at p zero *f invC (at q zero)","run_degree (suc f) p q zero = at p zero")]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 p=D/n;p.mkdir();(p/'Field.antt').write_text(s.replace(a,b,1))

