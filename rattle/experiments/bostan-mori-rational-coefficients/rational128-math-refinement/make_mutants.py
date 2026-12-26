from pathlib import Path
import sys
D=Path(sys.argv[1]);s=(D/'Field.antt').read_text()
mutants=[
("wrong-reduction-divisor","reduce_num p q = p / gcd p q","reduce_num p q = p / q"),
("wrong-signed-subtraction","sum_pos_neg_ge : (x y : ℕ) → y ≤ x → SignedSum false true false x y (x - y)","sum_pos_neg_ge : (x y : ℕ) → y ≤ x → SignedSum false true false x y (x + y)"),
("wrong-product-sign","xor_sign true b = not b","xor_sign true b = b"),
("wrong-cross-denominator","mul_den d e g h = (d / h) * (e / g)","mul_den d e g h = (d / g) * (e / g)"),
("wrong-post-sum-cancel","post_den d e g h = (d / g) * (e / h)","post_den d e g h = (d / g) * e"),
("negative-zero","norm_sign s zero = false","norm_sign s zero = s"),
("wrong-canonical-denominator","(a ≡ b) × (d ≡ e)\ncanonical_magnitude_unique","(a ≡ b) × (d ≡ suc e)\ncanonical_magnitude_unique")]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 p=D/n;p.mkdir();(p/'Field.antt').write_text(s.replace(a,b,1))

