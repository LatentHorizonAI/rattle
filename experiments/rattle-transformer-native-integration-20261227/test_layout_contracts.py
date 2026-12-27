"""Independent integer oracle for staged layout contracts; NOT Rattle verdict."""
import itertools,json
from pathlib import Path
# Cartesian enumeration is independent from row/column product formula.
linear={v:i for i,v in enumerate(itertools.product(range(2),range(8),range(2),range(8)))}
assert len(linear)==256
for (b,t,h,f),i in linear.items():assert (b*8+t)*16+h*8+f==i
prefix=[(q,k) for q in range(8) for k in range(q+1)]
assert len(prefix)==36 and all(0<=q*8+k<64 for q,k in prefix)
future=[(q,k) for q in range(8) for k in range(q+1,8)]
assert len(future)==28 and set(prefix).isdisjoint(future)
# Candidate false mutants must have an exact witness, NOT compiler rejection.
mutants={'wrong_row_stride':next((b,t,h,f) for (b,t,h,f),i in linear.items() if (b*7+t)*16+h*8+f!=i),'future_off_by_one':next((q,k) for q,k in future if k<=q+1),'omit_right_guard':1}
for n in [1,32,256,1048576]:assert 0<4*(n+64)<=4194560
assert all(r*c<=1048576 for r in (1,8,16,32,1024) for c in (1,8,16,32,1024))
print(json.dumps({'scope':'Independent layout arithmetic oracle; Rattle contract stage NOT compiled','head_element_cases':len(linear),'prefix_cases':len(prefix),'future_cases_excluded':len(future),'false_mutant_witnesses':mutants},indent=2))
