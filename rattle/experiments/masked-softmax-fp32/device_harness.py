# SPDX-License-Identifier: Apache-2.0
# Actual CUDA Driver API test harness for the separately vendor-assembled cubin.
# Use only after fresh lease, no-active-job, temperature, memory and cost admission.
import ctypes as C, gzip, hashlib, json, math, pathlib, struct, sys, time, subprocess
ROOT=pathlib.Path(sys.argv[1]).resolve()
ELF=ROOT/'masked_softmax_vjp.cubin'; MODEL=ROOT/'model_rows.json.gz'
assert hashlib.sha256(ELF.read_bytes()).hexdigest()=='a675ee6f74f8588dc88b825a82b3846c4f649cd0c21916092f6efebb917ce102'
assert hashlib.sha256(MODEL.read_bytes()).hexdigest()=='4b432925e7436e72d2d4e66228aaab1de2aba6a6504c90e39f8530eb12130689'
raw=gzip.decompress(MODEL.read_bytes())
assert hashlib.sha256(raw).hexdigest()=='4ccfe99a805d84f8efea3569285574aae3cdb8db22bbd020962b31aed033dcb2'
rows=json.loads(raw);assert len(rows)==68
lib=C.CDLL('libcuda.so.1')
def fn(name,types):
 f=getattr(lib,name);f.argtypes=types;f.restype=C.c_int;return f
def call(f,*args):
 rc=f(*args)
 if rc:raise RuntimeError(f'{f.__name__} failed CUDA error {rc}')
