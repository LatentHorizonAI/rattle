#!/usr/bin/env python3
"""Independent degree-two rational source, bounded trace and recurrence audit."""
import hashlib,json,re,sys,pathlib
from fractions import Fraction as F
from math import gcd
P=pathlib.Path(sys.argv[1]);pins={'bostan_rat.rt':'b22162b373ee0304f617fe925406c953463e89105398f38945b6d296b7b7e1f7','frames.json':'68737e4929263e7962c0f636e7e61783b370b709e9eb68b65a1c1db12b784566','targeted.json':'495a3c8e68af3113d684dd95496fac720537559026082ffe1a1a91d73827ffa4','Invariants.antt':'b52ab2efb665bd248442fedf351dde90401b67d137b913538659fa16ee66c8f2'}
for n,h in pins.items():assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
s=(P/'bostan_rat.rt').read_text();s=s[s.index('fn coefficient('):s.index('fn main(',s.index('fn coefficient('))]
M=(1<<128)-1;B=65536
def fields(p):return [p+t+str(i) for t in 'nd' for i in range(8)]
def rcall(op,a,b,asig=None,bsig=None):
    return ','.join([str(op),asig or a+'s',bsig or b+'s']+fields(a)+fields(b))
calls=[(5,'ap0','aq0'),(5,'ap1','aq0'),(5,'ap2','aq0'),(5,'aq1','aq0'),(5,'aq2','aq0'),
       (4,'q1','q1'),(4,'q2','q2'),(2,'q2','q2'),(3,'tw','qq'),
       (4,'p1','q1'),(4,'p0','q2'),(4,'p2','q2'),(3,'p2','b'),(2,'t','c'),
       (4,'p0','q1'),(4,'p2','q1'),(4,'p1','q2'),(3,'p1','a',None,'aas'),(3,'e','d')]
actual=re.findall(r'=rational\(([^)]+)\);if [a-z0-9]+!=1\{return reject_rat\(\);\}',s)
assert actual==[rcall(*c) for c in calls],(len(actual),len(calls))
for dest,src in [('p1','u'),('p2','f'),('p0','v'),('p1','w'),('p2','z'),('q1','nq1'),('q2','rr')]:
    expected=';'.join([dest+'s='+src+'s']+[a+'='+b for a,b in zip(fields(dest),fields(src))])+';'
    assert expected in s
