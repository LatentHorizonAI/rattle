import ctypes as C, hashlib,json,itertools,random,sys
from pathlib import Path
root=Path(sys.argv[1])
def load(n,sha):
 p=root/n;assert hashlib.sha256(p.read_bytes()).hexdigest()==sha;return C.CDLL(str(p))
g=load('m1-grid/runs/final/gpu_mm_grid_proved.so','628de1d89a7dab8cd5a632dd3c4ad9ba0367f59109893807d1f56d7c6648b32a')
b=load('m4-barrier/runs/final/gpu_mm_barrier_proved.so','52a879ac99c051c0b0c8a4a9124fdf2ed58941ada60a41fca7c23e9222fdc4c4')
U=C.c_uint32; L=C.c_uint64
def bind(lib,name,types,result=U):
 f=getattr(lib,name);f.argtypes=types;f.restype=result;return f
block=bind(g,'gpu_mm_grid_sm75_block_ok',[U]*3);grid=bind(g,'gpu_mm_grid_sm75_grid_ok',[U]*3)
tid=bind(g,'gpu_mm_grid_thread_linear',[U]*6,L);cta=bind(g,'gpu_mm_grid_cta_linear',[U]*6,L)
warp=bind(g,'gpu_mm_grid_warp',[L],L);lane=bind(g,'gpu_mm_grid_lane',[L])
mask=bind(g,'gpu_mm_grid_lane_mask',[L,L]);arrival=bind(b,'gpu_mm_barrier_arrive',[U]*3,L)
released=bind(b,'gpu_mm_barrier_released',[U,U]);valid_count=bind(b,'gpu_mm_barrier_valid_count',[U,U])
valid_id=bind(b,'gpu_mm_barrier_valid_id',[U])
# Check exact host plan geometry against the proved native grid model.
# No GPU load here. The caller must still independently qualify the cubin and SASS control flow.
def validate_launch(m,k,n,kind,geometry):
 if type(m) is not int or type(k) is not int or type(n) is not int or not all(1 <= v <= 64 for v in (m,k,n)) or m*n>1024:
  raise ValueError("outside frozen training envelope")
 tm,tk,tn=((z+15)//16 for z in (m,k,n))
 expected= (tn,tm,1,16,16,1) if kind=="forward" else (max(tk,tn),tm+tk,1,16,16,1) if kind=="fused_backward" else None
 if expected is None or tuple(geometry)!=expected or block(*geometry[3:])!=1 or grid(*geometry[:3])!=1:
  raise ValueError("invalid or mismatched host plan geometry")
 return True
assert block(16,16,1)==1 and valid_count(256,256)==1
ids=set()
for y,x in itertools.product(range(16),repeat=2):
 t=tid(x,y,0,16,16,1);assert t==x+16*y and warp(t)==t//32 and lane(t)==t%32;ids.add(t)
assert len(ids)==256 and all(mask(256,w)==0xffffffff for w in range(8))
# All dimensions of the tiny admitted domain, reduced to tile categories for native grid checks.
shapes=0;geometries=set()
for m,k,n in itertools.product(range(1,65),repeat=3):
 if m*n>1024:continue
 shapes+=1;tm,tk,tn=((z+15)//16 for z in (m,k,n));geometries.add((tn,tm,tk,tn));geometries.add((max(tk,tn),tm+tk,tk,tn))
 assert validate_launch(m,k,n,'forward',(tn,tm,1,16,16,1)) and validate_launch(m,k,n,'fused_backward',(max(tk,tn),tm+tk,1,16,16,1))
for gx,gy,_,_ in geometries:
 assert grid(gx,gy,1)==1
 assert {cta(x,y,0,gx,gy,1) for y in range(gy) for x in range(gx)}==set(range(gx*gy))
# Independently check tiled output owner maps in boundary-focused and seeded shape fixtures.
rng=random.Random(97121);vs=[1,15,16,17,31,32,33,47,48,49,63,64]
tests=list(itertools.product(vs,repeat=3))+[tuple(rng.randint(1,64) for _ in range(3)) for _ in range(128)]
pairs=0;cells=0
for m,k,n in tests:
 if m*n>1024:continue
 for rows,cols in ((m,n),(m,k),(k,n)):
  seen=set()
  for gy,gx in itertools.product(range((rows+15)//16),range((cols+15)//16)):
   for y,x in itertools.product(range(16),repeat=2):
    r,c=16*gy+y,16*gx+x
    if r<rows and c<cols:
     idx=r*cols+c;assert idx not in seen;seen.add(idx)
  assert seen==set(range(rows*cols));pairs+=1;cells+=len(seen)
# Conditional barrier oracle: two epochs with every one of 256 threads arriving exactly once;
# standard count/id validity only, no claim emitted SASS actually satisfies premise.
for epoch in (0,1,0xffffffff):
 a=0
 for i in range(256):
  assert released(a,256)==int(i==255)
  packed=arrival(a,256,epoch);a=packed&0xffffffff
  assert packed>>32==((epoch+1)&0xffffffff if i==255 else epoch)
  assert a==(0 if i==255 else i+1)
neg=[block(16,16,5),grid(0,1,1),grid(1,65536,1),valid_count(255,256),valid_count(288,256),valid_id(16)]
assert neg==[0]*6
for bad in [(1,1,1,'forward',(2,1,1,16,16,1)),(1,1,1,'fused_backward',(1,1,1,16,16,1)),(65,1,1,'forward',(1,5,1,16,16,1)),(64,1,64,'forward',(4,4,1,16,16,1)),(1,1,1,'forward',(1,1,1,32,8,1)),(1,1,1,'unknown',(1,1,1,16,16,1))]:
 try: validate_launch(*bad)
 except ValueError: pass
 else: raise AssertionError('false plan accepted')
print(json.dumps({'native_DSO_grid':'628de1d89a7dab8cd5a632dd3c4ad9ba0367f59109893807d1f56d7c6648b32a','native_DSO_barrier':'52a879ac99c051c0b0c8a4a9124fdf2ed58941ada60a41fca7c23e9222fdc4c4','admitted_shapes':shapes,'distinct_geometry_cases':len(geometries),'grid_cta_bijection':True,'thread_lane_checks':256,'tile_output_cases':pairs,'tile_cells':cells,'conditional_barrier_arrivals':768,'negative_geometry_controls':len(neg)+6,'validated_plan_cases':2*shapes,'physical_cuda':False,'scope':'Host geometry and model-conditional barrier, not actual SASS control flow or DRF proof'}))
