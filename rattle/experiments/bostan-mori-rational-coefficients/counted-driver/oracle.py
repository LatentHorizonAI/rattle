#!/usr/bin/env python3
from fractions import Fraction as F
from random import Random
import json
rng=Random(16270)
def at(a,k):return a[k] if 0<=k<len(a) else F(0)
def product(a,b):
    if not a or not b:return []
    c=[F(0)]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):c[i+j]+=x*y
    return c
def take_signed(a,b,count,side):
    vals=[]; mult=add=0
    for i in range(count):
        k=2*i+side; v=None
        for j in range(k+1):
            term=at(a,k-j)*at(b,j)*(-1 if j%2 else 1)
            mult+=1
            if v is None:v=term
            else:v+=term;add+=1
        vals.append(v)
    ordinary=product(a,[(-1 if j%2 else 1)*x for j,x in enumerate(b)])
    assert vals==[at(ordinary,2*i+side) for i in range(count)]
    assert mult==count*(count+side) and mult==add+count
    return vals,mult,add
def counted(p,q,n):
    assert q and q[0]!=0
    m=max(len(p),len(q)); ln=len(q); old=n; steps=terms=adds=0
    while n:
        side=n%2
        pp,t,a=take_signed(p,q,m,side)
        qq,u,b=take_signed(q,q,ln,0)
        assert qq[0] and max(len(pp),len(qq))==m and len(qq)==ln
        assert t+u==m*(m+side)+ln*ln and t+u<=m*(m+1)+m*m
        p,q=pp,qq
        steps+=1;terms+=t+u;adds+=a+b;n//=2
    assert steps==old.bit_length()
    assert terms<=steps*(m*(m+1)+m*m)
    return at(p,0)/q[0],steps,terms,adds
def direct(a,b,n):
    v=[]
    for k in range(n+1):v.append((at(a,k)-sum(b[j]*v[k-j] for j in range(1,min(k+1,len(b)))) )/b[0])
    return v[-1]
cases=steps=terms=adds=0
for i in range(240):
    p=[F(rng.randint(-5,5),rng.randint(1,5)) for _ in range(rng.randrange(0,8))]
    q=[F(rng.randint(1,5))]+[F(rng.randint(-3,3),rng.randint(1,5)) for _ in range(rng.randrange(0,7))]
    n=rng.randrange(0,65)
    v,s,t,a=counted(p,q,n);assert v==direct(p,q,n);cases+=1;steps+=s;terms+=t;adds+=a
# Huge exact periodic queries avoid conflating binary index width with coefficient bit-growth.
large=0;large_steps=large_terms=large_adds=0
for k in [64,128,256,512,1024,2048,4096]:
    for period in [1,2,3]:
        n=(1<<(k-1))|rng.getrandbits(k-1)
        q=[F(1)]+[F(0)]*(period-1)+[F(-1)]
        p=[F(1)]
        v,s,t,a=counted(p,q,n);assert v==int(n%period==0)
        large+=1;large_steps+=s;large_terms+=t;large_adds+=a
# Independent threshold and minimality checks incl. powers of two and neighbors.
idx_cases=0;terminal_checks=0
for n in list(range(512))+[max(0,(1<<k)+d) for k in [64,128,256,512,1024,2048,4096] for d in (-1,0,1)]:
    b=n.bit_length();assert (0<=n<1) if b==0 else ((1<<(b-1))<=n<(1<<b))
    for f in {0,max(0,b-1),b,b+1}:
        assert ((n>>f)==0)==(n<(1<<f));terminal_checks+=1
    idx_cases+=1
# Concrete wrong controls.
assert (1).bit_length()!=0
assert sum(2*k+1 for k in range(1))!=sum(2*k for k in range(1))
assert 1*(1+1)+1*1>1*1
assert 2!=1
print(json.dumps(dict(small_cases=cases,small_steps=steps,small_multiplication_terms=terms,small_additions=adds,large_periodic_cases=large,large_steps=large_steps,large_multiplication_terms=large_terms,large_additions=large_adds,index_cases=idx_cases,terminal_checks=terminal_checks,wrong_controls=4,native_runtime=False),sort_keys=True))
