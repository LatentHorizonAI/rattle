#!/usr/bin/env python3
"""CPU memory/primitive simulation of actual integration dispatch, not silicon."""
import bisect,ctypes as C,json,math,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
from graph import train_step,Graph,forward,NumpyBackend
from oracle import C as CFG,LR,SEEDS,init,fixed,ref
from gpu_backend import RattleBackend,Buffer,GUARD,MAX_ELEMENTS,MAX_BYTES,require
from gemm_bridge import Adapter,Allocation,GuardedCopies,gemm_provider,peer
from train_gpu import one_step_gate,TOL,eligible,diff,flat
# Source-linked finite-domain rounded simulation. Exact binary32 multiply/add
# for small sampled values via widened binary64; not universal IEEE/SFU proof.
def fma32(x,y,z):return np.float32(np.asarray(x,np.float64)*np.asarray(y,np.float64)+np.asarray(z,np.float64))
class Func:
 def __init__(self,call):self.call=call
 def __call__(self,*a):return self.call(*a)
class Memory:
 def __init__(self,b):
  self.b=b
  self.cuMemcpy2DAsync_v2=Func(self.copy2)
  self.cuDeviceComputeCapability=Func(self.cap)
 def cap(self,major,minor,dev):major._obj.value=7;minor._obj.value=5;return 0
 def cuMemcpyDtoDAsync_v2(self,d,s,n,stream):
  dest=self.b.span(d,n);src=self.b.span(s,n);dest[:]=src.copy();return 0
 def copy2(self,p,stream):
  d=p._obj
  assert d.srcMemoryType==d.dstMemoryType==2 and d.srcXInBytes==d.dstXInBytes==0 and d.srcY==d.dstY==0
  for row in range(d.Height):self.cuMemcpyDtoDAsync_v2(d.dstDevice+row*d.dstPitch,d.srcDevice+row*d.srcPitch,d.WidthInBytes,stream)
  return 0
