from pathlib import Path
import sys
D=Path(sys.argv[1]);s=(D/'Field.antt').read_text()
mutants=[
("ignore-carry-guard","accept_zero (suc n) = false","accept_zero (suc n) = true"),
("omit-high-limb","z8 + 65536 * z9 + 4294967296 * z10","65536 * z9 + 4294967296 * z10"),
("forget-incoming-carry","(c : ℕ) × (a + d + cin ≡ r + b * c) × AddTrace","(c : ℕ) × (a + d ≡ r + b * c) × AddTrace"),
("omit-borrow","(c : ℕ) × (a + b * c ≡ d + bin + r) × BorrowTrace","(c : ℕ) × (a ≡ d + bin + r) × BorrowTrace"),
("omit-column-product","(a7 * b0 + a6 * b1 + a5 * b2 + a4 * b3 + a3 * b4 + a2 * b5 + a1 * b6 + a0 * b7) ∷","(a6 * b1 + a5 * b2 + a4 * b3 + a3 * b4 + a2 * b5 + a1 * b6 + a0 * b7) ∷"),
("negative-zero","normalize_sign sign zero = false","normalize_sign sign zero = sign")]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 p=D/n;p.mkdir();(p/'Field.antt').write_text(s.replace(a,b,1))

