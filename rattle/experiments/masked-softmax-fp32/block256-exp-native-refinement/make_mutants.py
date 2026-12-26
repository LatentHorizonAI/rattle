from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["cutoff-zero-upper","nat Q48 ≤ z → GridBox (inv z) 0 1\ncutoff_q48","nat Q48 ≤ z → GridBox (inv z) 0 0\ncutoff_q48"],["ceil-lower-term","grid_term_lo t a k = ((t *n a) /n Q48) /n (suc k)","grid_term_lo t a k = ceilN ((t *n a) /n Q48) (suc k)"],["wrong-digit-scale","(q *n 256 +n v) *n d +n rem ≡ n *n 256","(q *n 255 +n v) *n d +n rem ≡ n *n 256"],["skip-upper-tail","GridBox z l (h +n (t +n t))\ninterval_tail18","GridBox z l h\ninterval_tail18"],["wrong-reciprocal-endpoint","Floors (Q48 *n Q48) h a → Covers (Q48 *n Q48) l b →\n    GridBox (inv x) a b","Floors (Q48 *n Q48) l a → Covers (Q48 *n Q48) l b →\n    GridBox (inv x) a b"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

