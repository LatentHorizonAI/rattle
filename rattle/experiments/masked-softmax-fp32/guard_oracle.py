import random,struct,subprocess,pathlib,hashlib,json,sys
elf=pathlib.Path(sys.argv[1]).resolve();r=random.Random(51951);M=2**64-1
raw=[];stats={}
def ref(op,a,b,c,d):
 if op==0:return int(c==0 or (c==1 and (a&0x7fffffff)<0x7f800000 and (b&0x7fffffff)<=0x49800000)) if a<2**32 and b<2**32 else M
 if op==1:return int(1<=a<=256 and 1<=b<=a and c==0)
 if op==2:return c*b+d if 1<=a<=65535 and 1<=b<=256 and c<a and d<b else M
 if op==3:return int(a>0 and a%c==0 and a<=M-b*c) if b<=16776960 and c in [1,4] else M
 if op==4:return int(a+b<=c or c+d<=a) if b>0 and d>0 and a<=M-b and c<=M-d else M
 if op in [5,6]:return (max(0,a-b) if op==5 else a+b) if a<=0x3f800000 and b<=4 else M
 if op==7:return 0x3f800000 if a in [0,0x80000000] else 0 if a==0xff800000 else 2**32 if a<2**32 else M
 return M
def check(op,a,b,c,d,label):
 f=bytes([op])+struct.pack('>QQQQ',a,b,c,d);checkraw(f,ref(op,a,b,c,d),label)
def checkraw(f,e,label):
 p=subprocess.run([str(elf)],input=f,capture_output=True,timeout=2);exp=e.to_bytes(8,'big')
 assert p.returncode==0 and p.stdout==exp and not p.stderr,(f.hex(),e,p.stdout.hex())
 raw.append([label,f.hex(),exp.hex(),p.stdout.hex()]);stats[label]=stats.get(label,0)+1
words=[0,1,0x007fffff,0x00800000,0x80000000,0x80000001,0x7f7fffff,0xff7fffff,0x7f800000,0xff800000,0x7fc00000,0xffffffff,0x49800000,0x49800001,0xc9800000,0xc9800001,2**32]
for a in words:
 for b in [0,1,0x49800000,0x49800001,0x7f800000,0x7fc00000,0xffffffff,2**32]:
  for m in [0,1,2,255]:check(0,a,b,m,0,'visible')
for n in [0,1,2,255,256,257,M]:
 for k in [0,1,2,256,257,M]:
  for bad in [0,1,2]:check(1,n,k,bad,0,'row_gate')
for _ in range(400):
 a=r.choice([1,65535,65536,r.randrange(65536)]);b=r.choice([0,1,256,257,r.randrange(258)])
 c=r.choice([0,max(0,a-1),a,r.randrange(65536)]);d=r.choice([0,max(0,b-1),b,r.randrange(258)])
 check(2,a,b,c,d,'index')
for e in [0,1,256,16776960,16776961]:
 for b in [1,4,8]:
  for a in [0,1,4,M,M-1,M-4,M-min(M,e*b),M-min(M,e*b)+1 if e*b>0 else M]:
   check(3,a,e,b,0,'buffer')
for _ in range(300):
 a=r.choice([0,1,4,M-16,r.randrange(M)]);b=r.choice([0,1,4,16,M]);c=r.choice([a,max(0,a-1),min(M,a+1),r.randrange(M)]);d=r.choice([0,1,4,16,M])
 check(4,a,b,c,d,'disjoint')
for a in [0,1,2,3,4,5,0x007fffff,0x00800000,0x3f7fffff,0x3f800000,0x3f800001,M]:
 for b in range(6):
  for op in [5,6]:check(op,a,b,0,0,'ulp')
for a in words:check(7,a,0,0,0,'anchor')
f=bytes([0])+struct.pack('>QQQQ',0,0,1,0)
for i in range(len(f)):checkraw(f[:i],M,'invalid_frame')
checkraw(f+b'\x00',M,'invalid_frame')
check(255,0,0,0,0,'invalid_op')
data=json.dumps(raw,separators=(',',':')).encode();pathlib.Path('release/guard_frames.json').write_bytes(data)
out={'counts':stats,'frames':len(raw),'exact_mismatches':0,'frames_sha256':hashlib.sha256(data).hexdigest(),'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest()}
pathlib.Path('release/guard_oracle.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
