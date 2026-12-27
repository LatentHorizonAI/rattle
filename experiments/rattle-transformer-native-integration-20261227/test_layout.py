"""Actual RattleBackend layout methods run against a bounded CPU memory mock.
No claim of native CUDA execution or numerical GPU parity."""
import math,json,numpy as np
from pathlib import Path
from gpu_backend import RattleBackend,Buffer,GUARD,sha,PINNED
from pinned_softmax_adapter import launch_geometry
class Memory:
 def __init__(self,b):self.b=b
 def cuMemcpyDtoDAsync_v2(self,d,s,n,stream):
  def find(p):
   for base,buf in self.b.buffers.items():
    if buf.ptr<=p and p+n<=buf.ptr+buf.size*4:return self.b.raw[base],p-buf.ptr
   raise RuntimeError('mock span fail')
  a,i=find(d);b,j=find(s);a[i:i+n]=b[j:j+n]
  return 0
class Mock(RattleBackend):
 def __init__(self):
  self.buffers={};self.raw={};self.copy_bytes=0;self.p=4096;self.stream=None;self.cu=Memory(self);self.launches=[]
  m=json.loads(Path('rattle_emitted_v2_meta.json').read_bytes());self.kernels={'soft'+str(k['id']):(None,None,k) for k in m['kernels']}
 def alloc(self,shape):
  n=math.prod(shape);b=Buffer(self,self.p,tuple(shape));self.p+=((n*4+4095)//4096+1)*4096
  self.buffers[b.base]=b;self.raw[b.base]=bytearray(n*4);return b
 def zeros(self,shape):return self.alloc(shape)
 def mk(self,a):
  a=np.ascontiguousarray(a,np.float32);b=self.alloc(a.shape);self.raw[b.base][:]=a.tobytes();return b
 def data(self,b):return np.frombuffer(self.raw[b.base],np.float32).reshape(b.shape)
 def launch(self,k,args,grid,block):
  self.launches.append((k,[v.value for v in args],grid,block))
def reject(f):
 try:f()
 except (RuntimeError,ValueError,AssertionError):return 1
 raise AssertionError('malformed operation accepted')
rng=np.random.default_rng(772202);count=0;values=0
for _ in range(128):
 b=Mock();r,c=map(int,rng.integers(1,17,size=2));x=rng.normal(size=(r,c)).astype(np.float32);a=b.mk(x)
 t=b.transpose(a);assert np.array_equal(b.data(t),x.T);count+=1;values+=x.size
 r0=int(rng.integers(r));r1=int(rng.integers(r0+1,r+1));c0=int(rng.integers(c));c1=int(rng.integers(c0+1,c+1))
 sl=b.slice2(a,r0,r1,c0,c1);assert np.array_equal(b.data(sl),x[r0:r1,c0:c1]);count+=1;values+=sl.size
 sc=b.scatter2(sl,(r,c),r0,r1,c0,c1);ref=np.zeros_like(x);ref[r0:r1,c0:c1]=x[r0:r1,c0:c1];assert np.array_equal(b.data(sc),ref);count+=1;values+=x.size
 for axis in (0,1):
  q=b.concat([a,a],axis);assert np.array_equal(b.data(q),np.concatenate([x,x],axis));count+=1;values+=q.size
b=Mock();a=b.mk(np.arange(16,dtype=np.float32).reshape(4,4));bad=Mock().mk(np.ones((2,2),np.float32))
negative=sum(reject(f) for f in [lambda:b.copy(a,0,a,0,1),lambda:b.copy(a,15,a,0,2),lambda:b.copy(a,-1,a,0,1),lambda:b.copy(a,0,bad,0,1),lambda:b.copy(a,0,a,3,0),lambda:b.slice2(a,0,5,0,4),lambda:b.slice2(a,1,1,0,4),lambda:b.scatter2(a,(4,4),0,3,0,4),lambda:b.concat([a,bad],0),lambda:b.concat([a],2),lambda:b.concat([],0),lambda:b.valid(Buffer(b,a.base,a.shape))])
# Validate real adapter launch argument assembly on every prefix width and output width.
softcases=0
for r in (1,2,16,17):
 for c in (1,2,3,4,5,6,7,8,16,32,33,64,128):
  b=Mock();x=b.alloc((r,c));g=b.alloc((r,c))
  z=b.softmax(x);dz=b.softmax_backward(z,g)
  reg,grid=launch_geometry(r,c,True)
  k,args,gri,bl=b.launches[0]
  assert k=='soft'+str(reg) and args==[x.ptr,z.ptr,r,c,0] and grid==gri and bl==b.kernels[k][2]['block_x']
  k,args,gri,bl=b.launches[1]
  assert k=='soft'+str(reg+6) and args==[z.ptr,g.ptr,dz.ptr,r,c] and grid==gri and bl==b.kernels[k][2]['block_x']
  softcases+=2
 assert negative==12
print(json.dumps({'scope':'Actual staged layout/ABI dispatch methods with CPU memory mock, no CUDA execution','layout_cases':count,'copied_value_checks':values,'softmax_launch_frames':softcases,'malformed_controls_rejected':negative,'metadata_sha256':sha(Path('rattle_emitted_v2_meta.json').read_bytes()),'pinned_modes':PINNED},indent=2))
