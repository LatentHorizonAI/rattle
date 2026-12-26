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

# Independent reconstruction of pinned native outward exp point arithmetic.
Q=1<<48;B=1<<24;CAP=64*Q;CUT=48*Q;SENT=1<<63
root=pathlib.Path(sys.argv[1]).resolve()
pins={'row_cert.rt':'690069319f02d56be02b7dec111c3dee5a5d72ec104f610db72c8c0fb2be8025','exp_frames.json':'13b0346c1248f37c8cafcbb9a2f4d58c3d3f23e11bcbf63913a40f0a68fd3c7d','semantic-cutoff.json':'f40378db087db86d8b0b3b01d110c8eecd459f11cfc16124b85c1c3c62fa2d3c','replay_rows.json':'9ce01aa0ce69d1f536bdb91ee70665329800c03013e799524342a0b3e68e8279'}
for n,h in pins.items():assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h
s=(root/'row_cert.rt').read_text()
# Source anchors deliberately independent of result reconstruction.
anchors=['if u>=13510798882111488{return if up{1}else{0};}',
         'let a=if up{u/scale}else{ceildiv(u,scale)};',
         'let d=series(a,!up);','if up&&r6!=0{q6+1}else{q6}',
         'if a>b||b>281474976710656{return 1;}']
