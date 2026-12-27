#!/usr/bin/env python3
"""Matched actual physical full Transformer pilot. STAGED; not executed.
Candidate numerical training calls only pinned Rattle SASS + separately reviewed
GEMM provider + driver layout/copy. PyTorch is independent comparator only.
"""
import os
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG',':4096:8')
import argparse,hashlib,importlib.util,json,math,time
from pathlib import Path
import numpy as np
from graph_selfopt import Graph,forward,train_step
from oracle import C,SEEDS,LR,DATA_SHA,sha,init,data,fixed,ref
from selfopt_bridge import RattleSelfOptBackend as RattleBackend, require_physical_admission
TOL={'initial_logits_atol':5e-5,'initial_logits_rtol':2e-3,'initial_loss_abs':5e-5,'initial_grad_rel_l2':1e-3,'initial_grad_atol':1e-4,'initial_grad_rtol':3e-3,'one_update_atol':1e-4,'one_update_rtol':3e-3,'final_test_bits_delta':.03,'minimum_test_improvement':.01,'final_parameter_rel_l2':.03}
def diff(a,b):
 x=a.astype(np.float64);y=b.astype(np.float64)
 return {'max_abs':float(np.max(abs(x-y))),'rel_l2':float(np.linalg.norm(x-y)/max(np.linalg.norm(x),1e-30))}
def flat(p):return np.concatenate([v.reshape(-1) for v in p.values()])
def eligible(a,b,atol,rtol):return bool(np.allclose(a,b,atol=atol,rtol=rtol))
def save_json(p,x):
 q=p.with_suffix('.tmp');q.write_text(json.dumps(x,indent=2,allow_nan=False));q.replace(p)

class TorchArm:
 def __init__(self,seed):
  import torch
  import torch.nn.functional as F
  self.t=torch;self.F=F
  self.reset(init(seed,np.float32))
 def reset(self,p):
  self.p={k:self.t.nn.Parameter(self.t.from_numpy(a.copy()).cuda()) for k,a in p.items()}
  self.opt=self.t.optim.SGD(self.p.values(),lr=LR,momentum=0.,weight_decay=0.,foreach=False,fused=False)
 def weights(self):return {k:v.detach().cpu().numpy().copy() for k,v in self.p.items()}
 def fixed(self,b):return self.t.from_numpy(b.copy()).long().cuda()
 def forward(self,b):
  t=self.t;F=self.F;p=self.p
  x=p['E'][b[:,:-1]]+p['P'][None,:,:]
  def rms(a,g):return a*t.rsqrt((a*a).mean(-1,keepdim=True)+1e-5)*g
  d=C.W//C.H
  for i in range(C.L):
   at=lambda k:p[f'{i}.{k}'];n=rms(x,at('n1'))
   q=(n@at('Q')).reshape(C.B,C.T,C.H,d).transpose(1,2)
   k=(n@at('K')).reshape(C.B,C.T,C.H,d).transpose(1,2)
   v=(n@at('V')).reshape(C.B,C.T,C.H,d).transpose(1,2)
   a=(q@k.transpose(-2,-1))/math.sqrt(d)
   a=a.masked_fill(t.ones((C.T,C.T),device=a.device,dtype=t.bool).triu(1),-t.inf)
   mix=(a.softmax(-1)@v).transpose(1,2).reshape(C.B,C.T,C.W)
   x=x+mix@at('O');n=rms(x,at('n2'))
   x=x+(F.silu(n@at('U'))*(n@at('G')))@at('D')
  z=(rms(x,p['nf'])@p['head']).reshape(-1,C.V)
  loss=F.cross_entropy(z,b[:,1:].reshape(-1))
  return loss,z
 def step(self,b):
  t=self.t;rows=self.fixed(b);t.cuda.synchronize();start=time.perf_counter()
  self.opt.zero_grad(set_to_none=True);loss,z=self.forward(rows);loss.backward();self.opt.step();t.cuda.synchronize();wall=time.perf_counter()-start
  grad={k:v.grad.detach().cpu().numpy().copy() for k,v in self.p.items()};p=self.weights();l=float(loss.item());zz=z.detach().cpu().numpy().copy()
  assert np.isfinite(l) and all(np.isfinite(a).all() for a in [*grad.values(),*p.values(),zz])
  return l,zz,grad,p,wall
 def score(self,batches):
  with self.t.no_grad():return float(np.mean([self.forward(self.fixed(b))[0].item() for b in batches])/math.log(2))

