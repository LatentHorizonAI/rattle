"""Opt-in tiny Transformer bridge to exact peer C3 SM75 direct SASS GEMM/Fused BWD.
No CPU numerical fallback, no separate CUDA context, no default stream, no extra
scratch or data packing. Current physical admission is deliberately BLOCKED.
"""
from __future__ import annotations
import ctypes as C, hashlib, importlib.util, sys, json
from pathlib import Path
from gpu_backend import RattleBackend, require, PTR, SZ
ROOT=Path(__file__).resolve().parent/'selfopt_peer'
SRC_SHA='bd33e3d5346225d94292838c6149db17f173a2913e040e154bcb714ee7879df5'
META_SHA='986fb05129d12f89ea1e95d21d32a7c0b045271e5699b3abd4cdbc58ddae9bbb'
SO_SHA='7160456b264c83bfeac0a960e18ba3031c6292a0bc51e8ea55c2f1dd59e74281'
CUBINS={'k4_smem_16x16x16':'3b2fe27454e82fd72c6676231a2d5439f04d7b29ed9e58d2ce7c637f2780667b','k8_fused_bwd_smem16':'086fd8a85c682d9fae0aa45adc3d2a8cf4390e63913ea1ca838bd97e46bc107b'}
POLICY='C3_smem16_fused'
# No user/CLI flag or unsigned claim can override this. Update only in a new
# reviewed source revision after independent TCB owner certifies these bytes.
TCB_RECEIPT_SHA256=None
PROVENANCE={'peer_commit':'1acb5bc448cb89e559049ad6126b8d9a30a40f80','peer_source_sha256':SRC_SHA,'meta_sha256':META_SHA,'proved_so_sha256':SO_SHA,'selected_cubins':CUBINS,'policy':POLICY,'scope':'Tiny fixed graph, one existing guarded CUDA context/stream; CPU ABI/numerical simulation only until exact independent TCB and physical clearance','tcb_receipt_sha256':TCB_RECEIPT_SHA256}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify_assets():
 require(sha(ROOT/'rattle_selfopt_gemm.py')==SRC_SHA and sha(ROOT/'rattle_emitted_gemm_meta.json')==META_SHA,'peer source/meta mismatch')
 meta=json.loads((ROOT/'rattle_emitted_gemm_meta.json').read_bytes());require(meta['proved_so_sha256']==SO_SHA,'proof identity')
 specs={x['name']:x for x in meta['kernels'] if x['name'] in CUBINS};require(set(specs)==set(CUBINS),'selected kernels missing')
 for n,x in specs.items():
  p=ROOT/'cubins'/x['cubin_file'];require(p.stat().st_size==x['cubin_bytes'] and sha(p)==x['cubin_sha256']==CUBINS[n],'selected cubin mismatch')
  require(x['threads']==x['block_x']*x['block_y']==256 and x['spills']==0 and x['smem_bytes']==2176 and (x['bm'],x['bn'],x['bk'])==(16,16,16),'selected tile geometry')
 return specs
SPECS=verify_assets()
def load_peer():
 p=ROOT/'rattle_selfopt_gemm.py';spec=importlib.util.spec_from_file_location('pinned_selfopt_gemm_dec27',p);require(spec and spec.loader,'peer import spec')
 mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod);return mod
peer=load_peer()
def require_physical_admission():
 require(TCB_RECEIPT_SHA256 is not None,'PHYSICAL BLOCKED: independent exact TCB opcode705 clearance not yet pinned')
 p=ROOT/'tcb-admission.json';require(sha(p)==TCB_RECEIPT_SHA256,'TCB receipt pin mismatch')
 r=json.loads(p.read_bytes());require(r.get('peer_commit')==PROVENANCE['peer_commit'] and r.get('kernels')=={n:{'sha256':h,'verdict_rc':0} for n,h in CUBINS.items()} and isinstance(r.get('checker_sha256'),str) and len(r['checker_sha256'])==64,'TCB receipt scope/identity')
 require(sha(ROOT/'proved.so')==SO_SHA,'proved DSO mismatch');return r
class Allocation:
 def __init__(self,d,b):
  self.driver=d;self.buffer=d.backend.valid(b);self.ptr=b.ptr;self.size=b.size
  require(type(self.ptr) is int and 0<self.ptr<=2**62 and self.ptr%4==0 and self.ptr+4*self.size<=2**63-1,'device interval')