VP=C.c_void_p; U=C.c_uint; I=C.c_int; U64=C.c_uint64; SZ=C.c_size_t
init=fn('cuInit',[U]);get=fn('cuDeviceGet',[C.POINTER(I),I])
attr=fn('cuDeviceGetAttribute',[C.POINTER(I),I,I])
create=fn('cuCtxCreate_v2',[C.POINTER(VP),U,I]);destroy=fn('cuCtxDestroy_v2',[VP])
load=fn('cuModuleLoad',[C.POINTER(VP),C.c_char_p]);unload=fn('cuModuleUnload',[VP])
getfun=fn('cuModuleGetFunction',[C.POINTER(VP),VP,C.c_char_p])
alloc=fn('cuMemAlloc_v2',[C.POINTER(U64),SZ]);free=fn('cuMemFree_v2',[U64])
h2d=fn('cuMemcpyHtoD_v2',[U64,VP,SZ]);d2h=fn('cuMemcpyDtoH_v2',[VP,U64,SZ])
launch=fn('cuLaunchKernel',[VP,U,U,U,U,U,U,U,VP,C.POINTER(VP),C.POINTER(VP)])
sync=fn('cuCtxSynchronize',[])
def val(w):return struct.unpack('<f',struct.pack('<I',w))[0]
def enc(seq):return b''.join(struct.pack('<I',w) for w in seq)
def words(b):return list(struct.unpack('<'+'I'*(len(b)//4),b))
CNY=bytes([0x9b])*16;OUT=0x7fc12345
records=[];stats={'valid_rows':0,'invalid_rows':0,'rows':0,'kernel_launches':0,'components':0,'prob_interval_failures':0,'vjp_interval_failures':0,'mask_zero_failures':0,'invalid_write_failures':0,'canary_failures':0,'input_mutations':0,'max_abs_probability_error':0.,'max_abs_vjp_error_scaled':0.,'max_probability_sum_error':0.,'max_vjp_sum_error_scaled':0.}
# Lease owner must check availability outside; in-process assert actual device.
call(init,0);dev=I();call(get,C.byref(dev),0)
major=I();minor=I();call(attr,C.byref(major),75,dev);call(attr,C.byref(minor),76,dev)
assert (major.value,minor.value)==(7,5)
ctx=VP();mod=VP();fun=VP()
call(create,C.byref(ctx),0,dev)
try:
 call(load,C.byref(mod),str(ELF).encode());call(getfun,C.byref(fun),mod,b'masked_softmax_vjp')
 groups={}
 for ix,row in enumerate(rows):groups.setdefault(len(row['x']),[]).append((ix,row))
 for n,group in sorted(groups.items()):
  nr=len(group);assert 0<=n<=256 and 1<=nr<=65535
  assert all(len(r['g'])==n and len(r['m'])==n for _,r in group)
  ins=[enc([w for _,r in group for w in r['x']]),enc([w for _,r in group for w in r['g']]),bytes(w for _,r in group for w in r['m'])]
  sizes=[4*n*nr,4*n*nr,n*nr,4*n*nr,4*n*nr,4*nr]
  data=ins+[enc([OUT]*(n*nr)),enc([OUT]*(n*nr)),enc([OUT]*nr)]
  assert sum(sizes)+6*32 < 1024*1024 and [len(x) for x in data]==sizes
  bases=[];ptrs=[]
  try:
   for payload in data:
    b=U64();call(alloc,C.byref(b),len(payload)+32);bases.append(b.value);ptrs.append(b.value+16)
    x=C.create_string_buffer(CNY+payload+CNY);call(h2d,b,C.cast(x,VP),len(payload)+32)
   assert all(x>0 and x%4==0 and x+s<=2**64-1 for x,s in zip(ptrs,sizes))
   for i in range(6):
    for j in range(i):assert bases[i]+sizes[i]+32<=bases[j] or bases[j]+sizes[j]+32<=bases[i]
   args=[U64(p) for p in ptrs]+[U(n),U(nr)]
   argv=(VP*len(args))(*(C.cast(C.byref(x),VP) for x in args))
   # Every block handles one row; only thread 0 works, no dynamic shared.
   call(launch,fun,nr,1,1,32,1,1,0,None,argv,None);call(sync)
   stats['kernel_launches']+=1
   got=[]
   for b,s,old in zip(bases,sizes,data):
    out=C.create_string_buffer(s+32);call(d2h,C.cast(out,VP),U64(b),s+32)
    y=out.raw;stats['canary_failures']+=int(y[:16]!=CNY or y[-16:]!=CNY);got.append(y[16:-16])
   stats['input_mutations']+=sum(x!=y for x,y in zip(ins,got[:3]))
   probs,vjp,status=words(got[3]),words(got[4]),words(got[5])
   for j,(ix,row) in enumerate(group):
    p=probs[j*n:(j+1)*n];v=vjp[j*n:(j+1)*n];ok=status[j];stats['rows']+=1
    assert ok==row['status'],('status mismatch',ix,ok,row['status'])
    if ok==0:
     stats['invalid_rows']+=1;stats['invalid_write_failures']+=sum(w!=OUT for w in p+v)
    else:
     stats['valid_rows']+=1;stats['components']+=n
     for gotw,pair in zip(p,row['prob_intervals']):
      stats['prob_interval_failures']+=int(not math.isfinite(val(gotw)) or not val(pair[0])<=val(gotw)<=val(pair[1]))
     for gotw,pair in zip(v,row['vjp_intervals']):
      stats['vjp_interval_failures']+=int(not math.isfinite(val(gotw)) or not val(pair[0])<=val(gotw)<=val(pair[1]))
     stats['mask_zero_failures']+=sum(a!=0 or b!=0 for a,b,m in zip(p,v,row['m']) if not m)
     G=max(1.,max(abs(val(w)) for w,m in zip(row['g'],row['m']) if m))
     stats['max_abs_probability_error']=max(stats['max_abs_probability_error'],max(abs(val(w)-float(x)) for w,x in zip(p,row['ref_p'])))
     stats['max_abs_vjp_error_scaled']=max(stats['max_abs_vjp_error_scaled'],max(abs(val(w)-float(x))/G for w,x in zip(v,row['ref_v'])))
     stats['max_probability_sum_error']=max(stats['max_probability_sum_error'],abs(sum(map(val,p))-1))
     stats['max_vjp_sum_error_scaled']=max(stats['max_vjp_sum_error_scaled'],abs(sum(map(val,v)))/G)
    records.append({'id':ix,'status':ok,'p':p,'vjp':v})
  finally:
   for b in bases:call(free,U64(b))
finally:
 if mod.value:call(unload,mod)
 call(destroy,ctx)
records.sort(key=lambda x:x['id'])
b=json.dumps(records,separators=(',',':')).encode();out=ROOT/'device_rows.json.gz'
out.write_bytes(gzip.compress(b,mtime=0))
stats['device_rows_sha256']=hashlib.sha256(b).hexdigest()
stats['device_rows_gzip_sha256']=hashlib.sha256(out.read_bytes()).hexdigest()
stats['cubin_sha256']=hashlib.sha256(ELF.read_bytes()).hexdigest()
stats['sm']='75';stats['pass']=not any(stats[k] for k in ['prob_interval_failures','vjp_interval_failures','mask_zero_failures','invalid_write_failures','canary_failures','input_mutations'])
(ROOT/'device_result.json').write_text(json.dumps(stats,indent=2)+'\n')
print(json.dumps(stats));sys.exit(0 if stats['pass'] else 1)
