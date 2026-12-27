#!/usr/bin/env python3
"""Exact peer ctypes launch packing with CPU primitive/ABI oracle. NO GPU."""
import ctypes as C,json,math,tempfile
from pathlib import Path
import numpy as np
from test_integration import Mock as OldMock,fma32,reject
from graph import NumpyBackend,train_step as reference_step,Graph as OldGraph
from graph_selfopt import train_step,Graph
from oracle import C as CFG,LR,SEEDS,init,fixed,ref,data,DATA_SHA
from train_gpu import eligible,diff,flat,TOL
from selfopt_bridge import Adapter,gemm_provider,SPECS,POLICY,peer,require_physical_admission,verify_assets
NAMES=list(SPECS)
FWD='k4_smem_16x16x16';BWD='k8_fused_bwd_smem16'
class ProofOracle:
 """Independent Python domain oracle only, not verified Rattle DSO."""
 def __init__(self):self.tile=0;self.disjoint=0
 def rattle_gemm_verify_tile_safety(self,b,m,k,n,ea,eb,ec,th,sm,rg,cta,sp,rc):
  self.tile+=1
  return int(b==1 and min(m,k,n)>0 and (ea,eb,ec)==(m*k,k*n,m*n) and th==256 and sm==2176 and 0<rg<=255 and cta==rg*th and cta<=65536 and sp==rc==0)
 def rattle_gemm_verify_disjoint(self,a,ab,b,bb,c,cb):
  self.disjoint+=1
  return int(all(0<x<=2**62 and x%4==0 for x in (a,b,c)) and all(0<x<=2**26 for x in (ab,bb,cb)) and (c+cb<=a or a+ab<=c) and (c+cb<=b or b+bb<=c))
def dot(a,b):
 out=np.zeros((a.shape[0],b.shape[1]),np.float32)
 for i in range(a.shape[1]):out=fma32(a[:,i:i+1],b[i:i+1,:],out)
 return out
