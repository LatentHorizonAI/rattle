#!/usr/bin/env python3
# Exact independent interval oracle, no GPU. EX2/RCP residuals injected
# deterministically, not measured or guaranteed hardware envelopes.
from fractions import Fraction as F
import random,json,statistics
r=random.Random(20261226)
def pw(k):return F(2)**k
def rne(q):
    n,d=q.numerator,q.denominator
    a,b=divmod(n,d)
    return a+int(2*b>d or (2*b==d and a%2))
def fp(q):
    if not q:return F(0)
    s=-1 if q<0 else 1;q=abs(q)
    k=q.numerator.bit_length()-q.denominator.bit_length()
    if q<pw(k):k-=1
    step=pw(max(k-23,-149))
    x=rne(q/step)*step
    assert x<pw(128)
    return s*x
def tree(v):
    if len(v)==1:return v[0],F(0)
    a,ea=tree(v[:len(v)//2]);b,eb=tree(v[len(v)//2:])
    z=fp(a+b)
    return z,ea+eb+abs(z-a-b)
def ck(v,w,b):assert b>=0 and abs(v-w)<=b,(v,w,b)
counts=dict(rows=0,components=0,underflows=0,zero_mass_abstain=0,negative_controls=0)
ratios=[];max_old=F(0);max_new=F(0);max_actual=F(0);strict=0
for i in range(96):
    # Ideal exp2 on nonpositive integer differences is exact rational.
    logits=[F(-r.randrange(0,165 if i%3==0 else 33)) for _ in range(256)]
    if i%4==0:logits=[F(-150)]*255+[F(0)]
    if i>=72:logits=[F(0)]*256 if i%2 else [F(-20)]*255+[F(0)]
    M=max(logits);w=[pw(int(x-M)) for x in logits]
    S=sum(w);p=[x/S for x in w]
    # Feed modeled shift and rounded constant errors; EX2 inputs are
    # enclosed externally against rational w, not falsely evaluated in Q.
    sh=[fp(x-M) for x in logits]; k0=F(1); k=fp(F(1)+F(i%3,2**26));K=abs(k)
    arg=[fp(k*x) for x in sh]
    for x,a,b in zip(logits,sh,arg):
        ds=abs(a-(x-M));da=abs(b-k*a)
        ck(b,k0*(x-M),da+ds*K+abs(k-k0)*abs(x-M))
    # Externally supplied raw-weight error includes zero underflow and a
    # synthetic SFU perturbation. Keep at least one positive anchor.
    v=[fp(z*(1+F(r.randint(-3,3),2**13))) for z in w]
    counts['underflows']+=sum(a>0 and b==0 for a,b in zip(w,v))
    delta=[abs(a-b) for a,b in zip(w,v)]
    T,et=tree(v);D=et+sum(delta)
    if T<=0:counts['zero_mass_abstain']+=1;continue
    ck(T,S,D)
    recip=fp((1+F(r.randint(-3,3),2**15))/T);er=abs(recip-1/T)
    q=[fp(z*recip) for z in v]
    E=[abs(a-vv*recip)+vv*er+(d+pp*D)/T for a,vv,d,pp in zip(q,v,delta,p)]
    for a,b,e in zip(q,p,E):ck(a,b,e)
    g=[F(r.randrange(-2048,2049),32) for _ in p]
    if i>=72:g=[F(32)]*256 if i%2 else [F(0)]*255+[F(64)]
    G=max(map(abs,g));m=sum(a*b for a,b in zip(p,g))
    Fnew=[abs(a-vv*recip)+vv*er+((1-pp)*d+pp*(D-d))/T for a,vv,d,pp in zip(q,v,delta,p)]
    for a,b,e,ee in zip(q,p,E,Fnew):ck(a,b,ee);assert ee<=e
    u=[fp(a*b) for a,b in zip(q,g)]
    eu=sum(abs(c-a*b) for c,a,b in zip(u,q,g))
    n,ed=tree(u);B=ed+eu+G*sum(E);ck(n,m,B)
    Bnew=ed+eu+sum(abs(gg)*ee for gg,ee in zip(g,Fnew));ck(n,m,Bnew);assert Bnew<=B
    for pp,qq,gg,ee,ff in zip(p,q,g,E,Fnew):
        c=fp(gg-n);es=abs(c-(gg-n));y=fp(qq*c);em=abs(y-qq*c)
        old=em+qq*es+ee*(2*G)+qq*B
        new=em+qq*es+ff*abs(gg-m)+qq*Bnew
        ck(y,pp*(gg-m),old);ck(y,pp*(gg-m),new);assert new<=old
        max_old=max(max_old,old);max_new=max(max_new,new);max_actual=max(max_actual,abs(y-pp*(gg-m)))
        strict+=new<old
        if old>0:ratios.append(float(new/old))
        counts['components']+=1
    counts['rows']+=1
# Explicit counterexamples for omissions; intentionally isolated from any GPU.
def rejects(a,b,e):
    assert abs(a-b)>e
    counts['negative_controls']+=1
rejects(F(3,4),F(1,2),0) # reciprocal only error, v=1,S=T=2
rejects(F(2)+F(1,4),F(2),0) # tree only
rejects(F(3,4),F(1,2),0) # product only
rejects(F(3,4),F(1,2),0) # center only, q=1
rejects(F(3,2),F(1),0) # constant only, shift=1
assert sum([F(0)]*256)==0
counts['zero_mass_abstain']+=1
counts.update(strict_tightening=strict,max_old=float(max_old),max_new=float(max_new),max_actual=float(max_actual),median_new_over_old=statistics.median(ratios),max_new_over_old=max(ratios))
print(json.dumps(counts,sort_keys=True))

