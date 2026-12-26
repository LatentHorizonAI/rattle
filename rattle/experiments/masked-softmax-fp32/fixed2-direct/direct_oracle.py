import pathlib,subprocess,struct,sys,random,hashlib,json
D=pathlib.Path(sys.argv[1]).resolve();elf=D/'fixed2_direct.elf';ref=D/'normal_reference.cubin';b=ref.read_bytes()
assert hashlib.sha256(b).hexdigest()=='c196755fa9da9fcce7728bc8953e014b4bd4b0dddf15f10f18d3e56f21b32f29'
shoff=struct.unpack_from('<Q',b,40)[0];ss,sn,si=struct.unpack_from('<HHH',b,58)
def section(i):return struct.unpack_from('<IIQQQQIIQQ',b,shoff+i*ss)
st=section(si);names=b[st[4]:st[4]+st[5]]
def name(s):return names[s[0]:].split(b'\x00',1)[0]
t=next(s for s in map(section,range(sn)) if name(s)==b'.text.fixed2_softmax_vjp')
off,size=t[4],t[5];expect=b[off:off+size];assert size==512 and off%128==0
# Metadata scaffold: no executable text copied to candidate.
scaffold=bytearray(b);scaffold[off:off+size]=bytes(size)
assert bytes(scaffold[off:off+size])==bytes(size)
p=subprocess.run([str(elf)],input=b'\x00',capture_output=True,timeout=2);assert p.returncode==0 and not p.stderr
direct=p.stdout;assert len(direct)==512
if direct!=expect:
 for i in range(0,size,16):
  if direct[i:i+16]!=expect[i:i+16]:print('slot mismatch',i//16,direct[i:i+16].hex(),expect[i:i+16].hex())
 raise AssertionError('direct text mismatch')
candidate=bytearray(scaffold);candidate[off:off+size]=direct
assert candidate==b
(D/'direct_text.bin').write_bytes(direct);(D/'direct_candidate.cubin').write_bytes(candidate)
# Rattle-generated complete semantic text; no vendor text replay in emitter.
raw=[];stats={'exact_kernel_slots':size//16,'exact_kernel_text_bytes':size,'parametric_frames':0,'guard_frames':0,'invalid_frames':0}
def check(f,e,label):
 out=subprocess.run([str(elf)],input=f,capture_output=True,timeout=2)
 assert out.returncode==0 and out.stdout==e and not out.stderr,(label,f.hex(),e.hex(),out.stdout.hex())
 raw.append([label,f.hex(),e.hex(),out.stdout.hex()]);stats[label]+=1
r=random.Random(83722)
for _ in range(700):
 op=r.randrange(65536);d=r.randrange(256);s=r.randrange(256);im=r.randrange(2**32);ctrl=r.randrange(2**24);body=r.randrange(2**32)
 f=b'\x01'+struct.pack('>IIIIII',op,d,s,im,ctrl,body);lo=op|d<<16|s<<24|im<<32;hi=body|ctrl<<40
 check(f,b'\x01'+struct.pack('<QQ',lo,hi),'parametric_frames')
M=2**64-1
def guard(x0,x1,g0,g1,a,b,blocks,threads):
 return int(max(x0&0x7fffffff,x1&0x7fffffff)<=0x42000000 and max(g0&0x7fffffff,g1&0x7fffffff)<=0x49800000 and blocks==threads==1 and a>0 and b>0 and a%16==b%16==0 and a<=M-16 and b<=M-16 and (a+16<=b or b+16<=a))
def frame(x0,x1,g0,g1,a,b,blocks,threads):return b'\x02'+struct.pack('>IIIIQQII',x0,x1,g0,g1,a,b,blocks,threads)
xs=[0,0x80000000,1,0x80000001,0x42000000,0xc2000000,0x42000001,0xc2000001,0x7f7fffff,0x7f800000,0x7fc00000]
gs=[0,0x80000000,1,0x80000001,0x49800000,0xc9800000,0x49800001,0x7f800000,0x7fc00000]
for x in xs:
 for g in gs:
  a=[x,0,g,0,16,32,1,1];check(frame(*a),bytes([guard(*a)]),'guard_frames')
for _ in range(600):
 a=[r.choice(xs),r.choice(xs),r.choice(gs),r.choice(gs),r.choice([0,1,16,32,M-15,M-31]),r.choice([0,1,16,32,48,M-15,M-31]),r.choice([0,1,2]),r.choice([0,1,2])]
 check(frame(*a),bytes([guard(*a)]),'guard_frames')
for a in [16,32,M-31]:
 for b in [16,32,48,M-31,M-15]:
  t=[0,0,0,0,a,b,1,1];check(frame(*t),bytes([guard(*t)]),'guard_frames')
for f in [b'',b'\x00\x00',b'\x03',b'\x01'+struct.pack('>IIIIII',65536,0,0,0,0,0),b'\x01'+struct.pack('>IIIIII',0,256,0,0,0,0),b'\x01'+struct.pack('>IIIIII',0,0,256,0,0,0),b'\x01'+struct.pack('>IIIIII',0,0,0,0,2**24,0)]:
 check(f,b'\x00','invalid_frames')
f=frame(0,0,0,0,16,32,1,1)
for i in range(len(f)):check(f[:i],b'\x00','invalid_frames')
check(f+b'\x00',b'\x00','invalid_frames')
data=json.dumps(raw,separators=(',',':')).encode()
(D/'release'/'direct_frames.json').write_bytes(data)
stats.update({'actual_frames':len(raw)+1,'mismatches':0,'direct_text_sha256':hashlib.sha256(direct).hexdigest(),'reference_text_sha256':hashlib.sha256(expect).hexdigest(),'zero_text_scaffold_sha256':hashlib.sha256(scaffold).hexdigest(),'direct_cubin_sha256':hashlib.sha256(candidate).hexdigest(),'reference_cubin_sha256':hashlib.sha256(ref.read_bytes()).hexdigest(),'metadata_scaffold_bytes':len(scaffold),'text_offset':off,'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest(),'frames_sha256':hashlib.sha256(data).hexdigest()})
(D/'release'/'direct_oracle.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats))
