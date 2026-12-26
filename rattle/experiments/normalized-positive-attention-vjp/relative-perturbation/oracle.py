#!/usr/bin/env python3
"""Independent finite rational softmax-weight perturbation reference."""
from fractions import Fraction as F
from random import Random
import json
rng=Random(837901)
def norm(w):
    if not w or any(x<=0 for x in w):raise ValueError("nonempty strictly positive eligible weights required")
    S=sum(w)
    return [x/S for x in w]
def jacobian_vjp(p,g):
    return [sum(g[i]*((p[i] if i==j else F(0))-p[i]*p[j]) for i in range(len(p))) for j in range(len(p))]
def check(w,v,g,a,b,G,c):
    if not (len(w)==len(v)==len(g) and 0<a<=1<=b and G>=0 and c>0):raise ValueError("invalid domains")
    p=norm(w);q=norm(v);S=sum(w);T=sum(v)
    if not (all(a*x<=y<=b*x for x,y in zip(w,v)) and all(abs(x)<=G for x in g)):raise ValueError("invalid relative/upstream bounds")
    assert norm([c*x for x in w])==p
    assert a*S<=T<=b*S and sum(p)==sum(q)==1
    l=[a*x/(b*S) for x in w];u=[b*x/(a*S) for x in w];E=[y-x for x,y in zip(l,u)]
    assert all(lo<=x<=hi and lo<=y<=hi for lo,x,y,hi in zip(l,p,q,u))
    assert all(0<=r and abs(x-y)<=r for x,y,r in zip(p,q,E))
    m=sum(x*z for x,z in zip(p,g));n=sum(y*z for y,z in zip(q,g));D=G*sum(E)
    assert abs(m)<=G and abs(n-m)<=D
    jp=jacobian_vjp(p,g);jq=jacobian_vjp(q,g)
    for i,(x,y,z,r) in enumerate(zip(p,q,g,E)):
        assert jp[i]==x*(z-m) and jq[i]==y*(z-n)
        assert jq[i]-jp[i]==(y-x)*(z-m)-y*(n-m)
        assert abs(jq[i]-jp[i]) <= r*(G+G)+y*D
    return len(w),len(w)**2
cases=components=entries=masked=0
for n in (1,2,3,4,8,16,32):
    for i in range(64):
        # A mask is selection of a nonempty eligible list, not a zero weight.
        raw=[F(rng.randint(1,1000),rng.randint(1,500)) for _ in range(n+4)]
        w=[x for j,x in enumerate(raw) if j<n]
        if i%8==0:a=b=F(1)
        elif i%8==1:a,b=F(999999,1000000),F(1000001,1000000)
        elif i%8==2:a,b=F(1,100),F(100)
        else:a,b=F(rng.randint(1,99),100),F(rng.randint(101,250),100)
        v=[x*(a+(b-a)*F(rng.randrange(101),100)) for x in w]
        G=F(rng.randint(0,100),rng.randint(1,10));g=[G*F(rng.randrange(-100,101),100) for _ in w]
        c=F(rng.randint(1,999),rng.randint(1,999))
        k,j=check(w,v,g,a,b,G,c);cases+=1;components+=k;entries+=j;masked+=4
# Explicit counterexamples independent of the checked proof.
w=[F(1),F(1)];v=[F(1),F(2)];g=[F(0),F(1)]
p,q=norm(w),norm(v)
assert norm([2*x for x in w])!=[2*x for x in p]
assert p!=q
assert sum(x*y for x,y in zip(p,g))!=sum(x*y for x,y in zip(q,g))
p=[F(1,2),F(1,4),F(1,4)];q=[F(1,2),F(3,8),F(1,8)];g=[F(0),F(1),F(0)]
assert p[0]==q[0] and jacobian_vjp(p,g)[0]!=jacobian_vjp(q,g)[0]
invalid=0
for a,b,w,v,g,G,c in [(F(1),F(1),[],[],[],F(1),F(1)),(F(1,2),F(2),[F(0)],[F(1)],[F(0)],F(1),F(1)),(F(1,2),F(2),[F(1)],[F(0)],[F(0)],F(1),F(1)),(F(0),F(2),[F(1)],[F(1)],[F(0)],F(1),F(1)),(F(1,2),F(2),[F(1)],[F(3)],[F(0)],F(1),F(1)),(F(1),F(1),[F(1)],[F(1)],[F(2)],F(1),F(1)),(F(1),F(1),[F(1)],[F(1)],[F(0)],F(1),F(0))]:
    try:check(w,v,g,a,b,G,c)
    except ValueError:invalid+=1
    else:raise AssertionError("invalid accepted")
print(json.dumps(dict(cases=cases,eligible_components=components,dense_entries=entries,discarded_mask_slots=masked,invalid_controls=invalid,wrong_formula_controls=4,arithmetic="Fraction",native_runtime=False),sort_keys=True))
