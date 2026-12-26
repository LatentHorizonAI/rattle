#!/usr/bin/env python3
"""Independent exact Fraction oracle for rational strategies.
Not a native executable or claim about current implementation."""
from fractions import Fraction as F
from math import gcd
from random import Random
from collections import Counter
import json
M=(1<<128)-1
def fits(f):return abs(f.numerator)<=M and 1<=f.denominator<=M
def fitmag(x):return abs(x)<=M
def reduce(n,d):
    assert d>0
    if not(fitmag(n) and fitmag(d)):return None
    g=gcd(abs(n),d)
    out=F(n//g,d//g)
    assert out.numerator==n//g and out.denominator==d//g
    assert out==F(n,d) and (out or out.denominator==1)
    return out
def strategy(a,b,op,cancel,post=False):
    an,ad,bn,bd=a.numerator,a.denominator,b.numerator,b.denominator
    if op in ('add','sub'):
        g=gcd(ad,bd) if cancel else 1
        x=an*(bd//g);y=bn*(ad//g);d=(ad//g)*bd
        if not(fitmag(x) and fitmag(y)):return None
        z=x+y if op=='add' else x-y
        if not fitmag(z):return None
        if post:
            if not z:return F(0)
            h=gcd(abs(z),g);return reduce(z//h,(ad//g)*(bd//h))
        if not fitmag(d):return None
        return reduce(z,d)
    if op=='div':
        if not bn:return None
        bn,bd=(bd if bn>0 else -bd),abs(bn)
    if cancel:
        g=gcd(abs(an),bd);h=gcd(abs(bn),ad)
        an//=g;bd//=g;bn//=h;ad//=h
    return reduce(an*bn,ad*bd)
def ref(a,b,op):
    if op=='add':return a+b
    if op=='sub':return a-b
    if op=='mul':return a*b
    return None if not b else a/b
rng=Random(0x128F);pairs=[]
edges=[F(0),F(1),F(-1),F(M),F(-M),F(1,M),F(-1,M),F(M,2),F(M,M-1),F(M-1,M),F(1,M-1),F(2,M),F(M-2,3)]
pairs.extend((a,b) for a in edges for b in edges)
for i in range(520):
    bits=rng.choice([2,8,16,32,64,96,127,128]);a=F(rng.randrange(-(1<<bits)+1,1<<bits),rng.randrange(1,1<<bits));b=F(rng.randrange(-(1<<bits)+1,1<<bits),rng.randrange(1,1<<bits));assert fits(a)and fits(b);pairs.append((a,b))
for i in range(100):
    p=F(rng.randrange(1,M),rng.randrange(1,M));pairs.append((p,1/p));pairs.append((p,-p))
g=M//3
assert g%5==0
pairs.extend([(F(1,2*g),F(1,3*g)),(F(1,2*g),F(-1,3*g))])
c={op:{st:Counter() for st in ['naive','cancel','post']} for op in ['add','sub','mul','div']}
for a,b in pairs:
    for op in c:
        expected=ref(a,b,op)
        for st in ['naive','cancel','post']:
            out=strategy(a,b,op,st!='naive',st=='post')
            if expected is None:assert out is None;c[op][st]['zero_divisor']+=1
            elif out is not None:
                assert out==expected and fits(out);c[op][st]['accepted']+=1
            else:c[op][st]['conservative_reject' if fits(expected) else 'true_nonrepresentable']+=1
a,b=F(M,M-1),F(M-1,M);assert strategy(a,b,'mul',False) is None and strategy(a,b,'mul',True)==1
a=b=F(M,2);assert strategy(a,b,'add',True) is None and a+b==M and fits(a+b)
assert not fits(F(M)+1)
assert ref(F(1),F(0),'div') is None
assert F(0,M)==F(0,1)
a,b=F(1,2*g),F(1,3*g)
assert strategy(a,b,'add',True) is None and strategy(a,b,'add',True,True)==a+b and fits(a+b)
assert F(6,8)!=F(6,7)
print(json.dumps(dict(pairs=len(pairs),operations=len(pairs)*4,strategies=len(pairs)*12,counts=c,negative_or_boundary_controls=7),sort_keys=True))

