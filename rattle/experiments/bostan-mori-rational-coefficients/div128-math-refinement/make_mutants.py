from pathlib import Path
import sys
D=Path(sys.argv[1]);s=(D/'Field.antt').read_text()
mutants=[
("wrong-quotient-digit","Division (b * p + x) d (b * q + qdigit) next","Division (b * p + x) d (b * q) next"),
("wrong-remainder","step_r b d r x = (b * r + x) % d","step_r b d r x = (b * r + x) / d"),
("omit-wide-carry","2 * r + bit ≡ lo + cap128 * hi →","2 * r + bit ≡ lo →"),
("gcd-stall","advance_one (a,suc b) = (suc b,a % suc b)","advance_one (a,suc b) = (suc b,suc b)"),
("wrong-gcd-terminal","terminal_gcd (a,b) = a","terminal_gcd (a,b) = 1"),
("wrong-coprime-value","c ∣ (n / gcd n d) → c ∣ (d / gcd n d) → c ≡ 1","c ∣ (n / gcd n d) → c ∣ (d / gcd n d) → c ≡ 2"),
("wrong-half-bound","2 * (b % r) < b","3 * (b % r) < b")]
for n,a,b in mutants:
 if n=="omit-wide-carry":
  assert s.count(a)==1,(n,s.count(a))
 else:assert s.count(a)==1,(n,s.count(a))
 p=D/n;p.mkdir();(p/'Field.antt').write_text(s.replace(a,b,1))

