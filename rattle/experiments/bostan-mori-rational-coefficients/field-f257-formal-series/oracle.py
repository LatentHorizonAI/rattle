#!/usr/bin/env python3
# Independent exact integer modular reference; no native compiler execution.
import random,json
P=257
def trim(x):
    x=[a%P for a in x]
    while x and x[-1]==0:x.pop()
    return x
def mul(a,b):
    if not a or not b:return []
    z=[0]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):z[i+j]=(z[i+j]+x*y)%P
    return trim(z)
def at(a,n):return a[n] if n<len(a) else 0
def inv(a):
    if not a%P:raise ValueError('zero denominator')
    return pow(a,-1,P)
def solve(a,b,n):
    bi=inv(at(b,0));s=[]
    for k in range(n+1):
        s.append((at(a,k)-sum(at(b,j)*s[k-j] for j in range(1,min(k+1,len(b)))))*bi%P)
    return s
def step(a,b,n):
    minus=[x if j%2==0 else -x%P for j,x in enumerate(b)]
    c=mul(a,minus);d=mul(b,minus)
    assert all(x==0 for x in d[1::2]);assert at(d,0)!=0
    return trim(c[n%2::2]),trim(d[::2]),n//2
def bm(a,b,n):
    inv(at(b,0))
    while n:a,b,n=step(a,b,n)
    return at(a,0)*inv(at(b,0))%P
r=random.Random(257)
counts=dict(cases=0,original_prefix=0,reduced_prefix=0,even=0,odd=0,association=0,cancellation=0,period_cases=0,huge_cases=0,negative_controls=0)
for t in range(480):
    a=[r.randrange(P) for _ in range(r.randrange(0,10))];b=[r.randrange(1,P)]+[r.randrange(P) for _ in range(r.randrange(0,9))]
    if t%5==0:a=[256]*4;b=[256,1,256,1]
    k=r.randrange(0,160);orig=solve(a,b,k);c,d,n=step(a,b,k);red=solve(c,d,n)
    assert orig[k]==red[n]==bm(a,b,k)
    for j in range(k+1):assert sum(at(b,i)*orig[j-i] for i in range(min(j+1,len(b))))%P==at(a,j)
    for j in range(n+1):
        assert sum(at(d,i)*red[j-i] for i in range(min(j+1,len(d))))%P==at(c,j)
        assert red[j]==orig[2*j+k%2]
    counts['cases']+=1;counts['original_prefix']+=k+1;counts['reduced_prefix']+=n+1;counts['odd' if k%2 else 'even']+=1
    h=[r.randrange(P) for _ in range(r.randrange(0,8))]
    assert mul(mul(a,b),h)==mul(a,mul(b,h));counts['association']+=1
    neg=[x if j%2==0 else -x%P for j,x in enumerate(b)]
    odd=mul(b,neg)[1::2];assert not any(odd);counts['cancellation']+=len(odd)
# Periodic/geometric sequences: exact independent modular exponent, including huge index.
for a in [0,1,2,3,16,128,256]:
    for k in [0,1,255,256,257,65535,2**64-1,2**512+12345,2**4096+17]:
        expected=pow(a,k,P)
        assert bm([1],[1,-a%P],k)==expected;counts['huge_cases']+=1
# Characteristic-257 frobenius/period effect, not characteristic-zero transfer.
# 1/(1-x)^257 = 1/(1-x^257) in this field.
b=[1]+[0]*256+[256]
for k in [0,1,256,257,258,514,769]:
    want=int(k%257==0);assert solve([1],b,k)[k]==want==bm([1],b,k);counts['period_cases']+=1
# Independent recurrence for degree2: state orbit with exact repeat detection.
def periodic_second(q0,q1,q2,k):
    f0=inv(q0);f1=(-q1*f0*inv(q0))%P;s=(f0,f1);seen={};v=[]
    while s not in seen:
        seen[s]=len(v);v.append(s[0]);s=(s[1],(-q1*s[1]-q2*s[0])*inv(q0)%P)
    start=seen[s];period=len(v)-start
    return v[k] if k<len(v) else v[start+(k-start)%period]
for q in [(1,0,256),(1,256,256),(17,211,2)]:
    k=2**130+77
    assert bm([1],list(q),k)==periodic_second(*q,k);counts['huge_cases']+=1
# Meaningful false variants: missing sign, wrong parity, wrong denominator unit,
# omitted residual or wrong inversion.
assert mul([1,1],[1,1])[1]!=0
assert solve([1],[1,256],3)==[1,1,1,1]
a=[1,3];b=[1,1];c,d,n=step(a,b,1);wrong=mul(a,[1,256])[::2]
assert solve(c,d,n)[0]!=solve(wrong,d,n)[0]
assert at(mul([2,1],[2,256]),0)==4!=2
assert solve([1],[1,1],1)[1]==256!=0
assert inv(2)==129!=2
try:solve([1],[0,1],0)
except ValueError:pass
else:raise AssertionError
counts['negative_controls']=6
print(json.dumps(counts,sort_keys=True))

