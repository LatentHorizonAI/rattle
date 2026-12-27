"""Inductive per-CTA obligations over mathematical integers and arrays, using Z3.
Every query checks feasibility first. No GPU is required.
"""
import json
from pathlib import Path
import hashlib
from typing import NamedTuple
import z3 as z

def intarr(s):
    return z.Array(s, z.IntSort(), z.IntSort())

class Machine(NamedTuple):
    q: object          # completed releases at barrier 0 in this CTA
    a: object          # per-thread pc: 0 ready, 1 loaded, 2 waiting
    w: object          # shared stores
    r: object          # retired exchanges, after global write
    x: object          # CTA-private shared memory
    l: object          # per-thread latch between load and global store
    y: object          # grid-wide global output memory

b,t,u,e,d,f,v,h,k,z0 = z.Ints('block actor observer round otherBlock otherRound otherLane byte origin otherByte')
s=Machine(z.Int('released'),*(intarr(n) for n in ('pc','w','r','shared','latch','out')))
def slot(t): return z.If(t<223,t+33,t-223)
def addr(b,e,t): return (e*64+b)*256+t
def expected(b,e,t): return addr(b,e,(t+33)%256)
def inside(x,n): return z.And(x>=0,x<n)
K=z.K(z.IntSort(),0)
base=[inside(b,64),inside(t,256),inside(u,256),inside(e,8)]
results={'proved':[],'witnesses':{},'solver':z.get_version_string(),
         'source':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
def query(name,prem,prop,negative=False):
    m=z.Solver()
    m.set(timeout=10000)
    m.add(*prem)
    if m.check()!=z.sat: raise RuntimeError('infeasible or unknown '+name)
    m.add(z.Not(prop))
    answer=m.check()
    if answer!=(z.sat if negative else z.unsat): raise RuntimeError((name,answer,m.model() if answer==z.sat else m.reason_unknown()))
    if negative:
        a=m.model()
        results['witnesses'][name]={str(j):a.eval(j,model_completion=True).as_long() for j in (b,t,u,e,s.q,s.a[t],s.w[t],s.r[t],s.a[u],s.w[u],s.r[u],k)}
    else: results['proved'].append(name)

def inv(m,i,j):
    q,a,w,r,x,l,y=m
    return z.And(inside(q,17),inside(a[i],3),inside(w[i],9),inside(r[i],9),
        r[i]<=w[i], w[i]<=r[i]+1, w[i]+r[i]==q+z.If(a[i]==2,1,0),
        z.Implies(a[i]==1,w[i]==r[i]+1),
        z.Implies(w[i]>0,x[i]==addr(b,w[i]-1,i)),
        z.Implies(a[i]==1,l[i]==expected(b,r[i],i)),
        z.Implies(j<r[i],y[addr(b,j,i)]==expected(b,j,i)))

# Arbitrary initial x,l,y. The guard quantifying all waiting threads at a
# release is instantiated only for the arbitrary observer and actor. This
# weakens the premise of the induction step and thus suffices for every lane.
initial=Machine(z.IntVal(0),K,K,K,s.x,s.l,s.y)
query('reset',base,inv(initial,u,e))
p=slot(t)
query('producer-in-range',base,z.And(inside(p,256),p==(t+33)%256,p/32!=t/32))
common=base+[inv(s,t,e),inv(s,u,e),inv(s,p,e),s.q<16]
write=z.And(s.a[t]==0,s.w[t]==s.r[t])
read=z.And(s.a[t]==0,s.w[t]==s.r[t]+1)
commit=s.a[t]==1
wait=s.a[t]==2
release=z.And(wait,s.a[u]==2,s.a[p]==2)
query('enabled-or-waiting',common,z.PbEq([(g,1) for g in (write,read,commit,wait)],1))
query('ready-stores-follow-all-prior-reads',common+[write],s.r[u]==s.w[t])
query('ready-loads-have-current-word',common+[read],z.And(s.w[u]==s.r[t]+1,s.x[p]==expected(b,s.r[t],t)))
query('completed-frontier',base+[inv(s,u,e),s.q==16],
      z.And(s.w[u]==8,s.r[u]==8,s.a[u]==0,s.y[addr(b,e,u)]==expected(b,e,u)))

def put(a,val): return z.Store(a,t,val)
W=s._replace(a=put(s.a,2),w=put(s.w,s.w[t]+1),x=put(s.x,addr(b,s.w[t],t)))
R=s._replace(a=put(s.a,1),l=put(s.l,s.x[p]))
C=s._replace(a=put(s.a,2),r=put(s.r,s.r[t]+1),y=z.Store(s.y,addr(b,s.r[t],t),s.l[t]))
B=s._replace(q=s.q+1,a=K)
def rank(m,i): return m.w[i]+2*m.r[i]+z.If(m.a[i]==1,1,0)
def projection(m):
    q,w,r=s.q,s.w[u],s.r[u]
    a,c,j=m.q,m.w[u],m.r[u]
    return z.And(z.Or(z.And(a==q,c==w,j==r),
                  z.And(w==r,w+r==q,a==q,c==w+1,j==r),
                  z.And(w==r+1,w+r==q,a==q,c==w,j==r+1),
                  z.And(w+r==q+1,a==q+1,c==w,j==r)),
        z.Or(z.And(c==w,m.x[u]==s.x[u]),z.And(c==w+1,m.x[u]==addr(b,w,u))))
for name,g,m in [('store',write,W),('load',read,R),('commit',commit,C),('barrier',release,B)]:
    query(name+'-preserves',common+[g],inv(m,u,e))
    query(name+'-projects-to-AnTT',common+[g],projection(m))
    query(name+'-progress',common+[g],z.And(m.q==s.q+(1 if name=='barrier' else 0),
          rank(m,u)==rank(s,u)+z.If(z.And(u==t,name!='barrier'),1,0),rank(m,u)<=24))
other=base+[inside(d,64),inside(f,8),inside(v,256),inside(h,4),inside(z0,4)]
query('grid-byte-injectivity',other+[addr(b,e,t)*4+h==addr(d,f,v)*4+z0],
      z.And(b==d,e==f,t==v,h==z0))
query('other-CTA-frame',other+common+[commit,b!=d],C.y[addr(d,f,v)]==s.y[addr(d,f,v)])
query('grid-byte-bounds',other,inside(addr(b,e,t)*4+h,524288))
# Per-byte application of PTX 8.10.6 on a single proxy, no alias:
# -1 is initial, k=0..7 corresponds to producer write k. A write before
# this round's store is older in coherence. A write after the load by
# causality cannot supply its value. No total order between CTAs is used.
domain=base+[k>=-1,k<8]
before=z.Or(k==-1,2*k+1<2*e+1)
after=2*e+1<2*k
query('unique-causal-byte-source',domain+[z.Not(before),z.Not(after)],k==e)
# Negative controls require actual SAT models, never just failure to prove.
query('initial-or-stale-source',domain+[z.Not(after)],k==e,True)
query('future-source',domain+[z.Not(before)],k==e,True)
query('early-write-release',common+[wait,s.q==0,s.a[u]==0,u==p],inv(B,u,e),True)
query('early-read-release',common+[wait,s.q==1,s.a[u]==0,u==p],inv(B,u,e),True)
query('off-by-one-load',common+[read,t==u],inv(R._replace(l=put(s.l,s.x[t])),u,e),True)
query('lost-output',common+[commit,u==t,s.r[t]==e],inv(C._replace(y=s.y),u,e),True)
query('double-release',common+[release],inv(B._replace(q=s.q+2),u,e),True)
query('wrong-row-store',common+[write,t==u],inv(W._replace(x=put(s.x,addr(b,s.w[t]+1,t))),u,e),True)
print(json.dumps(results,indent=2))
