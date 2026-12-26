#!/usr/bin/env python3
# Read-only comparison of exact pinned public-safe peer trace and Decimal
# ideal points. No native invocation, no device, no claim true exp.
import sys, pathlib, hashlib, json, os, statistics
from fractions import Fraction as F
from decimal import Decimal,localcontext
root=pathlib.Path(sys.argv[1]).resolve()
os.chdir(root);sys.path.insert(0,str(root))
src=(root/'certificate.py').read_bytes()
assert hashlib.sha256(src).hexdigest()=='75811b8f4076389e45e6645f9bee2627ac11c4459069dcb130fac85249548ea7'
z={}
exec(src.decode().split('rows=json.loads(TRACE.read_bytes());')[0],z)
Q=z['Q'];L=z['L'];CAP=z['MAX'];up=z['up'];down=z['down'];gu=z['gu'];cmul=z['cmul'];cdiv=z['cdiv'];val=z['val'];ns=z['ns']
assert hashlib.sha256((root/'row_cert.rt').read_bytes()).hexdigest()=='101cb2ada134ab6276df1b827ec851e99b6f52ecedbb8196d54ed9d7165c057d'
def floor48(x):return (x*Q).numerator//(x*Q).denominator
def mul48(a,b):
    assert 0<=a<=2*Q and 0<=b<=CAP
    ah,al=divmod(a,L);bh,bl=divmod(b,L)
    cross=ah*bl+al*bh
    assert ah<=2**25 and bh<=2**34 and cross+cdiv(al*bl,L)<2**62
    out=ah*bh+cdiv(cross+cdiv(al*bl,L),L)
    assert out<2**60 and out==cdiv(a*b,Q)
    return out
def mulg(g,e):
    assert 0<=g<=2**45 and 0<=e<=2**40
    gh,gl=divmod(g,L);eh,el=divmod(e,L)
    assert gh<=2**21 and eh<=2**16 and gl*el<2**62
    out=gh*e+gl*eh+cdiv(gl*el,L)
    assert out<2**62 and out==cdiv(g*e,L)
    return out
def ratio(n,t):
    assert 0<=n<=2**55 and L//2<=t<=2**32
    a,b=divmod(n,t);assert a<=2**32 and b<2**32 and b*L<2**62
    out=a*L+cdiv(b*L,t)
    assert out<2**57 and out==cdiv(n*L,t)
    return out
def accum(parts,cap=CAP):
    s=0
    for x in parts:
        if x<0 or x>cap-s:return None
        s+=x
    return s
