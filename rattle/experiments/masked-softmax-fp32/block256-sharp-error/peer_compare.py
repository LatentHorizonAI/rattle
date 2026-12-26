#!/usr/bin/env python3
# Read-only comparison of exact pinned public-safe peer trace and Decimal
# ideal points. No native invocation, no device, no claim true exp.
import sys, pathlib, hashlib, json, os, statistics
from fractions import Fraction as F
from decimal import Decimal,localcontext
root=pathlib.Path(sys.argv[1]).resolve()
os.chdir(root);sys.path.insert(0,str(root))
src=(root/'certificate.py').read_bytes()
assert hashlib.sha256(src).hexdigest()=='3a415fff8cabad48d21acd8d8fba095c46b18cd957e0c2ad1a93b9ab63941a0e'
z={}
exec(src.decode().split('rows=json.loads(TRACE.read_bytes());')[0],z)
Q=z['Q'];up=z['up'];down=z['down'];cmul=z['cmul'];cdiv=z['cdiv'];val=z['val'];ns=z['ns']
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
    # Q24 independent arithmetic proposal. The native checker has not
    # implemented these new modes; outward endpoints are checked here.
    egrid=[a['claim'] for a in canonical['probability']]
    newgrid=[]
    for pp,vv,dd,ee,oldgrid in zip(p,v,d,em,egrid):
        O=D-dd
        b=cmul(Q-down(pp),up(dd))+cmul(up(pp),up(O))
        candidate=up(ee)+cmul(up(vv),up(er))+cdiv(b*Q,down(T))
        ng=min(candidate,oldgrid);newgrid.append(ng)
    assert all(F(n,Q)>=a for n,a in zip(newgrid,N))
    # Do not require rounding-only no-worse on every separate stage:
    # both independently valid bounds can be minimized if proven.
    newdot=min(canonical['dot']['claim'],sum(cmul(up(abs(gg)),n) for gg,n in zip(g,newgrid))+up(dt)+sum(map(up,dl)))
    assert F(newdot,Q)>=Bt
    newbounds=[]
    for gg,qq,ee,ss,yy,oldg in zip(g,q,newgrid,es,ey,canonical['gradient']):
        candidate=up(yy)+cmul(up(qq),up(ss))+cmul(up(abs(gg-mu)),ee)+cmul(up(qq),newdot)
        newbounds.append(min(candidate,oldg['claim']))
    assert all(F(y,Q)>=n and F(y,Q)>=a for y,n,a in zip(newbounds,new,actual))
    oldg=[a['claim'] for a in canonical['gradient']]
    rat.extend(float(a/b) for a,b in zip(new,old) if b)
    ratg.extend(a/b for a,b in zip(newbounds,oldg) if b)
    cnt+=sum(a<b for a,b in zip(newbounds,oldg))
    result.append(dict(id=row['id'],actual_max=float(max(actual)),old_exact_max=float(max(old)),new_exact_max=float(max(new)),old_q24_max=max(oldg)/Q,new_q24_max=max(newbounds)/Q,old_q24_dot=canonical['dot']['claim']/Q,new_q24_dot=newdot/Q))
print(json.dumps(dict(rows=len(rows),components=len(rows)*256,strict_q24=cnt,median_exact_ratio=statistics.median(rat),median_q24_ratio=statistics.median(ratg),max_q24_old=max(x['old_q24_max'] for x in result),max_q24_new=max(x['new_q24_max'] for x in result),max_actual=max(x['actual_max'] for x in result),results=result),indent=2))

