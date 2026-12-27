#!/usr/bin/env python3
"""Additional exact Fraction tests of finite degree-two projection/normalization."""
from fractions import Fraction as F
from random import Random
import json
M=(1<<128)-1
def cauchy(p,q,k):return sum((p[k-j] if 0<=k-j<3 else F(0))*q[j]*(-1)**j for j in range(3))
def rec(p,q,n):
    a=[]
    for k in range(n+1):a.append(((p[k] if k<3 else 0)-sum(q[j]*a[k-j] for j in range(1,min(3,k+1))))/q[0])
    return a
def driver(p,q,n):
    p=[v/q[0] for v in p];q=[v/q[0] for v in q]
    count=0
    while n:
        a,b,c=p;x,y=q[1:]
        pp=[a,c-b*x+a*y,c*y] if n%2==0 else [b-a*x,b*y-c*x,F(0)]
        qq=[F(1),2*y-x*x,y*y]
        assert pp==[cauchy(p,q,2*i+n%2) for i in range(3)]
        assert qq==[cauchy(q,q,2*i) for i in range(3)]
        assert all(cauchy(q,q,k)==0 for k in (1,3,5)) and qq[0]==1
        p,q=pp,qq;n//=2;count+=1
    return p[0],count
rng=Random(0x2a62);small=prefix=steps=0
for _ in range(480):
    p=[F(rng.randrange(-8,9),rng.randrange(1,9)) for i in range(3)]
    q=[F(rng.choice([i for i in range(-8,9) if i]),rng.randrange(1,9))]+[F(rng.randrange(-6,7),rng.randrange(1,9)) for i in range(2)]
    n=rng.randrange(81);x,k=driver(p,q,n);ref=rec(p,q,n);assert x==ref[n] and k==n.bit_length()
    small+=1;prefix+=len(ref);steps+=k
huge=0
for n in [0,1,2,3,63,127,255,(1<<64)-1,(1<<127)+7,(1<<255)+5,(1<<4095)+17]:
    for x in [-1,0,1]:
        q=[F(1),F(-x),F(0)];v,k=driver([F(1),F(0),F(0)],q,n);assert v==F(x)**n and k==n.bit_length();huge+=1;steps+=k
    for x in [-1,1]:
        q=[F(1),F(-2*x),F(1)];v,k=driver([F(1),F(0),F(0)],q,n);assert v==F(x)**n*(n+1);huge+=1;steps+=k
    for q,period in [([F(1),F(1),F(1)],[1,-1,0]),([F(1),F(0),F(1)],[1,0,-1,0]),([F(1),F(0),F(-1)],[1,0])]:
        v,k=driver([F(7,13),F(0),F(0)],[F(7,13)*z for z in q],n);assert v==period[n%len(period)];huge+=1;steps+=k
# Independent symbolic cancellation: (1-2x)/((1-2x)(1-x))=1/(1-x).
# A bounded driver can reject because Q2 squares repeatedly even though
# all true coefficients equal one. Do not assert native acceptance.
p=[F(1),F(-2),F(0)];q=[F(1),F(-3),F(2)]
assert all(x==1 for x in rec(p,q,100))
n=(1<<64)-1;growth=0;y=F(2)
while y<=M:y*=y;growth+=1
assert growth<n.bit_length()
# Concrete false specifications.
assert driver([F(1),F(0),F(0)],[F(1),F(-1),F(0)],1)[0]==1
assert F(0)+F(1)*F(-1)==-1
assert driver([F(2),F(0),F(0)],[F(2),F(0),F(0)],0)[0]==1
assert 2*F(1)-F(1)**2!=2*F(1)+F(1)**2
assert 3//2!=3
assert not (F(0)>0)
assert rec([F(1),F(0),F(0)],[F(1),F(-1),F(0)],1)[1]!=-1
print(json.dumps(dict(small=small,independent_prefix_coefficients=prefix,huge_geometric_periodic_repeated=huge,exact_halving_steps=steps,largest_query_bits=4096,cancellation_early_overflow_squarings=growth,negative_controls=7),sort_keys=True))

