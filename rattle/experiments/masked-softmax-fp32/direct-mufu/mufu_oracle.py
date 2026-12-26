import pathlib,subprocess,struct,sys,random,hashlib,json
D=pathlib.Path(sys.argv[1]).resolve();elf=D/'mufu_native.elf';cubin=D/'reference.cubin'
b=cubin.read_bytes();assert hashlib.sha256(b).hexdigest()=='a675ee6f74f8588dc88b825a82b3846c4f649cd0c21916092f6efebb917ce102'
shoff=struct.unpack_from('<Q',b,40)[0];ss,sn,si=struct.unpack_from('<HHH',b,58)
def section(i):
 p=shoff+i*ss
 return struct.unpack_from('<IIQQQQIIQQ',b,p)
st=section(si);names=b[st[4]:st[4]+st[5]]
def name(s):return names[s[0]:].split(b'\x00',1)[0]
t=next(s for s in map(section,range(sn)) if name(s)==b'.text.masked_softmax_vjp')
text=b[t[4]:t[4]+t[5]];assert len(text)==9216
stats={'oracle_slots':0,'runtime_field_controls':0,'invalid':0,'nonzero_src':0};raw=[];slots=[]
def test(k,d,s,expected=None,label='fields'):
 f=bytes([k,d,s])
 if expected is None:
  # independent bitwise packing, explicit 7-bit predicate and opcode
  lo=(s<<32)|(d<<16)|0x7308;hi=(0xe24<<40)|(0x800 if k==0 else 0x1000)
  expected=b'\x01'+struct.pack('<QQ',lo,hi)
 got=subprocess.run([str(elf)],input=f,capture_output=True,timeout=2)
 assert got.returncode==0 and got.stdout==expected and not got.stderr,(f.hex(),expected.hex(),got.stdout.hex())
 raw.append([f.hex(),expected.hex(),got.stdout.hex(),label])
 stats['nonzero_src']+=s>0
 stats['oracle_slots' if label=='slot' else 'runtime_field_controls']+=1
for i in range(0,len(text),16):
 lo,hi=struct.unpack_from('<QQ',text,i)
 if lo&0xffff!=0x7308:continue
 assert hi>>40==0xe24 and hi&((1<<40)-1) in [0x800,0x1000]
 k=0 if hi&((1<<40)-1)==0x800 else 1;d=(lo>>16)&255;s=(lo>>32)&255
 test(k,d,s,b'\x01'+text[i:i+16],'slot')
 slots.append({'offset':i,'lo':f'{lo:016x}','hi':f'{hi:016x}','kind':k,'rd':d,'src':s})
assert len(slots)==4
for k in [0,1]:
 for s in range(255):test(k,254-s,s)
 for d in [0,1,7,127,254]:
  for s in [0,1,7,127,254]:test(k,d,s)
r=random.Random(77642)
for _ in range(256):test(r.randrange(2),r.randrange(255),r.randrange(255))
for f in [b'',b'\x00',b'\x00\x00',b'\x02\x00\x00',b'\x00\xff\x00',b'\x01\x00\xff',b'\x00\x00\x00\x00']:
 p=subprocess.run([str(elf)],input=f,capture_output=True,timeout=2);assert p.returncode==0 and p.stdout==b'\x00' and not p.stderr
 raw.append([f.hex(),'00',p.stdout.hex(),'invalid']);stats['invalid']+=1
data=json.dumps(raw,separators=(',',':')).encode();(D/'release'/'mufu_frames.json').write_bytes(data)
stats.update({'total':len(raw),'mismatches':0,'frames_sha256':hashlib.sha256(data).hexdigest(),'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest(),'reference_text_sha256':hashlib.sha256(text).hexdigest(),'reference_cubin_sha256':hashlib.sha256(b).hexdigest(),'slots':slots})
(D/'release'/'mufu_oracle.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats))
