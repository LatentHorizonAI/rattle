#!/usr/bin/env python3
"""Matched physical benchmark candidate; CURRENTLY TCB-BLOCKED. No GPU run."""
import os
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG',':4096:8')
import argparse,json,hashlib,time,gc,math
from pathlib import Path
import numpy as np
from oracle import C as CFG,SEEDS,DATA_SHA,data
from train_gpu import TorchArm,DirectArm as OldDirect,run as run_old,TOL,eligible,diff,flat,save_json
from train_gpu_selfopt import DirectArm as NewDirect,run as run_new
from gpu_backend import RattleBackend
from gemm_bridge import gemm_provider as old_provider
from selfopt_bridge import RattleSelfOptBackend,gemm_provider,require_physical_admission,verify_assets,PROVENANCE
BASE_SHA='570366d626c7191bd550d611627abd00fa229610b8f64364c0c145fe3b7ce65e'
def need(x,msg):
 if not x:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify_base(root):
 root=root.resolve();p=root/'physical-inputs.json';need(sha(p)==BASE_SHA,'base manifest')
 m=json.loads(p.read_bytes());need(m['model']=='B2-T8-W16-H2-I32-V32-L2-SGD','profile')
 for e in m['files']:
  f=(root/e['path']).resolve();need(f.is_relative_to(root) and f.is_file() and f.stat().st_size==e['bytes'] and sha(f)==e['sha256'],'base asset '+e['path'])
 return root
class TorchSDPAArm(TorchArm):
 """Strong stock SDPA path, same full Transformer, same optimizer."""
 def forward(self,b):
  t=self.t;F=self.F;p=self.p;c=CFG
  x=p['E'][b[:,:-1]]+p['P'][None,:,:]
  def rms(a,g):return a*t.rsqrt((a*a).mean(-1,keepdim=True)+1e-5)*g
  d=c.W//c.H
  for i in range(c.L):
   at=lambda key:p[f'{i}.{key}'];n=rms(x,at('n1'))
   q=(n@at('Q')).reshape(c.B,c.T,c.H,d).transpose(1,2)
   k=(n@at('K')).reshape(c.B,c.T,c.H,d).transpose(1,2)
   v=(n@at('V')).reshape(c.B,c.T,c.H,d).transpose(1,2)
   y=F.scaled_dot_product_attention(q,k,v,is_causal=True,dropout_p=0.).transpose(1,2).reshape(c.B,c.T,c.W)
   x=x+y@at('O');n=rms(x,at('n2'));x=x+(F.silu(n@at('U'))*(n@at('G')))@at('D')
  z=(rms(x,p['nf'])@p['head']).reshape(-1,c.V)
  return F.cross_entropy(z,b[:,1:].reshape(-1)),z
class TorchCompiledSDPAArm(TorchSDPAArm):
 """Optional existing torch.compile; no suppressed exception/eager substitute."""
 def __init__(self,seed):
  super().__init__(seed);self.compiled=self.t.compile(super().forward,fullgraph=True,dynamic=False)
 def forward(self,b):return self.compiled(b)