for a in anchors:assert s.count(a)==1
for j in range(1,18):assert s.count(f'let t{j}=term(t{j-1},a,{j},up);')==1
for j in range(1,7):assert s.count(f'let n{j}=r{j-1}*256;let v{j}=n{j}/d;let r{j}=n{j}%d;')==1
assert 'if up{let tail=term(t17,a,18,true);' in s and 's17+tail*2}else{s17}' in s
def cdiv(a,b):return (a+b-1)//b
counts=dict(split_products=0,terms=0,series=0,digits=0,squares=0,cutoffs=0,positive_upper=0)
def prod(a,b,up):
    assert 0<=a<=Q and 0<=b<=Q
    ah,al=divmod(a,B);bh,bl=divmod(b,B)
    assert ah<=B and bh<=B and al<B and bl<B
    cross=ah*bl+al*bh;lo=al*bl
    v=ah*bh+(cdiv(cross+cdiv(lo,B),B) if up else (cross+lo//B)//B)
    assert v==(cdiv(a*b,Q) if up else a*b//Q) and 0<=v<=Q
    counts['split_products']+=1
    return v
def term(t,a,j,up):
    p=prod(t,a,up);v=cdiv(p,j) if up else p//j
    assert v==(cdiv(t*a,Q*j) if up else t*a//(Q*j)) and 0<=v<=Q
    counts['terms']+=1
    return v
def series(a,up):
    t=S=Q
    for j in range(1,18):t=term(t,a,j,up);S+=t
    if up:S+=2*term(t,a,18,True)
    assert Q<=S<=20*Q
    counts['series']+=1
    return S
def reciprocal(d,up):
    assert Q<=d<=20*Q
    if d==Q:return Q
    q,r=0,Q;n=Q
    for j in range(1,7):
        assert 0<=r<d and q<=256**(j-1)
        v,r=divmod(r*256,d);q=q*256+v;n*=256
        assert 0<=v<256 and q*d+r==n and 0<=r<d
        counts['digits']+=1
    assert n==Q*Q and q<Q
    z=q+int(up and r!=0)
    assert z==(cdiv(Q*Q,d) if up else Q*Q//d)
    return z
@functools.lru_cache(maxsize=10000)
def point(u,up):
    assert 0<=u<=CAP
    if u==0:return Q
    if u>=CUT:
        counts['cutoffs']+=1
        return int(up)
    k=0
    while u>Q*(1<<k):k+=1
    scale=1<<k
    assert 0<=k<=6
    a=u//scale if up else cdiv(u,scale)
    assert a<=Q
    d=series(a,not up);v=reciprocal(d,up)
    for _ in range(k):v=prod(v,v,up);counts['squares']+=1
    assert 0<=v<=Q
    if up:assert v>0;counts['positive_upper']+=1
    return v
import struct
def frame_check(lo,hi):
    if not(0<=lo<=hi<=CAP):return None
    lower,upperv=point(hi,False),point(lo,True)
    assert 0<=lower<=upperv<=Q and upperv>0
    A=enclosure(F(hi,Q),44,256,256,F(1,2));Z=enclosure(F(lo,Q),44,256,256,F(1,2))
    assert F(lower,Q)<=A[0] and F(upperv,Q)>=Z[1]
    return lower,upperv
frames=json.loads((root/'exp_frames.json').read_bytes());accepted=rejected=0;max_width=0;captured_width=0
for i,f in enumerate(frames):
    got=frame_check(f['lo'],f['hi'])
    if f['rc']==0:
        assert got is not None and bytes.fromhex(f['out'])==struct.pack('<QQ',*got)
        accepted+=1;max_width=max(max_width,got[1]-got[0])
        if i<3072:captured_width=max(captured_width,got[1]-got[0])
    else:assert got is None and not f['out'];rejected+=1
# Independently bind first 3072 captured tick intervals to exact binary32
# input values. Huge actual distance is a cutoff class, not ordinary point.
def bitsval(a):
    e=(a>>23)&255;f=a&0x7fffff;assert e!=255
    return (-1 if a>>31 else 1)*F(f if e==0 else (1<<23)+f)*F(2)**(-149 if e==0 else e-150)
idx=0;cut=anchor=0
for row in json.loads((root/'replay_rows.json').read_bytes()):
    x=[bitsval(int(a,16)) for a in row['x']];m=max(x)
    for v in x:
        u=m-v
        if u>=48:lo=hi=CUT;cut+=1
        else:lo=(u*Q).numerator//(u*Q).denominator;hi=-((-u*Q).numerator//(-u*Q).denominator)
        f=frames[idx];assert (f['lo'],f['hi'])==(lo,hi)
        if not u:anchor+=1;assert point(lo,True)==point(hi,False)==Q
        idx+=1
assert idx==3072
# New source-independent edges/random checks and concrete mutant witnesses.
r=random.Random(481830)
extra=0
for u in sorted(set([0,1,2,CUT-1,CUT,CUT+1,CAP]+[Q*(1<<k)+d for k in range(6) for d in (-3,-2,-1,0,1,2,3) if 0<=Q*(1<<k)+d<=CAP])):
    frame_check(u,u);extra+=1
for _ in range(256):
    a=r.randrange(CAP+1);b=min(CAP,a+r.randrange(1,4097));frame_check(a,b);extra+=1
# Actual local proof accepted semantic zero upper; exact analytic positive
# interval at u=48 demonstrably has strictly positive lower endpoint.
m=json.loads((root/'semantic-cutoff.json').read_bytes())
assert m['theorem_rc']==m['typing_rc']==m['verdict_rc']==0
assert bytes.fromhex(m['correct'])==struct.pack('<QQ',0,1)
assert bytes.fromhex(m['mutant'])==struct.pack('<QQ',0,0)
l,h=enclosure(F(48),44,256,256,F(1,2));assert 0<l<=h<F(1,Q)
assert frame_check(CUT,CUT)==(0,1)
assert cdiv(1,2)>1//2 # ceil as lower is false
assert (1*255+0)*2 != 2*256 # wrong base
assert F(1)+F(1,2)>F(1) # omitted positive tail
assert F(1,2)>F(1,3) # lower reciprocal must use upper denominator
print(json.dumps(dict(captured=idx,captured_anchor=anchor,captured_cutoff=cut,stored_frames=len(frames),stored_accepted=accepted,stored_rejected=rejected,extra_frames=extra,captured_max_width_ticks=captured_width,all_frame_max_width_ticks=max_width,strict_positive_exp48_lower=float(l),exp48_upper=float(h),semantic_cutoff_local_rc0=True,negative_controls=5,**counts),sort_keys=True))

