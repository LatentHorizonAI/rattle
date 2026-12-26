#!/usr/bin/env python3
# Exact rational exp enclosure; standard real exp facts are stated in README.
# No Decimal point is used as a truth oracle. The independent narrower interval
# uses a different reduction threshold, term count and dyadic grid.
from fractions import Fraction as F
import json,random,pathlib,hashlib,sys,os,functools
def lower(x,grid):return F((x*grid).numerator//(x*grid).denominator,grid)
def upper(x,grid):return -lower(-x,grid)
def positive_series(x,n):
    assert 0<=x<=1 and n>=1
    t=F(1);s=F(0)
    for k in range(n):
        s+=t;t=t*x/(k+1)
    return s,s+2*t
@functools.lru_cache(maxsize=10000)
def enclosure(u,n=40,bits=224,cutoff=224,threshold=F(1)):
    assert u>=0
    if not u:return F(1),F(1)
    if u>=cutoff:return F(0),F(1,1<<cutoff)
    k=0;x=u
    while x>threshold:x/=2;k+=1
    assert x*(1<<k)==u
    l,h=positive_series(x,n)
    grid=1<<bits
    l=lower(l,grid);h=upper(h,grid)
    for _ in range(k):
        l=lower(l*l,grid);h=upper(h*h,grid)
    assert 0<l<=h
    return lower(1/h,grid),upper(1/l,grid)
def second(u):
    return enclosure(u,56,320,320,F(1,2))
def check(u):
    l,h=enclosure(u);ll,hh=second(u)
    assert 0<=l<=h<=1 and 0<=ll<=hh<=1
    assert max(l,ll)<=min(h,hh)
    return l,h
r=random.Random(20261227)
edge=[F(0),F(1,2**149),F(1,2**126),F(1),F(1)-F(1,2**23),F(1)+F(1,2**23),F(2),F(16),F(32),F(64),F(128),F(223),F(224),F(225),F(320),F(2**127),F(2**128-1)]
edge += [F(r.randrange(0,2**24),2**r.randrange(0,25)) for _ in range(384)]
for x in edge:check(x)
# Independently calculate longer positive Taylor prefixes, not the same bound.
# Every finite extension must lie inside the proven finite enclosure.
tails=0
for _ in range(512):
    x=F(r.randrange(0,2**12+1),2**12);n=r.randrange(1,20);m=r.randrange(0,30)
    lo,hi=positive_series(x,n)
    import math
    exact=sum((x**k/F(math.factorial(k)) for k in range(n+m)),F(0))
    assert lo<=exact<=hi
    tails+=1
# Concrete false controls, matching the theorems' erroneous changes.
assert F(1)+F(1,2)>1 # tail t only fails
assert F(2)/2>F(1,2) # x<=2 is not valid half ratio at k=1
assert F(1,3)<F(1,2) # reciprocal reverses
assert F(1,2)>F(1,4) # unjustified extra cutoff exponent
# Confirm no analytic source is silently substituted. The pinned prior
# software replay supplies exact observed dyadic arithmetic/SFU surrogate.
root=pathlib.Path(sys.argv[1]).resolve()
os.chdir(root);sys.path.insert(0,str(root))
pins={'prior_replay.py':'d42ac21e4f09dbe7b7e681dc7572186bb6034aa4820ef543d1e4dda18b232885','fp32.py':'7a2e2e8c028d55dfae4945e9eac2a4d9a312aacae983f7f7267ad7cb54c8baad','replay_rows.json':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279'}
for n,h in pins.items():assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h
z={}
exec((root/'prior_replay.py').read_text().split('rng=random.Random(25688);rows=[]')[0],z)
from fp32 import val
def pure(op,a,b,allow_inf=False):
    assert len(a)==len(b)==256 and all(map(z['finite'],a+b))
    out=[z['ops'][op](x,y) for x,y in zip(a,b)]
    assert allow_inf or all(map(z['finite'],out))
    return out
z['native']=pure
def mul_interval(a,b):
    v=[x*y for x in a for y in b];return min(v),max(v)
def norm_intervals(weights):
    Slo=sum(a for a,b in weights);Shi=sum(b for a,b in weights)
    assert Slo>=1 and Shi>=Slo
    out=[]
    # Complement-aware interval: p_i increases with own w, decreases
    # with other mass. Mass endpoints include strict max anchor.
    for a,b in weights:
        others_lo=Slo-a;others_hi=Shi-b
        denlo=a+others_hi;denhi=b+others_lo
        assert denlo>0 and denhi>0
        out.append((a/denlo,b/denhi))
    return out,Slo,Shi
def absdist(ob,iv):return max(abs(ob-iv[0]),abs(ob-iv[1]))
rows=json.loads((root/'replay_rows.json').read_bytes());rs=[];count=0;anchors=0;cut=0
for row in rows:
    x=[int(v,16) for v in row['x']];gg=[int(v,16) for v in row['g']]
    ref=z['reference'](x,gg);act=z['replay'](x,gg,ref)
    assert row['replay']==json.loads(json.dumps(act))
    assert row['sfus']=={'EX2':z['bits'](ref['exp']),'RCP':z['hx'](ref['inv'])}
    xx=list(map(val,x));g=list(map(val,gg));M=max(xx);u=[M-v for v in xx]
    w=[check(t) for t in u];anchors+=sum(t==0 and b==(F(1),F(1)) for t,b in zip(u,w));cut+=sum(t>=224 for t in u)
    assert any(a==b==1 for a,b in w)
    pp,Slo,Shi=norm_intervals(w)
    mu_terms=[mul_interval(a,(b,b)) for a,b in zip(pp,g)]
    mu=(sum(a for a,b in mu_terms),sum(b for a,b in mu_terms))
    v=list(map(val,ref['exp']));T=val(ref['mass']);rec=val(ref['inv']);q=list(map(val,ref['p']))
    y=list(map(val,ref['v']));term=list(map(val,ref['term']));dot=val(ref['dot']);center=list(map(val,ref['diff']))
    assert T>0 and all(a>=0 for a in v+q)
    d=[absdist(a,b) for a,b in zip(v,w)];mass_tree=abs(T-sum(v));D=sum(d)+mass_tree
    er=abs(rec-1/T);em=[abs(a-b*rec) for a,b in zip(q,v)]
    E=[a+vv*er+((1-pl)*dd+ph*(D-dd))/T for a,vv,dd,(pl,ph) in zip(em,v,d,pp)]
    assert all(absdist(a,b)<=e for a,b,e in zip(q,pp,E))
    ed=abs(dot-sum(term))+sum(abs(t-a*b) for t,a,b in zip(term,q,g));Ddot=ed+sum(abs(a)*b for a,b in zip(g,E))
    assert absdist(dot,mu)<=Ddot
    final=[];direct=[];width=[]
    for pi,qi,gi,c,yi,e in zip(pp,q,g,center,y,E):
        ci=(gi-mu[1],gi-mu[0]);ci_abs=max(map(abs,ci))
        ideal_gradient=mul_interval(pi,ci)
        es=abs(c-(gi-dot));ey=abs(yi-qi*c)
        b=ey+qi*es+e*ci_abs+qi*Ddot
        # Direct interval evaluation has dependency loss; cannot require
        # its entire box to fit a tighter correlated theorem. Both remain
        # valid for true values. Intersect their independent certificates;
        # also verify the analytic interval and observed-centered theorem overlap.
        ai=(yi-b,yi+b);assert max(ai[0],ideal_gradient[0])<=min(ai[1],ideal_gradient[1])
        direct.append(absdist(yi,ideal_gradient));final.append(b);width.append(ideal_gradient[1]-ideal_gradient[0]);count+=1
    rs.append(dict(id=row['id'],max_conditional_real_exp_bound=float(max(final)),max_direct_interval_residual=float(max(direct)),max_gradient_interval_width=float(max(width)),mass_interval_width=float(Shi-Slo),max_raw_weight_interval_width=float(max(b-a for a,b in w))))
print(json.dumps(dict(analytic_assumptions=['real_exp_nonnegative_Taylor_supremum','exp_addition_law','exp_monotonicity','ordered_field_embedding'],finite_tail_cases=tails,independent_interval_cases=len(edge),false_controls=4,replay_rows=len(rows),components=count,exact_unit_anchors=anchors,tiny_cutoffs=cut,max_real_exp_bound=max(a['max_conditional_real_exp_bound'] for a in rs),max_direct_interval_residual=max(a['max_direct_interval_residual'] for a in rs),max_gradient_interval_width=max(a['max_gradient_interval_width'] for a in rs),results=rs),indent=2))

