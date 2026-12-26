#!/usr/bin/env python3
from fractions import Fraction as F
from random import Random
import json
rng=Random(6181)
def jac_vjp(p,g):
    return [sum(g[i]*((p[i] if i==j else F(0))-p[i]*p[j]) for i in range(len(p))) for j in range(len(p))]
def check(w,v,g,d,G):
    if not(len(w)==len(v)==len(g)==len(d) and w and G>=0 and min(w)>=0 and min(v)>=0 and min(d)>=0 and sum(w)>0 and sum(v)>0):raise ValueError("mass/domain")
    if not all(abs(a-b)<=e and abs(z)<=G for a,b,e,z in zip(w,v,d,g)):raise ValueError("unproven error")
    S,T,D=sum(w),sum(v),sum(d)
    p=[a/S for a in w];q=[b/T for b in v]
    E=[(e+a*D)/T for e,a in zip(d,p)]
    assert abs(T-S)<=D and all(abs(a-b)<=e and e>=0 for a,b,e in zip(p,q,E))
    for a,b,x,y in zip(w,v,p,q):assert (b-a-x*(T-S))/T==y-x
    m=sum(a*z for a,z in zip(p,g));n=sum(b*z for b,z in zip(q,g));B=G*sum(E)
    assert abs(m)<=G and abs(n-m)<=B
    j,k=jac_vjp(p,g),jac_vjp(q,g)
    for a,b,z,e,x,y in zip(p,q,g,E,j,k):
        assert y-x==(b-a)*(z-m)-b*(n-m)
        assert abs(y-x)<=2*G*e+b*B
    return len(w),sum(a==0 for a in w),sum(b==0 for b in v),sum(a>0 and b==0 for a,b in zip(w,v))
cases=components=rawzero=pertzero=underflow=0
for n in (1,2,3,8,16,32):
    for i in range(80):
        w=[F(rng.randrange(0,4),rng.randint(1,50)) for _ in range(n)]
        v=[F(rng.randrange(0,4),rng.randint(1,50)) for _ in range(n)]
        if sum(w)==0:w[rng.randrange(n)]=F(1)
        if sum(v)==0:v[rng.randrange(n)]=F(1)
        G=F(rng.randrange(0,100),rng.randint(1,10));g=[G*F(rng.randrange(-100,101),100) for _ in range(n)]
        d=[abs(a-b)+F(rng.randrange(0,3),100) for a,b in zip(w,v)]
        c,z,t,u=check(w,v,g,d,G);cases+=1;components+=c;rawzero+=z;pertzero+=t;underflow+=u
# Exact underflow-to-zero toy with tiny positive values, distinct anchors, and masks.
for k in (24,126,149,200,1024):
    tiny=F(1,2**k)
    w=[F(1),tiny,F(0)];v=[F(1),F(0),F(0)];g=[F(-1),F(1),F(0)];d=[F(0),tiny,F(0)]
    c,z,t,u=check(w,v,g,d,F(1));cases+=1;components+=c;rawzero+=z;pertzero+=t;underflow+=u
c,z,t,u=check([F(1),F(0)],[F(0),F(1)],[F(0),F(1)],[F(1),F(1)],F(1));cases+=1;components+=c;rawzero+=z;pertzero+=t;underflow+=u
invalid=0
for w,v,g,d,G in [([],[],[],[],F(1)),([F(0)],[F(1)],[F(0)],[F(1)],F(1)),([F(1)],[F(0)],[F(0)],[F(1)],F(1)),([F(1)],[F(2)],[F(0)],[F(0)],F(1)),([F(-1),F(2)],[F(0),F(2)],[F(0),F(0)],[F(1),F(0)],F(1))]:
    try:check(w,v,g,d,G)
    except ValueError:invalid+=1
    else:raise AssertionError("invalid accepted")
# Concrete omitted-mass error: unchanged raw w0 yet normalization changes.
w=[F(1),F(1)];v=[F(1),F(0)];p=w[0]/sum(w);q=v[0]/sum(v)
assert p!=q and abs(v[0]-w[0])==0
# Exact tree first-principles reference: each local addition has supplied additive error.
def leaf(x):return (x,x,F(0),1,0,0)
def node(l,r,e,b):
    assert abs(e)<=b
    ex=l[0]+r[0];ap=l[1]+r[1]+e;budget=l[2]+r[2]+b;nl=l[3]+r[3];ops=1+l[4]+r[4];h=1+max(l[5],r[5])
    assert abs(ap-ex)<=budget and ops==nl-1
    return ex,ap,budget,nl,ops,h
trees=nodes=0
for n in (1,2,3,4,8,16,32):
    for i in range(16):
        xs=[leaf(F(rng.randint(-100,100),rng.randint(1,11))) for _ in range(n)]
        def noisy(l,r):
            e=F(rng.randint(-3,3),10000);return node(l,r,e,abs(e)+F(1,10000))
        seq=xs[0]
        for x in xs[1:]:seq=noisy(seq,x)
        def balanced(xs):
            if len(xs)==1:return xs[0]
            k=len(xs)//2;return noisy(balanced(xs[:k]),balanced(xs[k:]))
        bal=balanced(xs)
        assert seq[0]==bal[0] and seq[4]==bal[4]==n-1 and bal[5]<=seq[5]
        assert seq[2]<=F(4,10000)*(n-1) and bal[2]<=F(4,10000)*(n-1)
        trees+=2;nodes+=seq[4]+bal[4]
# Concrete counterexamples to child error omission and undercount.
l=node(leaf(F(1)),leaf(F(2)),F(1),F(1))
t=node(l,leaf(F(3)),F(0),F(0))
assert abs(t[1]-t[0])>0
assert t[4]==2 and l[4]+0!=t[4]
print(json.dumps(dict(wrong_controls=4,cases=cases,components=components,raw_zero=rawzero,perturbed_zero=pertzero,positive_to_zero=underflow,invalid_domains=invalid,trees=trees,logical_additions=nodes,native_runtime=False),sort_keys=True))

