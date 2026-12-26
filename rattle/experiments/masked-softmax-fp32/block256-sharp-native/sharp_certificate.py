#!/usr/bin/env python3
# Read-only comparison of exact pinned public-safe peer trace and Decimal
# ideal points. No native invocation, no device, no claim true exp.
import sys, pathlib, hashlib, json, os, statistics
from fractions import Fraction as F
from decimal import Decimal,localcontext
root=pathlib.Path('.').resolve()
os.chdir(root);sys.path.insert(0,str(root))
src=(root/'certificate.py').read_bytes()
assert hashlib.sha256(src).hexdigest()=='75811b8f4076389e45e6645f9bee2627ac11c4459069dcb130fac85249548ea7'
z={}
exec(src.decode().split('rows=json.loads(TRACE.read_bytes());')[0],z)
Q=z['Q'];L=z['L'];CAP=z['MAX'];up=z['up'];down=z['down'];gu=z['gu'];cmul=z['cmul'];cdiv=z['cdiv'];val=z['val'];ns=z['ns']
assert hashlib.sha256((root/'SharpGrid.antt').read_bytes()).hexdigest()=='39bf9a8e8c5e0af43fa51cd09fa164cbc8791e2468fb0c47f809bebff9de7cc2'
assert hashlib.sha256((root/'prior_certificates.json').read_bytes()).hexdigest()=='4a6dabdd22c2308772cae26793e5061a12ce88c9c996b6ff4c6dfbe357a2997d'
prior=json.loads((root/'prior_certificates.json').read_bytes())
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
import subprocess,struct
frames=[]
def fit_sharp(m,a):
    if m==3:
        S,T,v,pl,pu,d,O,er,em=a
        if not(0<S<=2**32 and L//2<=T<=2**32 and 0<=v<=2*Q and 0<=pl<=pu<=Q and all(0<=x<=2**54 for x in [d,O,er]) and 0<=em<=Q):return None
        vterm=cdiv(v*er,Q);x=cdiv((Q-pl)*d,Q);y=cdiv(pu*O,Q)
        if vterm>Q or x>2**54 or y>2**54:return None
        result=em+vterm+cdiv((x+y)*L,T)
        return result if result<=Q else None
    if m==4:
        H,E,acc=a
        if not(0<=H<=2**45 and 0<=E<=2**40 and 0<=acc<=CAP):return None
        result=acc+cdiv(H*E,L)
        return result if result<=CAP else None
    if m==5:
        C,q,E,D,es,em=a
        if not(0<=C<=2**45 and 0<=q<=2*Q and 0<=E<=2**40 and all(0<=x<=CAP for x in [D,es,em])):return None
        result=em+cdiv(q*es,Q)+cdiv(C*E,L)+cdiv(q*D,Q)
        return result if result<=CAP else None
    raise ValueError(m)
def native(m,a,claim=CAP):
    result=fit_sharp(m,a)
    ok=result is not None and 0<=claim<=CAP and result<=claim
    raw=bytes([m])+b''.join(struct.pack('>Q',x%2**64) for x in a+[claim])
    r=subprocess.run(['./row_cert.elf'],input=raw,capture_output=True,timeout=2)
    assert (r.returncode==0)==ok and r.stdout==(struct.pack('<Q',result) if ok else b''),(m,a,claim,result,r.returncode,r.stdout.hex())
    frames.append({'m':m,'args':a,'claim':claim,'rc':r.returncode,'out':r.stdout.hex()})
    return result if ok else None
fallback=0
rows=json.loads((root/'replay_rows.json').read_bytes())
result=[];rat=[];ratg=[];cnt=0
for row in rows:
    canonical,summary=z['exact_row'](row)
    assert canonical==prior[row['id']]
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
        candidate=native(3,[down(S),ti,vi,pl,pu,di,oi,ri,mi])
        if candidate is None:fallback+=1;candidate=oldgrid
        ng=min(candidate,oldgrid);newgrid.append(ng)
    assert all(F(n,Q)>=a for n,a in zip(newgrid,N))
    # Do not require rounding-only no-worse on every separate stage:
    # both independently valid bounds can be minimized if proven.
    candidate_dot=accum([up(dt),*map(up,dl)])
    if candidate_dot is not None:
        for gg,n in zip(g,newgrid):
            candidate_dot=native(4,[gu(abs(gg)),n,candidate_dot])
            if candidate_dot is None:break
    if candidate_dot is None:fallback+=1;candidate_dot=canonical['dot']['claim']
    newdot=min(canonical['dot']['claim'],candidate_dot)
    assert F(newdot,Q)>=Bt
    newbounds=[]
    for gg,qq,ee,ss,yy,oldg in zip(g,q,newgrid,es,ey,canonical['gradient']):
        qi=up(qq);ci=gu(abs(gg-mu));si=up(ss);yi=up(yy)
        candidate=native(5,[ci,qi,ee,newdot,si,yi])
        if candidate is None:fallback+=1;candidate=oldg['claim']
        newbounds.append(min(candidate,oldg['claim']))
    assert all(F(y,Q)>=n and F(y,Q)>=a for y,n,a in zip(newbounds,new,actual))
    oldg=[a['claim'] for a in canonical['gradient']]
    rat.extend(float(a/b) for a,b in zip(new,old) if b)
    ratg.extend(a/b for a,b in zip(newbounds,oldg) if b)
    cnt+=sum(a<b for a,b in zip(newbounds,oldg))
    result.append(dict(id=row['id'],actual_max=float(max(actual)),old_exact_max=float(max(old)),new_exact_max=float(max(new)),old_q48_max=max(oldg)/Q,new_q48_max=max(newbounds)/Q,old_q48_dot=canonical['dot']['claim']/Q,new_q48_dot=newdot/Q))
primary=len(frames)
import random
rng=random.Random(48167)
for k in range(300):
    m=3+k%3
    if m==3:
        pl=rng.randrange(Q+1);pu=rng.randrange(pl,Q+1)
        a=[rng.choice([1,L,2**32]),rng.choice([L//2,L,2**32]),rng.randrange(2*Q+1),pl,pu,rng.randrange(Q//8),rng.randrange(Q//8),rng.randrange(Q//8),rng.randrange(Q//8)]
    elif m==4:a=[rng.randrange(2**45+1),rng.randrange(2**40+1),rng.randrange(CAP+1)]
    else:a=[rng.randrange(2**45+1),rng.randrange(2*Q+1),rng.randrange(2**40+1),rng.randrange(2**56),rng.randrange(2**56),rng.randrange(2**56)]
    out=native(m,a)
    if out is not None and out>0:assert native(m,a,out-1) is None
# Explicit boundary/rejection controls; no clipping/fallback inside the native arithmetic operations.
for m,a,ok in [(3,[0,L,0,0,0,0,0,0,0],False),(3,[1,L//2-1,0,0,0,0,0,0,0],False),(3,[1,L,0,Q+1,Q+1,0,0,0,0],False),(3,[1,L,0,Q,0,0,0,0,0],False),(3,[1,L,0,0,Q,-1,0,0,0],False),(3,[1,L,0,0,0,0,2**54+1,0,0],False),(4,[0,0,CAP],True),(4,[L,1,CAP],False),(4,[2**45+1,0,0],False),(4,[0,2**40+1,0],False),(5,[0,0,0,0,0,CAP],True),(5,[0,0,0,0,0,CAP+1],False),(5,[0,Q,0,CAP,0,1],False),(5,[2**45+1,0,0,0,0,0],False)]:
    assert (native(m,a) is not None)==ok
malformed=[]
for raw in [b'',b'\x03',b'\x04'+b'\0'*31,b'\x05'+b'\0'*55,b'\xff',b'\x04'+b'\0'*33]:
    r=subprocess.run(['./row_cert.elf'],input=raw,capture_output=True,timeout=2);assert r.returncode!=0 and not r.stdout;malformed.append(hashlib.sha256(raw).hexdigest())
raw=json.dumps(frames,separators=(',',':')).encode();(root/'sharp_frames.json').write_bytes(raw)
print(json.dumps(dict(primary=primary,total_frames=len(frames),accepted=sum(f['rc']==0 for f in frames),rejected=sum(f['rc']!=0 for f in frames),malformed=malformed,frame_sha256=hashlib.sha256(raw).hexdigest(),fallback=fallback,rows=len(rows),components=len(rows)*256,strict_q48=cnt,median_exact_ratio=statistics.median(rat),median_q48_ratio=statistics.median(ratg),max_q48_old=max(x['old_q48_max'] for x in result),max_q48_new=max(x['new_q48_max'] for x in result),max_actual=max(x['actual_max'] for x in result),results=result),indent=2))
