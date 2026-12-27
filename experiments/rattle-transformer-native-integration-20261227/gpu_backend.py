"""Direct sm75 Rattle GPU layer primitives for the staged Transformer graph.

No PyTorch in this candidate backend. All trainable arithmetic is dispatched to
pinned emitted cubins. Data layout copies are CUDA driver D2D operations only.
The GEMM provider is a separately qualified peer adapter: NO local GEMM fallback.
This source is staged; no physical qualification yet.
"""
import ctypes as C
import hashlib,json,math,re
from pathlib import Path
import numpy as np
from pinned_softmax_adapter import verify_inputs,launch_geometry
PINNED={'mode0.cubin': '3487c71db563e7176b633321f8215b6144482b83177bdafe079727cefcbf1a2a', 'mode1.cubin': '63ecca1350ee740c39e843e244c8059857d6bc6deda2c7d98ae78473d155c00f', 'mode4.cubin': 'b4b5011d4c81cc3574ac1f5c527ba6a715d6d233a05b61f76c3285ca62e0f535', 'mode5.cubin': '4b6ce12ebfafa4444f92499ad77c1cdd7af4cbea82ba3946263f1ca73fd40b46', 'mode7.cubin': '085c52abb240ba803fcb0c556f7ce05e5a79a49609a0d3ff6807f8d85b59dace', 'mode9.cubin': 'e1a79032168c08b819c6365e50986f0b478e61197688ab0dee6c227cd6aa7f41', 'mode12.cubin': 'e04c6e9f4e74410cc192c0e2adb7b6ed277df148282879cb695a121817014702', 'swiglu_sm75.cubin': '71ea1ddbe75a0188c35e076e8449efca0b2b499dd8b058fb86023004c8c74c62'}
GUARD=32; CANARY=0x4640e400
MAX_BYTES=128*1024*1024; MAX_ELEMENTS=1024*1024
U64=C.c_uint64; U32=C.c_uint32; PTR=C.c_void_p; SZ=C.c_size_t
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
class Buffer:
 def __init__(self,owner,base,shape):
  self.owner=owner;self.base=base;self.shape=tuple(shape);self.size=math.prod(shape);self.ptr=base+GUARD*4