def gate(ref,actual):
 l,z,g,p,_=ref;ll,zz,gg,pp,_=actual
 ld=abs(l-ll);gd=diff(flat(g),flat(gg));pd=diff(flat(p),flat(pp));zd=diff(z,zz)
 gates={'logits':eligible(z,zz,TOL['initial_logits_atol'],TOL['initial_logits_rtol']),'loss':ld<=TOL['initial_loss_abs'],'gradient_l2':gd['rel_l2']<=TOL['initial_grad_rel_l2'],'all_parameter_grads':all(eligible(g[k],gg[k],TOL['initial_grad_atol'],TOL['initial_grad_rtol']) for k in g),'all_parameters':all(eligible(p[k],pp[k],TOL['one_update_atol'],TOL['one_update_rtol']) for k in p),'all_grad_nonzero':all(np.linalg.norm(g[k])>1e-12 and np.linalg.norm(gg[k])>1e-12 for k in g)}
 return {'passed':all(gates.values()),'gates':gates,'logit_diff':zd,'loss_abs_diff':ld,'gradient_diff':gd,'parameter_diff':pd}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--base',required=True,type=Path);ap.add_argument('--out',type=Path);ap.add_argument('--run-physical-gpu',action='store_true');ap.add_argument('--full',action='store_true');ap.add_argument('--preflight-report',type=Path);ap.add_argument('--include-old',action='store_true');ap.add_argument('--include-compiled',action='store_true');a=ap.parse_args()
 root=verify_base(a.base);verify_assets();ds=data(root/'data_rebuild/data.npz')
 names=['torch_eager','torch_sdpa','rattle_selfopt']+(['rattle_old'] if a.include_old else [])+(['torch_compiled_sdpa'] if a.include_compiled else [])
 report={'scope':'Whole tiny Transformer matched FP32 and exact original gates; no rank without all parity/quality/replay','data_sha256':DATA_SHA,'base_manifest_sha256':BASE_SHA,'candidate':PROVENANCE,'tolerances':TOL,'seeds':SEEDS,'steps':16,'arms':names,'physical_executed':False,'initial_gates':[],'runs':[],'comparisons':[]}
 if not a.run_physical_gpu:print(json.dumps(report,indent=2));return
 require_physical_admission() # before torch import/CUDA initialization
 need(a.out is not None and not a.out.exists(),'fresh output required')
 if a.full:
  need(a.preflight_report is not None,'separate preflight required');p=json.loads(a.preflight_report.read_bytes());need(p['candidate']==PROVENANCE and p['data_sha256']==DATA_SHA and p['arms']==names and p['seeds']==list(SEEDS) and p.get('physical_executed') is True and p.get('preflight_passed') is True and len(p['initial_gates'])==len(names)*len(SEEDS) and all(x['passed'] for x in p['initial_gates']) and not p.get('error'),'preflight mismatch/failure')
 import torch
 torch.set_num_threads(1);torch.use_deterministic_algorithms(True);torch.backends.cuda.matmul.allow_tf32=False
 need(torch.cuda.get_device_capability()==(7,5),'sm75 only');need(not a.include_compiled or callable(getattr(torch,'compile',None)),'compile not available')
 out=a.out;out.mkdir(exist_ok=False);report.update({'physical_executed':True,'device':torch.cuda.get_device_name(),'torch':torch.__version__,'cuda':torch.version.cuda,'deterministic':True,'tf32':False});save_json(out/'report.json',report)
 def make(n,s):
  if n=='torch_eager':return TorchArm(s),None,run_old
  if n=='torch_sdpa':return TorchSDPAArm(s),None,run_old
  if n=='torch_compiled_sdpa':return TorchCompiledSDPAArm(s),None,run_old
  if n=='rattle_old':b=RattleBackend(root/'inputs/elt',root/'inputs/softmax',old_provider);return OldDirect(b,s),b,run_old
  b=RattleSelfOptBackend(root/'inputs/elt',root/'inputs/softmax',gemm_provider);return NewDirect(b,s),b,run_new
 def cleanup(b):
  if b is not None:b.check_guards();b.close()
  gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize()
 def probe(n,s,batch):
  t=time.perf_counter();arm,b,_=make(n,s)
  try:r=arm.step(batch);return r,time.perf_counter()-t
  finally:del arm;cleanup(b)
 try:
  for si,seed in enumerate(SEEDS):
   batch=ds[f'train_{seed}'][0];reference,wall=probe(names[0],seed,batch)
   report['initial_gates'].append({'seed':seed,'arm':names[0],'setup_first_step_seconds':wall,**gate(reference,reference)})
   for n in names[1:]:
    actual,wall=probe(n,seed,batch);g=gate(reference,actual);report['initial_gates'].append({'seed':seed,'arm':n,'setup_first_step_seconds':wall,**g});save_json(out/'report.json',report);need(g['passed'],'initial parity failed '+n)
   if not a.full:continue
   rr={};pp={};order=names[si%len(names):]+names[:si%len(names)]
   for n in order:
    torch.cuda.reset_peak_memory_stats();t=time.perf_counter();arm,b,run=make(n,seed)
    try:
     r,p=run(arm,seed,ds,16,out,n);r.update(complete_arm_wall_seconds=time.perf_counter()-t,torch_peak_allocated_bytes=torch.cuda.max_memory_allocated(),torch_peak_reserved_bytes=torch.cuda.max_memory_reserved())
     if b is not None:r.update(kernel_counts=dict(b.count),layout_copy_bytes=b.copy_bytes,rattle_guarded_peak_bytes=b.peak_bytes)
     rr[n]=r;pp[n]=p;report['runs'].append(r);save_json(out/'report.json',report)
    finally:del arm;cleanup(b)
   q=rr['rattle_selfopt'];p=pp['rattle_selfopt']
   for n in names:
    if n=='rattle_selfopt':continue
    r=rr[n];d=diff(flat(pp[n]),flat(p));delta=abs(q['final_test_bits_per_token']-r['final_test_bits_per_token']);ok=q['test_improved'] and r['test_improved'] and delta<=TOL['final_test_bits_delta'] and d['rel_l2']<=TOL['final_parameter_rel_l2']
    report['comparisons'].append({'seed':seed,'baseline':n,'eligible':ok,'final_weight_diff':d,'test_bits_abs_delta':delta,'training_step_speedup_diagnostic':r['timed_seconds']/q['timed_seconds'],'inclusive_speedup_diagnostic':r['inclusive_training_validation_checkpoint_s']/q['inclusive_training_validation_checkpoint_s'],'complete_arm_speedup_diagnostic':r['complete_arm_wall_seconds']/q['complete_arm_wall_seconds']})
  report['preflight_passed']=len(report['initial_gates'])==len(names)*len(SEEDS) and all(x['passed'] for x in report['initial_gates']);report['qualified']=a.full and report['preflight_passed'] and len(report['comparisons'])==(len(names)-1)*len(SEEDS) and all(x['eligible'] for x in report['comparisons'])
  report['indices']={n:100*math.exp(np.mean([math.log(x['training_step_speedup_diagnostic']) for x in report['comparisons'] if x['baseline']==n])) for n in names if n!='rattle_selfopt'} if report['qualified'] else None
 except BaseException as e:report.update(error=str(e),qualified=False,indices=None);raise
 finally:save_json(out/'report.json',report)
if __name__=='__main__':main()
