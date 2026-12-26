from fractions import Fraction as F
import random,struct,subprocess,pathlib,sys,json,hashlib
elf=pathlib.Path(sys.argv[1]).resolve()
r=random.Random(7291293)
raw=[];stats={'valid_entries':0,'invalid_frames':0,'full_rows':0,'gauge_pairs':0,'gauge_components':0,'zero_sum_rows':0,'positive':0,'negative':0,'zero':0,'cross_sign_rows':0,'normalization_rows':0}
def pack(n):return n.to_bytes(2,'big')
def fr(row,j):
 return pack(len(row))+pack(j)+b''.join(pack(w)+pack(d+32768) for w,d in row)
def query(inp,out,label):
 p=subprocess.run([str(elf)],input=inp,capture_output=True,timeout=2)
 assert p.returncode==0 and p.stdout==out and not p.stderr,(label,len(inp),out.hex(),p.stdout.hex(),p.returncode)
 raw.append([label,inp.hex(),out.hex(),p.stdout.hex()])
 stats['invalid_frames' if label=='invalid' else 'valid_entries']+=1
 return p.stdout
def check(row):
 s=sum(w for w,d in row);weighted=sum(w*d for w,d in row);biased=weighted+32768*s
 probs=[F(w,s) for w,d in row];mean=sum((q*d for q,(w,d) in zip(probs,row)),F(0));expect=[q*(d-mean) for q,(w,d) in zip(probs,row)]
 assert sum(probs,F(0))==1;stats['normalization_rows']+=1
 actual=[]
 for j,(w,d) in enumerate(row):
  g=expect[j];numer=w*(d*s-weighted);den=s*s
  assert g==F(numer,den)
  sign=int(numer<0)
  ans=b'\x01'+b''.join(x.to_bytes(8,'big') for x in [w,s,biased,den])+bytes([sign])+abs(numer).to_bytes(8,'big')
  y=query(fr(row,j),ans,'valid')
  vals=struct.unpack('>QQQQBQ',y[1:])
  _,_,_,dd,sg,m=vals;got=F(-m if sg else m,dd)
  assert got==g
  actual.append(got)
  stats['negative' if got<0 else 'positive' if got>0 else 'zero']+=1
 assert sum(actual,F(0))==0
 stats['zero_sum_rows']+=1
 stats['cross_sign_rows']+=any(g>0 for g in actual) and any(g<0 for g in actual)
 stats['full_rows']+=len(row)==256
 return actual
for n in [1,2,3,4,7,8,16,31,32,63,64,127,128,255,256]:
 for kind in range(4):
  if kind==0:row=[(65535,32767)]*n
  elif kind==1:row=[(65535 if i%2 else 1,-32768 if i%2 else 32767) for i in range(n)]
  elif kind==2:row=[(r.randrange(1,65536),r.randrange(-32768,32768)) for i in range(n)]
  else:row=[(r.randrange(1,65536),r.randrange(-16000,16001)) for i in range(n)]
  base=check(row)
  if kind==3:
   delta=16000 if n%2 else -16000
   shifted=[(w,d+delta) for w,d in row]
   assert check(shifted)==base
   stats['gauge_pairs']+=1;stats['gauge_components']+=n
for row in [[(1,0),(1,0)],[(1,-32768),(65535,32767)],[(65535,-32768),(65535,32767)],[(65535,32767)]*255+[(1,-32768)],[(65535,-32768)]*255+[(1,32767)]]:
 check(row)
for f in [b'',pack(0)+pack(0),pack(257)+pack(0),pack(65535)+pack(0),pack(1)+pack(1),pack(1)+pack(0)+pack(0)+pack(32768),fr([(1,0)],0)+b'\x00']:
 query(f,b'\x00','invalid')
f=fr([(65535,-32768),(1,32767),(32768,0),(1,0)],2)
for j in range(len(f)):query(f[:j],b'\x00','invalid')
for i in range(256):
 row=[(65535,32767)]*256;row[i]=(0,-32768)
 query(fr(row,0),b'\x00','invalid')
f=fr([(65535,-32768)]*256,255)
for j in range(len(f)):query(f[:j],b'\x00','invalid')
data=json.dumps(raw,separators=(',',':')).encode();pathlib.Path('frames.json').write_bytes(data)
out={**stats,'total_frames':len(raw),'exact_mismatches':0,'frames_sha256':hashlib.sha256(data).hexdigest(),'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest()}
pathlib.Path('oracle.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