class RattleBackend:
 """GEMM provider contract: callable backend.gemm_provider(backend,A,B)->Buffer.
 It must exclusively use backend's pinned mode12/mode0/device copies, report proof
 provenance, and not download dynamic values. Numerical candidate fails closed if absent.
 """
 def __init__(self,elt_dir,softmax_dir,gemm_provider,device=0):
  require(callable(gemm_provider),'qualified separate GEMM provider required')
  self.gemm_provider=gemm_provider;self.buffers={};self.modules=[];self.kernels={};self.count={};self.copy_bytes=0;self.bytes=0;self.peak_bytes=0;self.const={}
  # Verify every byte before CUDA initialization.
  ims={n:(Path(elt_dir)/n).read_bytes() for n in PINNED}
  for n,raw in ims.items():require(len(raw)==2984 and sha(raw)==PINNED[n],f'pinned image mismatch {n}')
  soft,prov=verify_inputs(softmax_dir);self.provenance={'elementwise':{n:sha(raw) for n,raw in ims.items()},'softmax':prov}
  self.cu=C.CDLL('libcuda.so.1')
  sig={
   'cuInit':[U32],'cuDeviceGet':[C.POINTER(C.c_int),C.c_int],
   'cuDeviceComputeCapability':[C.POINTER(C.c_int),C.POINTER(C.c_int),C.c_int],
   'cuDevicePrimaryCtxRetain':[C.POINTER(PTR),C.c_int],'cuDevicePrimaryCtxRelease_v2':[C.c_int],
   'cuCtxSetCurrent':[PTR],'cuCtxSynchronize':[],'cuCtxGetCurrent':[C.POINTER(PTR)],'cuMemGetInfo_v2':[C.POINTER(SZ),C.POINTER(SZ)],
   'cuStreamCreate':[C.POINTER(PTR),U32],'cuStreamSynchronize':[PTR],'cuStreamDestroy_v2':[PTR],
   'cuModuleLoadData':[C.POINTER(PTR),PTR],'cuModuleGetFunction':[C.POINTER(PTR),PTR,C.c_char_p],'cuModuleUnload':[PTR],
   'cuFuncGetAttribute':[C.POINTER(C.c_int),C.c_int,PTR],
   'cuMemAlloc_v2':[C.POINTER(U64),SZ],'cuMemFree_v2':[U64],
   'cuMemsetD32Async':[U64,U32,SZ,PTR],
   'cuMemcpyHtoD_v2':[U64,PTR,SZ],'cuMemcpyDtoH_v2':[PTR,U64,SZ],
   'cuMemcpyDtoDAsync_v2':[U64,U64,SZ,PTR],
   'cuLaunchKernel':[PTR,U32,U32,U32,U32,U32,U32,U32,PTR,C.POINTER(PTR),PTR],
  }
  for n,a in sig.items():f=getattr(self.cu,n);f.argtypes=a;f.restype=C.c_int
  if hasattr(self.cu,'cuFuncGetParamInfo'):
   self.cu.cuFuncGetParamInfo.argtypes=[PTR,SZ,C.POINTER(SZ),C.POINTER(SZ)];self.cu.cuFuncGetParamInfo.restype=C.c_int
  self.check(self.cu.cuInit(0),'init');self.dev=C.c_int();self.check(self.cu.cuDeviceGet(C.byref(self.dev),device),'device')
  maj,mino=C.c_int(),C.c_int();self.check(self.cu.cuDeviceComputeCapability(C.byref(maj),C.byref(mino),self.dev),'capability');require((maj.value,mino.value)==(7,5),'sm75 only')
  self.ctx=PTR();self.stream=PTR();retained=False
  try:
   self.check(self.cu.cuDevicePrimaryCtxRetain(C.byref(self.ctx),self.dev),'primary context');retained=True;self.check(self.cu.cuCtxSetCurrent(self.ctx),'context')
   free,total=SZ(),SZ();self.check(self.cu.cuMemGetInfo_v2(C.byref(free),C.byref(total)),'free memory');require(free.value>=1024**3,'insufficient free VRAM')
   self.check(self.cu.cuStreamCreate(C.byref(self.stream),1),'stream')
   for n,raw in ims.items():
    key=n.removesuffix('.cubin');self.load(key,raw,b'rgpu_tensor_f32',None)
   for spec,raw in soft:self.load('soft'+str(spec['id']),raw,spec['entry'].encode(),spec)
  except BaseException:
   for m in reversed(self.modules):self.cu.cuModuleUnload(m)
   if self.stream.value:self.cu.cuStreamDestroy_v2(self.stream)
   if retained:self.cu.cuDevicePrimaryCtxRelease_v2(self.dev)
   raise
 def check(self,rc,msg):require(rc==0,f'CUDA {msg} rc={rc}')
 def context(self):
  p=PTR();self.check(self.cu.cuCtxGetCurrent(C.byref(p)),'current');require(p.value==self.ctx.value,'CUDA context drift')
 def load(self,key,raw,entry,spec):
  image=C.create_string_buffer(raw);module,fun=PTR(),PTR()
  self.check(self.cu.cuModuleLoadData(C.byref(module),C.cast(image,PTR)),'module load')
  self.modules.append(module);self.check(self.cu.cuModuleGetFunction(C.byref(fun),module,entry),'kernel lookup');self.kernels[key]=(module,fun,spec)
  if spec is None:
   for k,want in [(0,256),(6,75)]:
    v=C.c_int();self.check(self.cu.cuFuncGetAttribute(C.byref(v),k,fun),'native kernel attribute');require(v.value>=want if k==0 else v.value==want,'native kernel attrs')
   if hasattr(self.cu,'cuFuncGetParamInfo'):
    for i,want in enumerate([(0,8),(8,8),(16,8),(24,4),(28,4),(32,4)]):
     off,size=SZ(),SZ();self.check(self.cu.cuFuncGetParamInfo(fun,i,C.byref(off),C.byref(size)),'native param ABI');require((off.value,size.value)==want,'native ABI')
  if spec is not None:
   a={}
   for n,k in [('max_threads',0),('static_shared',1),('local_bytes',3),('registers',4),('binary_sm',6)]:
    v=C.c_int();self.check(self.cu.cuFuncGetAttribute(C.byref(v),k,fun),'kernel attribute');a[n]=v.value
   reg=int(re.search(r'Used (\d+) registers',spec['ptxas_info']).group(1));sh=re.search(r'(\d+) bytes smem',spec['ptxas_info'])
   require(a['max_threads']>=spec['block_x'] and a['binary_sm']==75 and a['registers']==reg and a['static_shared']==(int(sh.group(1)) if sh else 0) and a['local_bytes']==0,'softmax attrs')
   if hasattr(self.cu,'cuFuncGetParamInfo'):
    layout=[(0,8),(8,8),(16,4),(20,4),(24,4)] if spec['direction']=='fwd' else [(0,8),(8,8),(16,8),(24,4),(28,4)]
    for i,want in enumerate(layout):
     off,size=SZ(),SZ();self.check(self.cu.cuFuncGetParamInfo(fun,i,C.byref(off),C.byref(size)),'param ABI');require((off.value,size.value)==want,'softmax ABI')
 def valid(self,x):
  require(isinstance(x,Buffer) and x.owner is self and self.buffers.get(x.base) is x,'stale/foreign device buffer')
  require(len(x.shape)==2 and all(type(v) is int and v>0 for v in x.shape) and x.size<=MAX_ELEMENTS,'matrix domain')
  return x
 def alloc(self,shape):
  shape=tuple(shape);require(len(shape)==2 and all(type(x) is int and x>0 for x in shape),'shape')
  n=math.prod(shape);size=(n+2*GUARD)*4;require(0<n<=MAX_ELEMENTS and self.bytes+size<=MAX_BYTES,'allocation cap')
  p=U64();self.check(self.cu.cuMemAlloc_v2(C.byref(p),size),'alloc')
  require(p.value>0 and p.value%4==0 and p.value+size<=2**64,'allocation address span')
  b=Buffer(self,p.value,shape);self.buffers[b.base]=b;self.bytes+=size;self.peak_bytes=max(self.peak_bytes,self.bytes)
  self.check(self.cu.cuMemsetD32Async(b.base,CANARY,GUARD,self.stream),'left guard')
  self.check(self.cu.cuMemsetD32Async(b.ptr+4*n,CANARY,GUARD,self.stream),'right guard')
  return b
 def sync(self):self.context();self.check(self.cu.cuStreamSynchronize(self.stream),'sync')
 def upload(self,x):
  a=np.ascontiguousarray(x,dtype=np.float32);require(a.ndim==2,'upload rank');b=self.alloc(a.shape);self.sync()
  self.check(self.cu.cuMemcpyHtoD_v2(b.ptr,C.c_void_p(a.ctypes.data),a.nbytes),'fixed data/checkpoint upload')
  self.check(self.cu.cuCtxSynchronize(),'finish pageable upload before private stream')
  return b
 def download(self,x):
  self.valid(x);self.sync();a=np.empty(x.shape,np.float32)
  self.check(self.cu.cuMemcpyDtoH_v2(C.c_void_p(a.ctypes.data),x.ptr,a.nbytes),'checkpoint/validation read')
  return a
 def zeros(self,shape):
  b=self.alloc(shape);self.check(self.cu.cuMemsetD32Async(b.ptr,0,b.size,self.stream),'zero fill');return b
 def ones(self,shape):
  shape=tuple(shape);key=('ones',shape)
  if key not in self.const:
   b=self.alloc(shape);self.check(self.cu.cuMemsetD32Async(b.ptr,0x3f800000,b.size,self.stream),'one fill');self.const[key]=b
  return self.const[key]
 def launch(self,key,args,grid,block):
  self.context();require(1<=grid<=65535 and 32<=block<=1024 and block%32==0,'launch shape')
  fun=self.kernels[key][1];p=(PTR*len(args))(*[C.cast(C.byref(v),PTR) for v in args])
  self.check(self.cu.cuLaunchKernel(fun,grid,1,1,block,1,1,0,self.stream,p,None),'launch '+key);self.count[key]=self.count.get(key,0)+1
 def elt(self,key,x,z,a,b):
  self.valid(x);self.valid(z);require(x.shape==z.shape,'elementwise shape');require(math.isfinite(a) and math.isfinite(b),'scalar domain')
  out=self.alloc(x.shape);n=x.size
  self.launch(key,[U64(out.ptr),U64(x.ptr),U64(z.ptr),C.c_float(a),C.c_float(b),U32(n)],(n+255)//256,256)
  return out
 def launch_mode12(self,out,A,x,bias=0.):
  self.valid(out);self.valid(A);self.valid(x);m,k=A.shape
  require(x.shape==(k,1) and out.shape==(m,1) and 1<=k<=1024 and out not in (A,x) and math.isfinite(bias),'mode12 domain')
  self.launch('mode12',[U64(out.ptr),U64(A.ptr),U64(x.ptr),U32(k),C.c_float(bias),U32(m)],(m+255)//256,256)
  return out
 def axpby(self,x,z,a,b):return self.elt('mode0',x,z,a,b)
 def mul(self,x,z):return self.elt('mode1',x,z,1.,0.)
 def rsqrt(self,x,eps):require(eps>0 and math.isfinite(eps),'epsilon');return self.elt('mode9',self.ones(x.shape),x,1.,eps)
 def sigmoid(self,x):
  e=self.elt('mode4',x,self.zeros(x.shape),-math.log2(math.e),0.)
  return self.elt('mode7',self.ones(x.shape),e,1.,1.)
 def swiglu(self,x,z):return self.elt('swiglu_sm75',x,z,-math.log2(math.e),1.)
 def log(self,x):return self.elt('mode5',x,self.zeros(x.shape),math.log(2.),0.)
 def gemm(self,a,b):
  self.valid(a);self.valid(b);require(a.shape[1]==b.shape[0] and a.shape[1]<=1024,'gemm shape')
  c=self.gemm_provider(self,a,b);self.valid(c);require(c.shape==(a.shape[0],b.shape[1]) and c not in (a,b),'gemm output');return c
 def copy(self,d,do,s,so,n):
  self.valid(s);self.valid(d)
  require(all(type(k) is int for k in (do,so,n)) and 0<=do and 0<=so and n>0 and do+n<=d.size and so+n<=s.size,'copy span')
  require(d is not s or do+n<=so or so+n<=do,'copy overlap')
  self.check(self.cu.cuMemcpyDtoDAsync_v2(d.ptr+4*do,s.ptr+4*so,4*n,self.stream),'D2D layout copy');self.copy_bytes+=4*n
 def transpose(self,a):
  self.valid(a);r,c=a.shape;z=self.alloc((c,r))
  # Simple conservative permutation. Peer GEMM may supply more efficient layout.
  for i in range(r):
   for j in range(c):self.copy(z,j*r+i,a,i*c+j,1)
  return z
 def slice2(self,a,r0,r1,c0,c1):
  self.valid(a);r,c=a.shape;require(0<=r0<r1<=r and 0<=c0<c1<=c,'slice bounds')
  w=c1-c0;z=self.alloc((r1-r0,w))
  for i in range(r0,r1):self.copy(z,(i-r0)*w,a,i*c+c0,w)
  return z
 def scatter2(self,a,shape,r0,r1,c0,c1):
  self.valid(a);r,c=shape;require(0<=r0<r1<=r and 0<=c0<c1<=c and a.shape==(r1-r0,c1-c0),'scatter bounds')
  w=c1-c0;z=self.zeros((r,c))
  for i in range(r0,r1):self.copy(z,i*c+c0,a,(i-r0)*w,w)
  return z
 def concat(self,items,axis):
  require(bool(items) and axis in (0,1),'concat args')
  for a in items:self.valid(a)
  if axis==0:
   c=items[0].shape[1];require(all(a.shape[1]==c for a in items),'concat rows');z=self.alloc((sum(a.shape[0] for a in items),c));off=0
   for a in items:self.copy(z,off,a,0,a.size);off+=a.size
  else:
   r=items[0].shape[0];require(all(a.shape[0]==r for a in items),'concat cols');c=sum(a.shape[1] for a in items);z=self.alloc((r,c));off=0
   for a in items:
    w=a.shape[1]
    for i in range(r):self.copy(z,i*c+off,a,i*w,w)
    off+=w
  return z
 def soft(self,x,g=None):
  self.valid(x);r,c=x.shape;aligned=x.ptr%16==0
  if g is not None:self.valid(g);require(g.shape==x.shape,'softmax grad shape');aligned=aligned and g.ptr%16==0
  z=self.alloc(x.shape);reg,grid=launch_geometry(r,c,aligned and z.ptr%16==0);kid=reg+(6 if g is not None else 0)
  spec=self.kernels['soft'+str(kid)][2];args=[U64(x.ptr)]
  if g is not None:args.append(U64(g.ptr))
  args.extend([U64(z.ptr),U32(r),U32(c)])
  if g is None:args.append(U32(0)) # exact unmasked prefix inputs; no causal flag.
  self.launch('soft'+str(kid),args,grid,spec['block_x']);return z
 def softmax(self,x):return self.soft(x)
 def softmax_backward(self,p,g):return self.soft(p,g)
 def check_guards(self):
  self.sync();arr=(U32*GUARD)()
  for b in self.buffers.values():
   for ptr in [b.base,b.ptr+b.size*4]:
    self.check(self.cu.cuMemcpyDtoH_v2(C.cast(arr,PTR),ptr,GUARD*4),'guard read');require(all(v==CANARY for v in arr),'canary changed')
 def release_except(self,keep):
  self.sync();k={b.base for b in keep}|{b.base for b in self.const.values()}
  for base in list(self.buffers):
   if base not in k:
    b=self.buffers.pop(base);self.check(self.cu.cuMemFree_v2(base),'release');self.bytes-=(b.size+2*GUARD)*4
 def close(self):
  self.release_except([]);self.const.clear();self.release_except([])
  for m in reversed(self.modules):self.check(self.cu.cuModuleUnload(m),'unload')
  self.check(self.cu.cuStreamDestroy_v2(self.stream),'stream destroy');self.check(self.cu.cuDevicePrimaryCtxRelease_v2(self.dev),'context release')
