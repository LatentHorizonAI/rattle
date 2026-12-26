# SPDX-License-Identifier: Apache-2.0
# Staged only; physical test requires explicit fee/lease/admission.
import ctypes as C,gzip,hashlib,json,math,pathlib,struct,sys
D=pathlib.Path(sys.argv[1]).resolve();kernel=D/'fixed2_direct.cubin';model=D/'fixed2_model_rows.json.gz'
assert hashlib.sha256(kernel.read_bytes()).hexdigest()=='c196755fa9da9fcce7728bc8953e014b4bd4b0dddf15f10f18d3e56f21b32f29'
assert hashlib.sha256(model.read_bytes()).hexdigest()=='a7f7ca5f45b254b37a9a940dc9c6a0718fd36be018cceaaa48d25ef622defd70'
raw=gzip.decompress(model.read_bytes());assert hashlib.sha256(raw).hexdigest()=='047ea610dfaca2e0f0cad32781a31703a32db365bf7ec639d3bd70382be97daf'
rows=json.loads(raw);assert len(rows)==589
lib=C.CDLL('libcuda.so.1')
VP=C.c_void_p; U=C.c_uint; I=C.c_int; U64=C.c_uint64; SZ=C.c_size_t
def fn(n,t):
 f=getattr(lib,n);f.argtypes=t;f.restype=C.c_int;return f
def call(f,*a):
 rc=f(*a)
 if rc:raise RuntimeError(f'{f.__name__} CUDA error {rc}')
init=fn('cuInit',[U]);get=fn('cuDeviceGet',[C.POINTER(I),I]);attr=fn('cuDeviceGetAttribute',[C.POINTER(I),I,I])
create=fn('cuCtxCreate_v2',[C.POINTER(VP),U,I]);destroy=fn('cuCtxDestroy_v2',[VP])
load=fn('cuModuleLoad',[C.POINTER(VP),C.c_char_p]);unload=fn('cuModuleUnload',[VP])
getfun=fn('cuModuleGetFunction',[C.POINTER(VP),VP,C.c_char_p])
alloc=fn('cuMemAlloc_v2',[C.POINTER(U64),SZ]);free=fn('cuMemFree_v2',[U64])
h2d=fn('cuMemcpyHtoD_v2',[U64,VP,SZ]);d2h=fn('cuMemcpyDtoH_v2',[VP,U64,SZ])
launch=fn('cuLaunchKernel',[VP,U,U,U,U,U,U,U,VP,C.POINTER(VP),C.POINTER(VP)]);sync=fn('cuCtxSynchronize',[])
def val(w):return struct.unpack('<f',struct.pack('<I',w))[0]
def push(p,data):
 x=C.create_string_buffer(data);call(h2d,U64(p),C.cast(x,VP),len(data))
def pull(p,n):
 x=C.create_string_buffer(n);call(d2h,C.cast(x,VP),U64(p),n);return x.raw
CNY=bytes([0x9b])*16;OUT=struct.pack('<IIII',*[0x7fc12345]*4);M=2**64-1
stats={'rows':0,'component_checks':0,'prob_interval_failures':0,'vjp_interval_failures':0,'canary_failures':0,'input_mutations':0,'max_abs_probability_error':0.,'max_abs_vjp_error_scaled':0.,'max_probability_sum_error':0.,'max_vjp_sum_error_scaled':0.}
out=[]
call(init,0);dev=I();call(get,C.byref(dev),0);major=I();minor=I();call(attr,C.byref(major),75,dev);call(attr,C.byref(minor),76,dev);assert (major.value,minor.value)==(7,5)
ctx=VP();mod=VP();fun=VP();base=[]
call(create,C.byref(ctx),0,dev)
try:
 call(load,C.byref(mod),str(kernel).encode());call(getfun,C.byref(fun),mod,b'fixed2_softmax_vjp')
 for _ in range(2):
  p=U64();call(alloc,C.byref(p),48);base.append(p.value)
 a,b=[x+16 for x in base]
 assert 0<a<=M-16 and 0<b<=M-16 and a%16==b%16==0 and (a+16<=b or b+16<=a)
 args=[U64(a),U64(b)];argv=(VP*2)(*(C.cast(C.byref(x),VP) for x in args))
 for i,row in enumerate(rows):
  x=row['x'];g=row['g'];assert len(x)==len(g)==2 and all((w&0x7fffffff)<=0x42000000 for w in x) and all((w&0x7fffffff)<=0x49800000 for w in g)
  src=CNY+struct.pack('<IIII',*(x+g))+CNY
  push(base[0],src);push(base[1],CNY+OUT+CNY)
  call(launch,fun,1,1,1,1,1,1,0,None,argv,None);call(sync)
  y=pull(base[1],48);stats['canary_failures']+=int(y[:16]!=CNY or y[32:]!=CNY);stats['input_mutations']+=int(pull(base[0],48)!=src)
  p=list(struct.unpack('<II',y[16:24]));v=list(struct.unpack('<II',y[24:32]))
  for w,ab in zip(p,row['prob_intervals']):stats['prob_interval_failures']+=int(not math.isfinite(val(w)) or not val(ab[0])<=val(w)<=val(ab[1]))
  for w,ab in zip(v,row['vjp_intervals']):stats['vjp_interval_failures']+=int(not math.isfinite(val(w)) or not val(ab[0])<=val(w)<=val(ab[1]))
  G=max(1.,max(abs(val(w)) for w in g))
  stats['max_abs_probability_error']=max(stats['max_abs_probability_error'],max(abs(val(w)-float(q)) for w,q in zip(p,row['reference_p'])))
  stats['max_abs_vjp_error_scaled']=max(stats['max_abs_vjp_error_scaled'],max(abs(val(w)-float(q))/G for w,q in zip(v,row['reference_v'])))
  stats['max_probability_sum_error']=max(stats['max_probability_sum_error'],abs(sum(map(val,p))-1))
  stats['max_vjp_sum_error_scaled']=max(stats['max_vjp_sum_error_scaled'],abs(sum(map(val,v)))/G)
  stats['rows']+=1;stats['component_checks']+=4;out.append({'id':i,'p':p,'vjp':v})
finally:
 for p in base:call(free,U64(p))
 if mod.value:call(unload,mod)
 call(destroy,ctx)
data=json.dumps(out,separators=(',',':')).encode();(D/'fixed2_device_rows.json.gz').write_bytes(gzip.compress(data,mtime=0))
stats['raw_sha256']=hashlib.sha256(data).hexdigest();stats['gzip_sha256']=hashlib.sha256((D/'fixed2_device_rows.json.gz').read_bytes()).hexdigest()
stats['cubin_sha256']=hashlib.sha256(kernel.read_bytes()).hexdigest();stats['pass']=not any(stats[k] for k in ('prob_interval_failures','vjp_interval_failures','canary_failures','input_mutations'))
(D/'fixed2_device_result.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats));sys.exit(0 if stats['pass'] else 1)