assert 'while k>0 {' in s and 'if odd_index(k)==0 {' in s and 'k=next_index(k);' in s
assert 'normalize('+','.join(['p0s']+fields('p0'))+')' in s
def mag(raw):return sum(int.from_bytes(raw[i:i+2],'big')*B**(i//2) for i in range(0,16,2))
def parse(raw):
    if len(raw)!=212:return None
    n=int.from_bytes(raw[:8],'big');v=[]
    for a in range(8,212,34):
        w=raw[a:a+34];u,d=mag(w[1:17]),mag(w[18:34])
        if w[0]>1 or w[17] or not d or (w[0] and not u):return None
        v.append(F(-u if w[0] else u,d))
    if not v[3]:return None
    return n,v[:3],v[3:]
def pack(x):
    def m(z):return b''.join(((z//B**i)%B).to_bytes(2,'big') for i in range(8))
    return (b'\x01'+bytes([x<0])+m(abs(x.numerator))+b'\x00'+m(x.denominator)).hex()
def fit(x):return abs(x.numerator)<=M and x.denominator<=M
def fmag(x):return abs(x)<=M
class Reject(Exception):pass
def op(a,b,mode):
    if mode==5 and not b:raise Reject
    an,ad,bn,bd=a.numerator,a.denominator,b.numerator,b.denominator
    if mode in (2,3):
        if mode==3:bn=-bn
        g=gcd(ad,bd);x,y=ad//g,bd//g;u,v=an*y,bn*x;z=u+v
        if not all(map(fmag,[u,v,z])):raise Reject
        if not z:return F(0)
        h=gcd(abs(z),g);n,den=z//h,x*(bd//h)
    else:
        if mode==5:bn,bd=(bd if bn>0 else -bd),abs(bn)
        if not an or not bn:return F(0)
        g,h=gcd(abs(an),bd),gcd(abs(bn),ad);n,den=(an//g)*(bn//h),(ad//h)*(bd//g)
    if not fmag(n) or not fmag(den):raise Reject
    out=F(n,den);expr=a+b if mode==2 else a-b if mode==3 else a*b if mode==4 else a/b
    assert out==expr and fit(out)
    return out
def bounded(n,p,q):
    try:
        p=[op(x,q[0],5) for x in p];q=[F(1),op(q[1],q[0],5),op(q[2],q[0],5)]
        steps=0
        while n:
            a,b,c=p;x,y=q[1:]
            x2=op(x,x,4);y2=op(y,y,4);twice=op(y,y,2);qnew=op(twice,x2,3)
            if n%2==0:
                t=op(b,x,4);u=op(a,y,4);high=op(c,y,4)
                s=op(c,t,3);mid=op(s,u,2);p=[a,mid,high]
            else:
                t=op(a,x,4);u=op(c,x,4);v=op(b,y,4)
                p=[op(b,t,3),op(v,u,3),F(0)]
            q=[F(1),qnew,y2];n//=2;steps+=1
        return p[0],steps
    except Reject:return None,0
# Reference independent of repeated parity extraction. Cancel common
# polynomial factors first, then use a generic recurrence or matrix power.
def trim(p):
    p=list(p)
    while p and not p[-1]:p.pop()
    return p
def polydiv(a,b):
    a=trim(a);b=trim(b);assert b
    out=[F(0)]*max(0,len(a)-len(b)+1)
    while len(a)>=len(b):
        k=len(a)-len(b);t=a[-1]/b[-1];out[k]=t
        for j,v in enumerate(b):a[k+j]-=t*v
        a=trim(a)
    return trim(out),a
def cancel(p,q):
    a,b=trim(p),trim(q)
    if not a:return [],[F(1)]
    while b:a,b=b,polydiv(a,b)[1]
    g=[x/a[-1] for x in a]
    pp,pr=polydiv(p,g);qq,qr=polydiv(q,g);assert not pr and not qr and qq[0]
    return pp,qq
def recurrence(p,q,n):
    a=[]
    for k in range(n+1):
        v=(p[k] if k<len(p) else 0)-sum(q[j]*a[k-j] for j in range(1,min(k+1,len(q))))
        a.append(v/q[0])
    return a
def mv(A,v):return [sum(x*y for x,y in zip(row,v)) for row in A]
def mm(A,B):return [[sum(x*y for x,y in zip(row,c)) for c in zip(*B)] for row in A]
def independent(n,p,q):
    p,q=cancel(p,q);d=len(q)-1
    if d==0:return (p[n] if n<len(p) else F(0))/q[0]
    t=max(len(p)-1,d-1)
    if n<=t:return recurrence(p,q,n)[n]
    v=recurrence(p,q,t)[::-1][:d]
    A=[[-q[j+1]/q[0] for j in range(d)]]+[[F(int(i-1==j)) for j in range(d)] for i in range(1,d)]
    k=n-t
    while k:
        if k&1:v=mv(A,v)
        k>>=1
        if k:A=mm(A,A)
        assert all(abs(z.numerator).bit_length()<16384 and z.denominator.bit_length()<16384 for z in v+[x for row in A for x in row])
    return v[0]
rows=json.loads((P/'frames.json').read_bytes())+json.loads((P/'targeted.json').read_bytes())['records']
assert len({r['frame'] for r in rows})==len(rows)
count={k:0 for k in ('accepted','invalid','representable_reject','nonrepresentable')};rec=large=steps=0;maxn=0
for row in rows:
    raw=bytes.fromhex(row['frame']);parsed=parse(raw)
    if parsed is None:
        assert row['observed']=='00' and row['rc']==0;count['invalid']+=1;continue
    n,p,q=parsed;expected=independent(n,p,q)
    assert expected==F(row['expected']) and fit(expected)==row['final_fits'],row
    if n<=130:assert expected==recurrence(p,q,n)[n];rec+=1
    else:large+=1
    out,k=bounded(n,p,q)
    if out is None:
        count['representable_reject' if fit(expected) else 'nonrepresentable']+=1
        assert row['observed']=='00',(row,expected)
    else:
        count['accepted']+=1;steps+=k;maxn=max(maxn,n)
        assert out==expected and pack(out)==row['observed'] and k==n.bit_length(),(row,out,expected)
    assert row['rc']==0
sem=P/'semantic.json'
if not sem.exists():sem=P/'release'/'semantic.json'
assert hashlib.sha256(sem.read_bytes()).hexdigest()=='58cc00e465cc59dac241d3133b367de27d6f9664607db31ac6898944c6714890'
mu=json.loads(sem.read_bytes());n,p,q=parse(bytes.fromhex(mu['frame']));assert independent(n,p,q)==1 and pack(F(1))==mu['expected'] and pack(F(-1))==mu['mutant']
print(json.dumps(dict(frames=len(rows),classification=count,direct_small_recurrence=rec,large_matrix_or_polynomial=large,successful_halving_steps=steps,max_accepted_index=maxn,source_rational_calls=len(calls),source_assignment_groups=7,semantic_odd_sign_counterexample_rejected=1),sort_keys=True))