class Mock(OldMock):
 def __init__(self):
  super().__init__();self.gemm_provider=gemm_provider;self.proof=ProofOracle();self.cu.cuLaunchKernel=self.launch_peer;self.selfopt=Adapter(self,{n:n for n in SPECS},self.proof)
 def gemm_backward(self,a,b,g):return self.selfopt.backward(a,b,g)
 def matrix(self,p,rows,cols,sr,sc):
  assert rows>0 and cols>0 and sr>0 and sc>0
  idx=np.arange(rows)[:,None]*sr+np.arange(cols)[None,:]*sc
  return self.data(p,int(idx.max())+1)[idx]
 def launch_peer(self,fn,gx,gy,gz,bx,by,bz,shared,stream,ptrs,extra):
  assert stream is self.stream and gz==bz==1 and shared==0 and extra is None
  spec=SPECS[fn];assert (bx,by)==(spec['block_x'],spec['block_y'])==(16,16)
  def vals(npointers,nscalars):
   return [C.cast(ptrs[i],C.POINTER(C.c_uint64 if i<npointers else C.c_uint32)).contents.value for i in range(npointers+nscalars)]
  if fn==FWD:
   a,b,c,B,m,k,n,asb,asr,ask,bsb,bsk,bsc,csb,csr,gy0,magic=vals(3,14)
   assert B==1 and (gx,gy)==((n+15)//16,(m+15)//16) and gy0==gy and magic==(0 if gy0<=1 else (1<<32)//gy0)
   assert (asb,asr,ask,bsb,bsk,bsc,csb,csr)==(m*k,k,1,k*n,n,1,m*n,n)
   x=self.matrix(a,m,k,asr,ask);y=self.matrix(b,k,n,bsk,bsc);self.data(c,m*n)[:]=dot(x,y).reshape(-1)
  elif fn==BWD:
   a,b,g,da,db,B,m,k,n,gda,gt,magic=vals(5,7)
   assert B==1 and gda==(m+15)//16 and gt==gda+(k+15)//16 and gy==gt and gx==max((k+15)//16,(n+15)//16) and magic==(1<<32)//gt
   x=self.data(a,m*k).reshape(m,k);y=self.data(b,k*n).reshape(k,n);d=self.data(g,m*n).reshape(m,n)
   self.data(da,m*k)[:]=dot(d,y.T).reshape(-1);self.data(db,k*n)[:]=dot(x.T,d).reshape(-1)
  else:raise AssertionError(fn)
  return 0

def run_step(p,batch,backend=Mock,step_fn=train_step):
 b=backend();v=b.reset(p);inp=[b.upload(x) for x in fixed(batch,np.float32)];l,z,g,u,nodes=step_fn(b,CFG,v,*inp,LR)
 ll=float(b.download(l).item());zz=b.download(z);gg={k:b.download(t) for k,t in g.items()};uu={k:b.download(t) for k,t in u.items()}
 assert all(np.array_equal(b.download(v[k]),p[k]) for k in p)
 return ll,zz,gg,uu,nodes,b

def main():
 rng=np.random.default_rng(97021);m=Mock();cases=[]
 for r,k,n in [(1,1,1),(16,16,16),(16,32,24),(17,31,4),(2,8,16),(5,7,3),(16,8,32),(32,16,1),(1,32,16),(3,17,19)]:
  x=rng.normal(0,.2,(r,k)).astype(np.float32);y=rng.normal(0,.2,(k,n)).astype(np.float32);z=rng.normal(0,.2,(r,n)).astype(np.float32)
  a,b,g=map(m.upload,(x,y,z));c=m.gemm(a,b);da,db=m.gemm_backward(a,b,g)
  errs=[]
  for got,want in [(m.download(c),x.astype(np.float64)@y.astype(np.float64)),(m.download(da),z.astype(np.float64)@y.astype(np.float64).T),(m.download(db),x.astype(np.float64).T@z.astype(np.float64))]:
   assert np.allclose(got,want,atol=3e-5,rtol=3e-4);errs.append(float(abs(got-want).max()))
  assert np.array_equal(m.download(a),x) and np.array_equal(m.download(b),y) and np.array_equal(m.download(g),z)
  cases.append({'shape':[r,k,n],'max_abs':max(errs)})
 # Same read-only input, duplicate-parent gradient exactly accumulated.
 a=m.upload(np.eye(4,dtype=np.float32));assert np.array_equal(m.download(m.gemm(a,a)),np.eye(4));g=Graph(m);n=g.leaf(a);loss=g.row_sum(g.col_sum(g.mm(n,n)));g.backward(loss);assert np.array_equal(m.download(n.grad),np.full((4,4),2,np.float32))
 # The proof oracle never substitutes a real DSO in the candidate loader.
 bad=[lambda:m.gemm(a,Mock().upload(np.eye(4,dtype=np.float32))),lambda:m.gemm(a,m.upload(np.zeros((3,2),np.float32))),lambda:m.gemm_backward(a,a,m.upload(np.zeros((3,3),np.float32))),lambda:m.selfopt.select_policy(1,65,1,1,POLICY),lambda:m.selfopt.select_policy(1,64,1,64,POLICY),lambda:m.selfopt.select_policy(2,4,4,4,POLICY),lambda:m.selfopt.select_policy(1,4,4,4,'C0_scalar_k1'),lambda:require_physical_admission()]
 # Direct actual peer plan checks output aliases and foreign driver ownership.
 av=m.selfopt.view(a);other=Mock();bv=other.selfopt.view(other.upload(np.eye(4,dtype=np.float32)))
 bad.extend([lambda:peer.GemmPlan(m.selfopt,object,av,av,av,policy=POLICY),lambda:peer.GemmPlan(m.selfopt,object,av,bv,m.selfopt.view(m.alloc((4,4))),policy=POLICY)])
 neg=sum(reject(f) for f in bad);assert neg==len(bad)
 stale=m.upload(np.eye(4,dtype=np.float32));m.buffers.pop(stale.base);neg+=reject(lambda:m.gemm(stale,a))
 # Full graph, original frozen data/checkpoints and independent FP32/FP64 reference.
 ds=data('../full-transformer-integrated-20261227/data_rebuild/data.npz');full=[];training=[]
 for seed in SEEDS:
  p=init(seed,np.float32);batch=ds[f'train_{seed}'][0];ll,zz,gg,uu,nodes,b=run_step(p,batch)
  bl,bz,bg,bu,_=reference_step(NumpyBackend(np.float32),CFG,p,*fixed(batch,np.float32),LR);rl,rz=ref({k:v.astype(np.float64) for k,v in p.items()},batch,True)
  assert abs(ll-rl)<TOL['initial_loss_abs'] and eligible(zz,rz,TOL['initial_logits_atol'],TOL['initial_logits_rtol'])
  assert all(eligible(gg[k],bg[k],TOL['initial_grad_atol'],TOL['initial_grad_rtol']) and eligible(uu[k],bu[k],TOL['one_update_atol'],TOL['one_update_rtol']) for k in gg)
  gd=diff(flat(gg),flat(bg));assert gd['rel_l2']<TOL['initial_grad_rel_l2'] and all(np.linalg.norm(v)>1e-12 for v in gg.values());assert nodes==341
  old=run_step(p,batch,OldMock,reference_step);assert eligible(zz,old[1],5e-5,2e-3) and all(eligible(gg[k],old[2][k],1e-4,3e-3) for k in gg)
  assert ref({k:v.astype(np.float64) for k,v in uu.items()},batch)<rl
  assert b.count.get('mode12',0)==0 and b.count[BWD]>0 and b.count[FWD]>0 and b.selfopt.launch_count==b.count[FWD]+b.count[BWD]
  full.append({'seed':seed,'nodes':nodes,'loss_abs':abs(ll-rl),'logits':diff(zz,rz),'gradients':gd,'weights':diff(flat(uu),flat(bu)),'old_mock_gradients':diff(flat(gg),flat(old[2])),'launches':dict(b.count),'old_mock_launches':dict(old[5].count),'layout_payload_bytes':b.copy_bytes,'old_mock_layout_payload_bytes':old[5].copy_bytes,'mock_peak_bytes':b.peak_bytes,'old_mock_peak_bytes':old[5].peak_bytes,'proof_oracle_calls':[b.proof.tile,b.proof.disjoint]})
  # Match 16 SGD updates, same data/init/order as physical staged pilot; use
  # independent FP64 evaluation and exact checkpoint replay on mock.
  initial=float(np.mean([ref({k:v.astype(np.float64) for k,v in p.items()},t) for t in ds['test']])/math.log(2));q={k:v.copy() for k,v in p.items()};base={k:v.copy() for k,v in p.items()};replayed=False
  for i,batch in enumerate(ds[f'train_{seed}'][2:18]):
   if i==8:
    with tempfile.TemporaryDirectory() as d:
     f=Path(d)/'checkpoint.npz';np.savez(f,**q,seed=seed,step=i,data_sha256=DATA_SHA,lr=LR)
     with np.load(f,allow_pickle=False) as ck:
      assert int(ck['step'])==i and int(ck['seed'])==seed and str(ck['data_sha256'])==DATA_SHA and float(ck['lr'])==LR
      restored={k:ck[k].copy() for k in q}
     q1=run_step(q,batch)[3];q2=run_step(restored,batch)[3];assert all(np.array_equal(q1[k],q2[k]) for k in q1);q=q2;replayed=True
   else:q=run_step(q,batch)[3]
   _,_,_,base,_=reference_step(NumpyBackend(np.float32),CFG,base,*fixed(batch,np.float32),LR)
  final=float(np.mean([ref({k:v.astype(np.float64) for k,v in q.items()},t) for t in ds['test']])/math.log(2));basefinal=float(np.mean([ref({k:v.astype(np.float64) for k,v in base.items()},t) for t in ds['test']])/math.log(2));wd=diff(flat(q),flat(base))
  assert replayed and final<initial-TOL['minimum_test_improvement'] and abs(final-basefinal)<TOL['final_test_bits_delta'] and wd['rel_l2']<TOL['final_parameter_rel_l2']
  training.append({'seed':seed,'steps':16,'initial_test_bits':initial,'final_test_bits':final,'reference_final_bits':basefinal,'final_weight_diff':wd,'checkpoint_replay_bit_exact':replayed})
 print(json.dumps({'scope':'Actual peer plan ctypes ABI and selected hashes; CPU widened binary32 numerical simulation only, not physical SASS/DSO/TCB or timing','data_sha256':DATA_SHA,'policy':POLICY,'standalone_cases':cases,'malformed_controls_rejected':neg,'same_readonly_and_joint_duplicate_parent':True,'full_first_steps':full,'matched_16_step_mock':training,'physical_gate_closed':True},indent=2))
if __name__=='__main__':main()