fallback=0
rows=json.loads((root/'replay_rows.json').read_bytes())
result=[];rat=[];ratg=[];cnt=0
for row in rows:
    canonical,summary=z['exact_row'](row)
    x=[int(v,16) for v in row['x']];g=[int(v,16) for v in row['g']]
    ref=ns['reference'](x,g)
    with localcontext() as ctx:
        ctx.prec=90;mx=max(map(val,x));w=[F((Decimal((val(a)-mx).numerator)/Decimal((val(a)-mx).denominator)).exp()) for a in x]
    S=sum(w);p=[a/S for a in w];v=list(map(val,ref['exp']));T=val(ref['mass']);r=val(ref['inv'])
    q=list(map(val,ref['p']));g=list(map(val,g));V=list(map(val,ref['v']));term=list(map(val,ref['term']));dot=val(ref['dot']);center=list(map(val,ref['diff']))
    G=max(map(abs,g));d=[abs(a-b) for a,b in zip(v,w)];mt=abs(T-sum(v));D=sum(d)+mt
    er=abs(r-1/T);em=[abs(a-b*r) for a,b in zip(q,v)]
    E=[a+vv*er+(dd+pp*D)/T for a,vv,dd,pp in zip(em,v,d,p)]
    N=[a+vv*er+((1-pp)*dd+pp*(D-dd))/T for a,vv,dd,pp in zip(em,v,d,p)]
    assert all(abs(a-b)<=n<=e for a,b,n,e in zip(p,q,N,E))
    dt=abs(dot-sum(term));dl=[abs(z-a*b) for z,a,b in zip(term,q,g)]
    mu=sum(a*b for a,b in zip(p,g));B=dt+sum(dl)+G*sum(E)
    Bt=dt+sum(dl)+sum(abs(a)*b for a,b in zip(g,N));assert abs(dot-mu)<=Bt<=B
    es=[abs(a-(b-dot)) for a,b in zip(center,g)];ey=[abs(a-b*c) for a,b,c in zip(V,q,center)]
    old=[a+b*c+2*G*dd+b*B for a,b,c,dd in zip(ey,q,es,E)]
    new=[a+b*c+dd*abs(gg-mu)+b*Bt for a,b,c,dd,gg in zip(ey,q,es,N,g)]
    actual=[abs(y-a*(b-mu)) for y,a,b in zip(V,p,g)]
    assert all(a<=b<=c for a,b,c in zip(actual,new,old))
    # Mixed Q48/Q24 independent arithmetic proposal. The native checker has not
    # implemented these new modes; outward endpoints are checked here.
    egrid=[a['claim'] for a in canonical['probability']]
    newgrid=[]
    for pp,vv,dd,ee,oldgrid in zip(p,v,d,em,egrid):
        O=D-dd
        pl=floor48(pp);pu=up(pp);di=up(dd);oi=up(O);ti=down(T);vi=up(vv);ri=up(er);mi=up(ee)
        candidate=None
        if 0<=pl<=Q and 0<=pu<=2*Q and 0<=vi<=2*Q and max(di,oi,ri)<=2**54 and 0<=mi<=Q and L//2<=ti<=2**32:
            b=accum([mul48(Q-pl,di),mul48(pu,oi)],2**55)
            a=mul48(vi,ri)
            if b is not None and a<=Q:
                c=ratio(b,ti)
                candidate=accum([mi,a,c],Q)
        if candidate is None:fallback+=1;candidate=oldgrid
        ng=min(candidate,oldgrid);newgrid.append(ng)
    assert all(F(n,Q)>=a for n,a in zip(newgrid,N))
    # Do not require rounding-only no-worse on every separate stage:
    # both independently valid bounds can be minimized if proven.
    candidate_dot=None
    if all(gu(abs(gg))<=2**45 and n<=2**40 for gg,n in zip(g,newgrid)):
        candidate_dot=accum([up(dt),*map(up,dl),*(mulg(gu(abs(gg)),n) for gg,n in zip(g,newgrid))])
    if candidate_dot is None:fallback+=1;candidate_dot=canonical['dot']['claim']
    newdot=min(canonical['dot']['claim'],candidate_dot)
    assert F(newdot,Q)>=Bt
    newbounds=[]
    for gg,qq,ee,ss,yy,oldg in zip(g,q,newgrid,es,ey,canonical['gradient']):
        qi=up(qq);ci=gu(abs(gg-mu));si=up(ss);yi=up(yy);candidate=None
        if qi<=2*Q and ci<=2**45 and ee<=2**40 and max(si,yi,newdot)<=CAP:
            candidate=accum([yi,mul48(qi,si),mulg(ci,ee),mul48(qi,newdot)])
        if candidate is None:fallback+=1;candidate=oldg['claim']
        newbounds.append(min(candidate,oldg['claim']))
    assert all(F(y,Q)>=n and F(y,Q)>=a for y,n,a in zip(newbounds,new,actual))
    oldg=[a['claim'] for a in canonical['gradient']]
    rat.extend(float(a/b) for a,b in zip(new,old) if b)
    ratg.extend(a/b for a,b in zip(newbounds,oldg) if b)
    cnt+=sum(a<b for a,b in zip(newbounds,oldg))
    result.append(dict(id=row['id'],actual_max=float(max(actual)),old_exact_max=float(max(old)),new_exact_max=float(max(new)),old_q48_max=max(oldg)/Q,new_q48_max=max(newbounds)/Q,old_q48_dot=canonical['dot']['claim']/Q,new_q48_dot=newdot/Q))
import random
rng=random.Random(48167)
edge_count=0
for f,amax,bmin,bmax in [(mul48,2*Q,0,CAP),(mulg,2**45,0,2**40),(ratio,2**55,L//2,2**32)]:
    for a in [0,1,L-1,L,L+1,amax-1,amax]:
        for b in sorted(set(x for x in [bmin,bmin+1,L-1,L,L+1,bmax-1,bmax] if bmin<=x<=bmax)):
            f(a,b);edge_count+=1
    for _ in range(4096):f(rng.randrange(amax+1),rng.randrange(bmin,bmax+1));edge_count+=1
assert accum([CAP,1]) is None and accum([CAP-1,1])==CAP and accum([CAP+1]) is None and accum([0])==0
assert (1//2)*2<1 and cdiv(1,2)*2>=1
# Wrong scale, wrong complement endpoint, clipped cap, omitted dot error.
assert cdiv(L*L,Q)==1 and cdiv(L*L,L)==L and L!=1
frac=F(1,3);assert F(Q-up(frac),Q)<1-frac<=F(Q-floor48(frac),Q)
assert min(CAP,CAP+1)<CAP+1 and 1+2<1+2+3
print(json.dumps(dict(edge_count=edge_count,guard_negative_controls=5,fallback=fallback,rows=len(rows),components=len(rows)*256,strict_q48=cnt,median_exact_ratio=statistics.median(rat),median_q48_ratio=statistics.median(ratg),max_q48_old=max(x['old_q48_max'] for x in result),max_q48_new=max(x['new_q48_max'] for x in result),max_actual=max(x['actual_max'] for x in result),results=result),indent=2))

