from pathlib import Path
import sys
D=Path(sys.argv[1]);s=(D/'Integration.antt').read_text()
mutants=[
("wrong-odd-sign","MulOK p.0 q.1 u × SubOK p.1 u pp.0","MulOK p.0 q.1 u × AddOK p.1 u pp.0"),
("wrong-denominator-sign","MulOK q.1 q.1 sq × AddOK q.2 q.2 twice × SubOK twice sq qq.1","MulOK q.1 q.1 sq × AddOK q.2 q.2 twice × AddOK twice sq qq.1"),
("wrong-normalization","DivOK p.0 q.0 pp.0 × DivOK p.1 q.0 pp.1","MulOK p.0 q.0 pp.0 × DivOK p.1 q.0 pp.1"),
("omit-halving","Trace f pp qq (O.half (suc n)) out","Trace f pp qq (suc n) out"),
("accept-failure","Outcome false f p q n out = zero ≡ suc zero","Outcome false f p q n out = Unit {0}"),
("wrong-terminal","Trace (suc f) p q zero out = decode out ≡ decode p.0","Trace (suc f) p q zero out = decode out ≡ neg (decode p.0)"),
("zero-denominator-unit","unit_q q = decode q.0 ≡ 𝟙","unit_q q = decode q.0 ≡ 𝟘")]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 p=D/n;p.mkdir();(p/'Integration.antt').write_text(s.replace(a,b,1))