class DirectArm:
 def __init__(self,b,seed):self.b=b;self.reset(init(seed,np.float32))
 def reset(self,p):
  self.b.release_except([]);self.p={k:self.b.upload(a) for k,a in p.items()}
 def weights(self):return {k:self.b.download(a) for k,a in self.p.items()}
 def step(self,batch):
  b=self.b;inputs=[b.upload(x) for x in fixed(batch,np.float32)]
  b.sync();start=time.perf_counter()
  lv,z,gv,pnew,n=train_step(b,C,self.p,*inputs,LR);b.sync();wall=time.perf_counter()-start
  # Validation transfers are NOT training numerical work; reject before committing.
  l=float(b.download(lv).item());zz=b.download(z);grad={k:b.download(v) for k,v in gv.items()};p={k:b.download(a) for k,a in pnew.items()}
  assert np.isfinite(l) and all(np.isfinite(a).all() for a in [*grad.values(),*p.values(),zz])
  b.check_guards()
  self.p=pnew;b.release_except(self.p.values())
  return l,zz,grad,p,wall
 def score(self,batches):
  b=self.b;vals=[]
  for batch in batches:
   a,po,ta=[b.upload(x) for x in fixed(batch,np.float32)];g=Graph(b);pn={k:g.leaf(v,False) for k,v in self.p.items()}
   z=forward(g,C,pn,g.leaf(a,False),g.leaf(po,False));l=g.ce(z,g.leaf(ta,False))
   v=float(b.download(l.v).item());assert math.isfinite(v);vals.append(v);b.release_except(self.p.values())
  return float(np.mean(vals)/math.log(2))

def one_step_gate(a,b,batch):
 x=a.step(batch);y=b.step(batch)
 l,z,g,p,_=x;ll,zz,gg,pp,_=y
 ld=abs(l-ll);gd=diff(flat(g),flat(gg));pd=diff(flat(p),flat(pp));zd=diff(z,zz)
 gates={'logits':eligible(z,zz,TOL['initial_logits_atol'],TOL['initial_logits_rtol']),
        'loss':ld<=TOL['initial_loss_abs'],
        'gradient_l2':gd['rel_l2']<=TOL['initial_grad_rel_l2'],
        'all_parameter_grads':all(eligible(g[k],gg[k],TOL['initial_grad_atol'],TOL['initial_grad_rtol']) for k in g),
        'all_parameters':all(eligible(p[k],pp[k],TOL['one_update_atol'],TOL['one_update_rtol']) for k in p),
        'all_grad_nonzero':all(np.linalg.norm(g[k])>1e-12 and np.linalg.norm(gg[k])>1e-12 for k in g)}
 return {'passed':all(gates.values()),'gates':gates,'logit_diff':zd,'loss_abs_diff':ld,'gradient_diff':gd,'parameter_diff':pd}
def checkpoint(arm,seed,step,batch,path):
 # SGD has no momentum/other optimizer state; checkpoint includes exact step/data/lr.
 p=arm.weights();np.savez(path,**p,seed=np.array(seed),step=np.array(step),data_sha256=np.array(DATA_SHA),lr=np.array(LR))
 with np.load(path,allow_pickle=False) as z:
  assert int(z['seed'])==seed and int(z['step'])==step and str(z['data_sha256'])==DATA_SHA and float(z['lr'])==LR
  q={k:z[k].copy() for k in p};assert all(np.array_equal(p[k],v) for k,v in q.items())
 orig=arm.step(batch)[3];arm.reset(q);restored=arm.step(batch)[3]
 assert all(np.array_equal(orig[k],restored[k]) for k in orig),'checkpoint replay mismatch'
 return {'sha256':sha(path.read_bytes()),'bytes':path.stat().st_size,'future_step_bit_exact':True}
def run(arm,seed,ds,steps,out,name):
 arm.reset(init(seed,np.float32));tr=ds[f'train_{seed}']
 for b in tr[:2]:arm.step(b)
 arm.reset(init(seed,np.float32))
 initial=arm.score(ds['test']);# Frozen test only baseline/final comparison, no tuning.
 start=time.perf_counter();timed=[];losses=[];cp=None
 for i in range(steps):
  batch=tr[i+2]
  if i==steps//2:
   cp=checkpoint(arm,seed,i,batch,out/f'{seed}-{name}-midpoint.npz')
   continue
  l,z,g,p,wall=arm.step(batch);timed.append(wall);losses.append(l)
 inclusive=time.perf_counter()-start
 final=arm.score(ds['test']);dev=arm.score(ds['dev']);p=arm.weights()
 # Independent FP64 evaluation from checkpoint; both model buffers and actual GPU evaluation checked.
 exact=float(np.mean([ref({k:v.astype(np.float64) for k,v in p.items()},b) for b in ds['test']])/math.log(2))
 assert abs(final-exact)<.005,(name,final,exact)
 finalpath=out/f'{seed}-{name}-final.npz';np.savez(finalpath,**p,seed=np.array(seed),step=np.array(steps),data_sha256=np.array(DATA_SHA),lr=np.array(LR))
 r={'arm':name,'seed':seed,'steps':steps,'timed_steps':len(timed),'timed_seconds':sum(timed),'inclusive_training_validation_checkpoint_s':inclusive,'timed_seconds_raw':timed,'training_loss_nats':losses,'initial_test_bits_per_token':initial,'final_test_bits_per_token':final,'independent_checkpoint_test_bits_per_token':exact,'dev_bits_per_token':dev,'checkpoint':cp,'final_sha256':sha(finalpath.read_bytes()),'test_improved':final<initial-TOL['minimum_test_improvement']}
 return r,p