class Adapter:
 """Use actual peer plan packing/execute against existing owner context/stream."""
 def __init__(self,b,funcs,proved_so):
  self.backend=b;self.cu=b.cu;self.stream=b.stream;self.funcs=funcs;self.specs=SPECS;self.proved_so=proved_so;self.launch_count=0
  require(set(funcs)==set(SPECS),'selected module identities');b.context()
 def select_policy(self,b,m,k,n,policy=POLICY):
  # Fixed qualified tiny shape envelope only, not broad selection claim.
  require(policy==POLICY and b==1 and all(type(v)is int and 1<=v<=64 for v in(m,k,n)) and m*n<=1024,'outside frozen tiny regime')
  return POLICY
 def view(self,x):
  self.backend.valid(x);r,c=x.shape;return peer.View(Allocation(self,x),(1,r,c))
 def precheck(self,m,k,n,kname):
  self.backend.context();self.select_policy(1,m,k,n,POLICY);s=self.specs[kname]
  require(self.proved_so.rattle_gemm_verify_tile_safety(1,m,k,n,m*k,k*n,m*n,s['threads'],s['smem_bytes'],s['regs'],s['threads']*s['regs'],s['spills'],0)==1,'proved tile gate')
 def forward(self,a,b):
  self.backend.valid(a);self.backend.valid(b);m,k=a.shape;k2,n=b.shape;require(k==k2,'GEMM incompatible')
  kname=peer.POLICIES[POLICY][0];self.precheck(m,k,n,kname)
  out=self.backend.alloc((m,n));av,bv,cv=map(self.view,(a,b,out));p=peer.GemmPlan(self,Allocation,av,bv,cv,policy=POLICY)
  require(p.kname==kname and p.scratch_bytes==0,'unexpected plan')
  self.backend.context();p.execute();self.backend.count[kname]+=1;return out
 def backward(self,a,b,g):
  for x in (a,b,g):self.backend.valid(x)
  m,k=a.shape;k2,n=b.shape;require(k==k2 and g.shape==(m,n),'backward incompatible')
  kname=peer.POLICIES[POLICY][2];self.precheck(m,k,n,kname)
  da=self.backend.alloc((m,k));db=self.backend.alloc((k,n));av,bv,gv,dav,dbv=map(self.view,(a,b,g,da,db));p=peer.GemmBackwardPlan(self,Allocation,av,bv,gv,dav,dbv,policy=POLICY)
  require(p.bwd_mode=='fused' and p.bwd_kname==kname and p.scratch_bytes==0 and len(p._launches)==1,'unexpected fused plan')
  self.backend.context();p.execute();self.backend.count[kname]+=1;return da,db

def _load_physical(b):
 require_physical_admission();proof=C.CDLL(str(ROOT/'proved.so'))
 proof.rattle_gemm_verify_tile_safety.argtypes=[C.c_int64]*13;proof.rattle_gemm_verify_tile_safety.restype=C.c_int64
 proof.rattle_gemm_verify_disjoint.argtypes=[C.c_int64]*6;proof.rattle_gemm_verify_disjoint.restype=C.c_int64
 require(hasattr(b.cu,'cuFuncGetParamInfo'),'physical ABI attestation requires parameter introspection')
 funcs={}
 for n,s in SPECS.items():
  raw=(ROOT/'cubins'/s['cubin_file']).read_bytes();image=C.create_string_buffer(raw);mod,fn=PTR(),PTR()
  b.check(b.cu.cuModuleLoadData(C.byref(mod),C.cast(image,PTR)),'selfopt module load');b.modules.append(mod)
  b.check(b.cu.cuModuleGetFunction(C.byref(fn),mod,s['entry'].encode()),'selfopt entry')
  for attr,expect in [(1,s['smem_bytes']),(3,0),(4,s['regs']),(6,75)]:
   v=C.c_int();b.check(b.cu.cuFuncGetAttribute(C.byref(v),attr,fn),'selfopt attr');require(v.value==expect,'selfopt attribute mismatch')
  threads=C.c_int();b.check(b.cu.cuFuncGetAttribute(C.byref(threads),0,fn),'selfopt threads');require(threads.value>=s['threads'],'selfopt threads')
  ptrs,scalars=(3,14) if s['kind']=='gemm' else (5,7)
  for i,want in enumerate([(j*8,8) for j in range(ptrs)]+[(ptrs*8+j*4,4) for j in range(scalars)]):
   off,size=SZ(),SZ();b.check(b.cu.cuFuncGetParamInfo(fn,i,C.byref(off),C.byref(size)),'selfopt param ABI');require((off.value,size.value)==want,'selfopt ABI mismatch')
  funcs[n]=fn
 return Adapter(b,funcs,proof)

def gemm_provider(b,a,z):return b.selfopt.forward(a,z)
class RattleSelfOptBackend(RattleBackend):
 def __init__(self,*args,**kwargs):
  require_physical_admission() # BEFORE any CUDA init
  super().__init__(*args,**kwargs)
  try:self.selfopt=_load_physical(self)
  except BaseException:
   super().close();raise
 def gemm_backward(self,a,b,g):return self.selfopt.backward(a,b,g)