class Mock(RattleBackend):
 def __init__(self):
  self.buffers={};self.raw={};self.copy_bytes=0;self.p=4096;self.stream=None;self.cu=Memory(self);self.dev=0;self.count=Counter();self.const={};self.bytes=0;self.peak_bytes=0;self.starts=[];self.by_ptr={};self.gemm_provider=gemm_provider;self.dom={}
  m=json.loads(Path('rattle_emitted_v2_meta.json').read_bytes());self.kernels={'soft'+str(k['id']):(None,None,k) for k in m['kernels']}
 def context(self):pass
 def check(self,rc,msg):require(rc==0,msg)
 def alloc(self,shape):
  shape=tuple(shape);require(len(shape)==2 and all(type(v)is int and v>0 for v in shape),'mock shape')
  n=math.prod(shape);size=(n+2*GUARD)*4
  require(n<=MAX_ELEMENTS and self.bytes+size<=MAX_BYTES,'mock budget')
  b=Buffer(self,self.p,shape);self.p+=((size+4095)//4096+1)*4096
  self.buffers[b.base]=b;self.raw[b.base]=np.empty(n,np.float32)
  self.starts.append(b.ptr);self.by_ptr[b.ptr]=b;self.bytes+=size;self.peak_bytes=max(self.peak_bytes,self.bytes);return b
 def span(self,p,n):
  i=bisect.bisect_right(self.starts,p)-1
  require(i>=0 and n>0 and p%4==0 and n%4==0,'mock span')
  b=self.by_ptr[self.starts[i]]
  self.valid(b);require(p+n<=b.ptr+b.size*4,'mock span cap')
  return self.raw[b.base].view(np.uint8)[p-b.ptr:p-b.ptr+n]
 def data(self,p,n):return self.span(p,n*4).view(np.float32)
 def upload(self,x):
  x=np.ascontiguousarray(x,np.float32);b=self.alloc(x.shape);self.raw[b.base][:]=x.reshape(-1);return b
 def download(self,b):self.valid(b);return self.raw[b.base].reshape(b.shape).copy()
 def zeros(self,shape):return self.upload(np.zeros(shape,np.float32))
 def ones(self,shape):
  shape=tuple(shape);key=('ones',shape)
  if key not in self.const:self.const[key]=self.upload(np.ones(shape,np.float32))
  return self.const[key]
 def launch(self,key,args,grid,block):
  a=[v.value for v in args];self.count[key]+=1
  if key.startswith("soft"):
   kid=int(key[4:])
   if kid<6:
    x,z,r,c,causal=a;assert causal==0
    v=self.data(x,r*c).reshape(r,c);e=np.exp(v-v.max(1,keepdims=True))
    self.data(z,r*c)[:]=(e/e.sum(1,keepdims=True)).reshape(-1)
   else:
    x,g,z,r,c=a;p=self.data(x,r*c).reshape(r,c);u=self.data(g,r*c).reshape(r,c)
    self.data(z,r*c)[:]=(p*(u-(p*u).sum(1,keepdims=True))).reshape(-1)
   return
  dst,x,z,aa,bb,n=a;out=self.data(dst,n)
  if key=="mode12":
   assert type(aa)is int and block==128 and grid==(n+127)//128
   # Sequential FP32 arithmetic simulation; not fused hardware oracle.
   mat=self.data(x,n*aa).reshape(n,aa);vec=self.data(z,aa)
   acc=np.full(n,bb,np.float32)
   for k in range(aa):acc=fma32(mat[:,k],vec[k],acc)
   out[:]=acc;return
  xx=self.data(x,n);zz=self.data(z,n);aa=np.float32(aa);bb=np.float32(bb)
  def tracked(name,value):
   rec=self.dom.setdefault(name,{"min":float("inf"),"max":-float("inf"),"n":0})
   rec["min"]=min(rec["min"],float(value.min()));rec["max"]=max(rec["max"],float(value.max()));rec["n"]+=value.size
   return value
  if key=="mode0":out[:]=fma32(zz,bb,np.float32(xx*aa))
  elif key=="mode1":out[:]=np.float32(aa*fma32(xx,zz,bb))
  elif key=="mode4":out[:]=np.exp2(tracked("exp2_arg",fma32(np.float32(xx-zz),aa,bb)))
  elif key=="mode5":out[:]=fma32(np.log2(tracked("log2_arg",np.float32(xx+bb))),aa,zz)
  elif key=="mode7":out[:]=np.float32(np.float32(aa*xx)*np.float32(1./tracked("rcp_arg",np.float32(zz+bb))))
  elif key=="mode9":out[:]=np.float32(np.float32(aa*xx)*np.float32(1./np.sqrt(tracked("rsqrt_arg",np.float32(zz+bb)))))
  elif key=="swiglu_sm75":
   exp=np.exp2(tracked("swiglu_exp2_arg",np.float32(aa*xx)))
   out[:]=np.float32(np.float32(xx*zz)*np.float32(1./tracked("swiglu_rcp_arg",np.float32(exp+bb))))
  else:raise AssertionError(key)
 def reset(self,p):
  self.buffers.clear();self.raw.clear();self.starts.clear();self.by_ptr.clear();self.const.clear();self.bytes=0
  return {k:self.upload(v) for k,v in p.items()}
def reject(f):
 try:f()
 except (RuntimeError,ValueError,AssertionError):return 1
 raise AssertionError("malformed operation accepted")
def main():
 import argparse
 from oracle import data,DATA_SHA
 ap=argparse.ArgumentParser();ap.add_argument('--data');args=ap.parse_args()
 ds=data(args.data) if args.data else None
 rng=np.random.default_rng(97021);m=Mock();cases=[]
 for rows,k,n in [(1,1,1),(16,16,16),(16,32,24),(129,3,5),(1,1024,3),(17,31,4),(2,8,16)]:
  p=rng.normal(0,.2,(rows,k)).astype(np.float32);q=rng.normal(0,.2,(k,n)).astype(np.float32)
  a=m.upload(p);b=m.upload(q);c=m.gemm(a,b);got=m.download(c);want=p.astype(np.float64)@q.astype(np.float64)
  assert np.allclose(got,want,atol=3e-5,rtol=3e-4) and np.array_equal(m.download(a),p) and np.array_equal(m.download(b),q)
  cases.append({"shape":[rows,k,n],"max_abs":float(abs(got-want).max())})
 # Exact same input allowed, since read-only; output always distinct.
 a=m.upload(np.eye(4,dtype=np.float32));c=m.gemm(a,a);assert np.array_equal(m.download(c),np.eye(4))
 d=Adapter(m);ra=Allocation(d,a);rc=Allocation(d,c);cp=GuardedCopies(d)
 stale=m.alloc((2,2));x=m.upload(np.ones((3,3),np.float32));other=Mock().upload(np.ones((4,4),np.float32))
 negatives=sum(reject(f) for f in [
  lambda:m.gemm(a,x),lambda:m.gemm(a,other),
  lambda:d.span(ra.ptr+4*ra.size-4,8),lambda:d.span(ra.ptr+2,4),
  lambda:d.run(7,rc.ptr,ra.ptr,ra.ptr,1.,1.,4),
  lambda:d.run(12,ra.ptr,ra.ptr,rc.ptr,4,0.,4),
  lambda:d.run(12,rc.ptr,ra.ptr,ra.ptr,1025,0.,4),
  lambda:d.run(12,rc.ptr,ra.ptr,ra.ptr,4,0.,129),
  lambda:cp.rect(ra.ptr,4,ra.ptr,4,4,1,4,4),
  lambda:cp.rect(rc.ptr,4,ra.ptr,4,8,1,8,8),
  lambda:cp.rect(rc.ptr,4,ra.ptr,4,4,5,16,16),
  lambda:d.scratch(d,(0,)),lambda:d.scratch(d,(2,2)),
  lambda:d.run(0,rc.ptr,ra.ptr,ra.ptr,float('nan'),0.,4)])
 # Stale reg must fail even when address stays in registry.
 stalea=Allocation(d,stale);m.buffers.pop(stale.base)
 negatives+=reject(lambda:d.span(stalea.ptr,4))
 # Compare full semantic formulas with nonzero operands and coefficients;
 # previous simulator was correct on graph's special zero operands only.
 x=np.array([[.5,2.,3.]],np.float32);z=np.array([[.25,.4,1.]],np.float32)
 X=m.upload(x);Z=m.upload(z);a=-.7;b=.3
 expected={
  'mode0':a*x+b*z,'mode1':a*(x*z+b),'mode4':np.exp2(a*(x-z)+b),
  'mode5':a*np.log2(x+b)+z,'mode7':a*x/(z+b),'mode9':a*x/np.sqrt(z+b),
  'swiglu_sm75':x*z/(np.exp2(a*x)+b)}
 abi_cases={}
 for key,want in expected.items():
  actual=m.download(m.elt(key,X,Z,a,b));assert np.allclose(actual,want,atol=1e-6,rtol=3e-6)
  abi_cases[key]=float(abs(actual-want).max())
 actual=np.exp2(a*(x-z)+b);wrong=np.exp2(a*x+b);swapped=np.exp2(b*(x-z)+a)
 assert not np.allclose(actual,wrong) and not np.allclose(actual,swapped)
 # Sigmoid stage does correctly specialize mode4 z=0 and b=0.
 sigmoid=m.download(m.sigmoid(X));assert np.allclose(sigmoid,1/(1+np.exp(-x)),atol=1e-6,rtol=3e-6)
 full=[]
 for seed in SEEDS:
  m=Mock();p=init(seed,np.float32);batch=ds[f'train_{seed}'][0] if ds is not None else np.random.default_rng(seed+1).integers(0,CFG.V,(CFG.B,CFG.T+1))
  b=m.reset(p);inp=[m.upload(x) for x in fixed(batch,np.float32)]
  l,z,g,u,nodes=train_step(m,CFG,b,*inp,LR)
  ll=float(m.download(l).item());zz=m.download(z);gg={k:m.download(v) for k,v in g.items()};uu={k:m.download(v) for k,v in u.items()}
  bl,bz,bg,bu,_=train_step(NumpyBackend(np.float32),CFG,p,*fixed(batch,np.float32),LR)
  rl,rz=ref({k:v.astype(np.float64) for k,v in p.items()},batch,True)
  assert abs(ll-rl)<5e-5 and abs(ll-float(bl.item()))<5e-5 and eligible(zz,rz,5e-5,2e-3)
  assert all(eligible(gg[k],bg[k],1e-4,3e-3) and eligible(uu[k],bu[k],1e-4,3e-3) for k in gg)
  gd=diff(flat(gg),flat(bg));assert gd["rel_l2"]<1e-3 and all(np.linalg.norm(v)>1e-12 for v in gg.values())
  assert all(np.array_equal(m.download(b[k]),p[k]) for k in p)
  assert ref({k:v.astype(np.float64) for k,v in uu.items()},batch)<rl
  full.append({"seed":seed,"nodes":nodes,"params":sum(v.size for v in gg.values()),"arrays":len(gg),"loss_abs":abs(ll-rl),"logits":diff(zz,rz),"grads":gd,"weights":diff(flat(uu),flat(bu)),"launches":dict(m.count),"copy_bytes":m.copy_bytes,"mock_peak_allocated_bytes":m.peak_bytes,"correct_update_lower_loss":True,"sampled_sfu_domains":m.dom})
 assert negatives==15
 result={"scope":"Exact actual host dispatch and peer GEMM plan, CPU memory + primitive arithmetic simulation only; no real GPU, SASS numerical validation or timing","data_sha256":DATA_SHA if ds is not None else None,"data_kind":"frozen public corpus, first actual per-seed training batch" if ds is not None else "synthetic tokens","gemm_cases":cases,"same_readonly_input":True,"malformed_controls_rejected":negatives,"full_steps":full,"exact_mode_formula_checks":abi_cases,"wrong_ignored_z_rejected":True,"wrong_swapped_coeff_rejected":True}
 print(json.dumps(result,indent=2))
if __name__=="__main__":main()