def main():
 a=argparse.ArgumentParser();a.add_argument('--data',required=True);a.add_argument('--elt-dir',required=True);a.add_argument('--softmax-dir',required=True);a.add_argument('--gemm-provider',required=True);a.add_argument('--gemm-sha256',required=True);a.add_argument('--out',required=True);a.add_argument('--steps',type=int,choices=[16,32,160],default=16);a.add_argument('--seeds',nargs='+',type=int,default=[97021]);a.add_argument('--preflight-only',action='store_true');a.add_argument('--run-physical-gpu',action='store_true');args=a.parse_args()
 if not args.run_physical_gpu:raise SystemExit('No CUDA execution without explicit physical admission')
 require_physical_admission() # fails closed before any Torch/CUDA initialization
 assert set(args.seeds)<=set(SEEDS)
 # Exact code source manually reviewed before passing expected SHA; no unpinned fallback.
 provider=Path(args.gemm_provider);assert sha(provider.read_bytes())==args.gemm_sha256
 spec=importlib.util.spec_from_file_location('reviewed_gemm_provider',provider);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 require=getattr(mod,'gemm_provider',None);assert callable(require) and getattr(mod,'PROVENANCE',None)
 ds=data(args.data);out=Path(args.out);out.mkdir(exist_ok=False)
 import torch
 torch.set_num_threads(1);torch.use_deterministic_algorithms(True);torch.backends.cuda.matmul.allow_tf32=False
 assert torch.cuda.get_device_capability()==(7,5)
 report={'scope':'Actual physical composition candidate Rattle emitted modes + separately reviewed GEMM + CUDA layout/driver; PyTorch baseline only; CPU orchestrates, validates, checkpoints; not general autograd/machine proof','device':torch.cuda.get_device_name(),'torch':torch.__version__,'cuda':torch.version.cuda,'data_sha256':DATA_SHA,'config':C.__dict__,'tolerances':TOL,'gemm_provider_sha256':args.gemm_sha256,'gemm_provenance':mod.PROVENANCE,'steps':args.steps,'seeds':args.seeds,'initial_gates':[],'runs':[],'comparisons':[]}
 save_json(out/'report.json',report)
 b=RattleBackend(args.elt_dir,args.softmax_dir,require);report['pins']=b.provenance
 try:
  for s in args.seeds:
   pa=TorchArm(s);da=DirectArm(b,s);gate=one_step_gate(pa,da,ds[f'train_{s}'][0]);gate['seed']=s;report['initial_gates'].append(gate);save_json(out/'report.json',report)
   assert gate['passed'],gate
   if args.preflight_only:continue
   arms={'torch':pa,'rattle_direct':da};rr={};pp={}
   order=('torch','rattle_direct') if s%2 else ('rattle_direct','torch')
   for name in order:
    counts=dict(b.count);copy=b.copy_bytes
    rr[name],pp[name]=run(arms[name],s,ds,args.steps,out,name)
    if name=='rattle_direct':rr[name]['kernel_counts_including_validation_and_evaluation']={k:v-counts.get(k,0) for k,v in b.count.items()};rr[name]['layout_copy_bytes_inclusive']=b.copy_bytes-copy;rr[name]['peak_allocated_bytes']=b.peak_bytes
    report['runs'].append(rr[name]);save_json(out/'report.json',report)
   q,p=rr['rattle_direct'],rr['torch'];d=diff(flat(pp['torch']),flat(pp['rattle_direct']));quality=abs(q['final_test_bits_per_token']-p['final_test_bits_per_token'])
   ok=q['test_improved'] and p['test_improved'] and quality<=TOL['final_test_bits_delta'] and d['rel_l2']<=TOL['final_parameter_rel_l2']
   report['comparisons'].append({'seed':s,'eligible':ok,'test_bits_abs_delta':quality,'final_weight_diff':d,'training_step_speedup_diagnostic':p['timed_seconds']/q['timed_seconds'],'inclusive_speedup_diagnostic':p['inclusive_training_validation_checkpoint_s']/q['inclusive_training_validation_checkpoint_s']})
   del pa,da;save_json(out/'report.json',report)
  report['qualified']=len(report['initial_gates'])==len(args.seeds) and all(x['passed'] for x in report['initial_gates']) and not args.preflight_only and len(report['comparisons'])==len(args.seeds) and all(x['eligible'] for x in report['comparisons'])
  if report['qualified']:report['combined_index']=100*math.exp(np.mean([math.log(x['training_step_speedup_diagnostic']) for x in report['comparisons']]))
  else:report['combined_index']=None
 except BaseException as e:
  report['qualified']=False;report['combined_index']=None;report['error']=str(e);raise
 finally:
  try:b.check_guards();b.close()
  except BaseException as e:report['qualified']=False;report['combined_index']=None;report['cleanup_error']=str(e);raise
  finally:save_json(out/'report.json',report)
if __name__=='__main__':main()
