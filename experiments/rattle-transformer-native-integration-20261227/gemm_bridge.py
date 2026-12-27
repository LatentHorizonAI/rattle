#!/usr/bin/env python3
"""Bridge exact published GEMM plan to guarded two-dimensional training backend.
No numerical fallback; the original plan and pinned mode12/0 bytes are unchanged.
"""
import ctypes as C,hashlib,importlib.util,math,sys
from pathlib import Path
from gpu_backend import U64,U32,require
PEER_SHA="a9d3470fc95a84e3a73049be450d25bd3721d4bb2b9a6a13e3f27dbc94a70942"
PEER_BLOB="9da18cc2dd1457926bd834ed70752eeb38a5b3df"
PEER_COMMIT="da4227adc226bd31d68bb102cc0f54cdd73a5d84"
PROVENANCE={"source_commit":PEER_COMMIT,"source_blob":PEER_BLOB,"source_sha256":PEER_SHA,
 "mode0":"3487c71db563e7176b633321f8215b6144482b83177bdafe079727cefcbf1a2a",
 "mode12":"e04c6e9f4e74410cc192c0e2adb7b6ed277df148282879cb695a121817014702",
 "launch_threads":128,"scope":"Exact peer physical GEMM plan, batch=1 bridge only; graph integration CPU mock until physical parity."}
def load_peer():
 p=Path(__file__).with_name("rattle_batched_gemm.py")
 require(hashlib.sha256(p.read_bytes()).hexdigest()==PEER_SHA,"peer GEMM source identity")
 spec=importlib.util.spec_from_file_location("pinned_rattle_batched_gemm",p)
 require(spec and spec.loader,"peer GEMM import spec")
 m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m);return m
peer=load_peer()
class Allocation:
 def __init__(self,driver,buffer):
  self.driver=driver;self.buffer=driver.backend.valid(buffer);self.ptr=buffer.ptr;self.size=buffer.size
  require(type(self.ptr) is int and self.ptr>0 and self.ptr%4==0 and self.ptr+4*self.size<=2**64,"device span")
  driver.reg.append(self)
class Adapter:
 def __init__(self,b):
  self.backend=b;self.cu=b.cu;self.stream=b.stream;self.device=b.dev;self.check=b.check;self.reg=[]
  b.context()
 def scratch(self,driver,shape):
  require(driver is self and isinstance(shape,tuple) and len(shape)==1 and type(shape[0]) is int and shape[0]>0,"peer scratch shape")
  return Allocation(self,self.backend.alloc((1,shape[0])))
 def span(self,p,n):
  require(type(p) is int and type(n) is int and p%4==0 and n>0 and p>0 and p+n<=2**64,"span arguments")
  found=[x for x in self.reg if x.ptr<=p and p+n<=x.ptr+4*x.size]
  require(len(found)==1,"unowned, ambiguous or out-of-bounds peer subspan")
  self.backend.valid(found[0].buffer);return found[0]
 def run(self,mode,dst,x,z,a,b,n):
  require(type(mode) is int and mode in (0,12),"only pinned GEMM modes")
  require(type(n) is int and 0<n<=peer.ROW_TILE and math.isfinite(b),"GEMM launch row/bias domain")
  require(mode==12 and type(a) is int and 1<=a<=peer.K_TILE or mode==0 and type(a) in (int,float) and math.isfinite(a),"GEMM launch scalar domain")
  dx=self.span(dst,n*4);xx=self.span(x,(n*a if mode==12 else n)*4);zx=self.span(z,(a if mode==12 else n)*4)
  require(dx is not xx and dx is not zx and dst==dx.ptr and x==xx.ptr and z==zx.ptr,"GEMM scratch alias or offset")
  # Identical six-argument mode ABI and 128-thread block to physical peer.
  av=U32(a) if mode==12 else C.c_float(a)
  self.backend.launch("mode"+str(mode),[U64(dst),U64(x),U64(z),av,C.c_float(b),U32(n)],(n+127)//128,128)

class GuardedCopies(peer.DeviceCopies):
 def rect(self,dst,dst_pitch,src,src_pitch,width,height,dst_capacity,src_capacity):
  # Parent's actual ABI/pitch/capacity checks are retained. Additionally map
  # capacities and span to live backend allocations, reject shared allocations.
  d=self.driver
  require(all(type(v) is int and v>0 for v in (dst_pitch,src_pitch,width,height,dst_capacity,src_capacity)),"copy domain")
  da=d.span(dst,dst_capacity);sa=d.span(src,src_capacity)
  require(da is not sa,"copy source/destination alias")
  require((height-1)*dst_pitch+width<=dst_capacity and (height-1)*src_pitch+width<=src_capacity,"copy extent")
  d.backend.context()
  super().rect(dst,dst_pitch,src,src_pitch,width,height,dst_capacity,src_capacity)
  d.backend.copy_bytes+=width*height

def gemm_provider(b,a,z):
 b.valid(a);b.valid(z);m,k=a.shape;k2,n=z.shape
 require(k==k2 and k<=peer.K_TILE and 0<m*n<=1048576,"batch=1 output shape")
 # A and B may be the same read-only buffer (matrices of same square shape).
 c=b.alloc((m,n));d=Adapter(b);aa=Allocation(d,a);zz=aa if z is a else Allocation(d,z);cc=Allocation(d,c)
 av=peer.View(aa,(1,m,k));bv=peer.View(zz,(1,k,n));cv=peer.View(cc,(1,m,n))
 cp=GuardedCopies(d);plan=peer.GemmPlan(d,d.scratch,av,bv,cv,cp)
 plan.execute()
 # Scratch lifetime is owned by backend until its synchronized step cleanup.
 # No download, host arithmetic, implicit device/context switch or alternate kernel.
 return c
