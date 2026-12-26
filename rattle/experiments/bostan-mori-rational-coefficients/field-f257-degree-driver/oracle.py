#!/usr/bin/env python3
"""Exact independent recurrence/matrix vs counted modular polynomial driver."""
import random,json
M=257
def at(a,i):return a[i] if 0<=i<len(a) else 0
def cauchy(a,b,k):
    return sum(at(a,k-j)*at(b,j)*(-1 if j&1 else 1) for j in range(k+1))%M
def driver(p,q,n):
    cap=max(len(p),len(q));d=len(q); count=0;steps=0;initial=n
    assert q[0]
    while n:
        s=n%2
        oldq=q
        p,q=[cauchy(p,q,2*i+s) for i in range(cap)],[cauchy(q,q,2*i) for i in range(d)]
        assert q[0]==oldq[0]**2%M!=0
        terms=sum(2*i+s+1 for i in range(cap))+sum(2*i+1 for i in range(d))
        assert terms==cap*(cap+s)+d*d and terms<=cap*(cap+1)+cap*cap
        count+=terms;steps+=1;n//=2
        assert len(p)==cap and len(q)==d
    assert steps==initial.bit_length() and count<=steps*(cap*(cap+1)+cap*cap)
    return at(p,0)*pow(q[0],-1,M)%M,steps,count
def coeffs(p,q,n):
    out=[];inv=pow(q[0],-1,M)
    for j in range(n+1):out.append((at(p,j)-sum(q[i]*out[j-i] for i in range(1,min(j+1,len(q)))))*inv%M)
    return out
def mv(A,x):
    return [sum(a*b for a,b in zip(r,x))%M for r in A]
def mm(A,B):
    return [[sum(a*b for a,b in zip(r,c))%M for c in zip(*B)] for r in A]
def matrix_coeff(p,q,n):
    d=len(q)-1
    if not d:return at(p,n)*pow(q[0],-1,M)%M
    t=max(len(p)-1,d-1,0)
    v=coeffs(p,q,min(n,t))
    if n<=t:return v[n]
    k=n-t;v=[v[t-i] for i in range(d)]
    inv=pow(q[0],-1,M)
    A=[[(-q[i+1]*inv)%M for i in range(d)]]+[[int(i-1==j) for j in range(d)] for i in range(1,d)]
    while k:
        if k&1:v=mv(A,v)
        A=mm(A,A);k>>=1
    return v[0]
rng=random.Random(0xF257);small=huge=steps=terms=prefix=empty=0
for _ in range(480):
    p=[rng.randrange(M) for i in range(rng.randrange(0,10))]
    q=[rng.randrange(1,M)]+[rng.randrange(M) for i in range(rng.randrange(9))]
    n=rng.randrange(161);a,b,c=driver(p,q,n)
    assert a==coeffs(p,q,n)[n]==matrix_coeff(p,q,n)
    small+=1;prefix+=n+1;steps+=b;terms+=c;empty+=not p
for _ in range(52):
    p=[rng.randrange(M) for i in range(rng.randrange(0,7))]
    q=[rng.randrange(1,M)]+[rng.randrange(M) for i in range(rng.randrange(5))]
    n=(1<<rng.choice([64,127,256,512]))+rng.getrandbits(63)
    a,b,c=driver(p,q,n);assert a==matrix_coeff(p,q,n);huge+=1;steps+=b;terms+=c
for a in [0,1,2,3,256]:
    n=(1<<4095)+1234567;x,b,c=driver([1],[1,-a%M],n)
    assert x==pow(a,n,M);huge+=1;steps+=b;terms+=c
# Independent finite-state periods for second-order recurrence.
periods=[]
for q in [[1,0,256],[1,256,256],[1,37,14]]:
    z=coeffs([1],q,1);seen={};a,b=z;idx=0
    while (a,b) not in seen:
        seen[a,b]=idx;a,b=b,(-q[1]*b-q[2]*a)%M;idx+=1
    start=seen[a,b];period=idx-start;n=(1<<131)+12345
    reduced=n if n<start else start+(n-start)%period
    x,bs,ts=driver([1],q,n);assert x==coeffs([1],q,reduced)[reduced]
    periods.append(dict(q=q,period=period,reduced_index=reduced,value=x));steps+=bs;terms+=ts
# Frobenius: (1-x)^257 = 1-x^257 in F257.
# Use sparse independent expansion as the ordinary Cauchy reference;
# huge n matches 1 exactly when n is a multiple of 257.
q=[1]+[0]*256+[256]
def sparse_bm(p,q,n):
    cap=max(len(p),len(q));d=len(q)
    def prod(a,b):
        out=[0]*(len(a)+len(b)-1)
        for i,x in enumerate(a):
            if x:
                for j,y in enumerate(b):
                    if y:out[i+j]=(out[i+j]+x*y*(-1 if j&1 else 1))%M
        return out
    while n:
        p=(prod(p,q)[n%2::2]+[0]*cap)[:cap]
        q=(prod(q,q)[::2]+[0]*d)[:d]
        assert q[0];n//=2
    return at(p,0)*pow(q[0],-1,M)%M
frob=0
for n in [0,1,256,257,258,514,(1<<131),257*((1<<131)+7)]:
    assert sparse_bm([1],q,n)==int(n%257==0)
    frob+=1
# Explicit witnesses contradict false mathematical properties.
assert driver([0,1],[1],1)[0]==1 and driver([0,1],[1],0)[0]==0
assert driver([1],[2],0)[0]==129!=1
assert (3//2)==1 and (3//2).bit_length()+1==(3).bit_length()
assert (1).bit_length()!=0
assert 2*(2+1)+2*2>2*2
assert driver([1],[1,1],1)[0]==256 and driver([1],[1],1)[0]==0
print(json.dumps(dict(small=small,independent_prefix_values=prefix,empty_numerators=empty,huge_matrix_or_geometric=huge,periods=periods,frobenius=frob,logical_steps=steps,logical_multiplication_terms=terms,negative_controls=6),sort_keys=True))

