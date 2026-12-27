#!/bin/python3
import hashlib,json,random,struct,subprocess,time
from pathlib import Path
exe=Path(__file__).resolve().parent/'native'/'main.elf'; rng=random.Random(8192)
words=json.loads(Path("v2_r4_words.json").read_text());assert len(words)==392
h=hashlib.sha256();replayed=bytearray();counts={};start=time.monotonic()
def test(mode,fields,want,tag):
 assert len(fields)==6
 frame=bytes([mode])+struct.pack(">IIIIII",*fields)
 r=subprocess.run([str(exe)],input=frame,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=2)
 expected=struct.pack("<QQ",*want) if want is not None else b''
 assert r.returncode==(0 if want is not None else 1) and r.stdout==expected,(tag,mode,fields,r.returncode,r.stdout.hex(),expected.hex())
 h.update(frame+bytes([r.returncode])+r.stdout);counts[tag]=counts.get(tag,0)+1
 return r.stdout
def lo(op,rd,rs,imm):return op|(rd<<16)|(rs<<24)|(imm<<32)
def hi(body,ctrl):return body|(ctrl<<41)
def shfl(rd,rs,d):return 0x0c001f0000007f89|(rd<<16)|(rs<<24)|(d<<53)
def fields_for(w):
 L,H,body,ctrl=int(w["lo"],16),int(w["hi"],16),int(w["body"],16),w["ctrl"]
 op=L&65535;rd=(L>>16)&255;rs=(L>>24)&255;imm=(L>>32)&0xffffffff
 z=lambda x:[*x,*([0]*(6-len(x)))]
 if op==0x7381 and body==0x1eed00 and imm==0 and rd<=252 and rd%4==0 and rs<=254 and rs%2==0:return 1,z([rd,rs,ctrl])
 if op==0x7386 and body==0x10ed00 and rd==0 and imm<=252 and imm%4==0 and rs<=254 and rs%2==0:return 2,z([imm,rs,ctrl])
 if op==0x7f89 and body==0xe0000 and rd<255 and rs<255:
  d=(L>>53)&31
  if d in [1,2,4,8,16] and shfl(rd,rs,d)==L:return 3,z([rd,rs,d,ctrl])
 if op==0x7308 and rd<255 and rs==0 and imm<255 and body in [0x800,0x1000]:return (4 if body==0x800 else 5),z([rd,imm,ctrl])
 if op in [0x7221,0x7220,0x7209] and rd<255 and rs<255 and imm<255:
  pairs={0x7221:(6,0),0x7220:(7,0x400000),0x7209:(8,0x7800000)}
  mode,required=pairs[op]
  if body==required:return mode,z([rd,rs,imm,ctrl])
 if L==0x7b1d and body==0:return 9,z([ctrl])
 if op==0x7820 and body==0x400000 and imm==0x3fb8aa3b and rd<255 and rs<255:return 10,z([rd,rs,ctrl])
 return None
selected={}
for w in words:
 L,H,body,ctrl=int(w["lo"],16),int(w["hi"],16),int(w["body"],16),w["ctrl"];assert H==hi(body,ctrl)
 replayed+=test(0,[L&0xffffffff,L>>32,body&0xffffffff,body>>32,ctrl,0],(L,H),"v2_raw_replay")
 f=fields_for(w)
 if f:
  mode,fs=f;test(mode,fs,(L,H),"v2_typed_forms");selected[str(mode)]=selected.get(str(mode),0)+1
assert hashlib.sha256(replayed).hexdigest()=="d15b5677d5e487df7125d8567f490ebc5fc73e5d2d5ddd221744b1a3c2382ed7"
# Illustrative 8-group field-only templates. No scheduler, CFG or
# register allocation is inferred; these are NOT a launchable kernel.
for group in range(8):
 rd=4+4*group;addr=40+2*group
 test(1,[rd,addr,1874,0,0,0],(lo(0x7381,rd,addr,0),hi(0x1eed00,1874)),"proposal_load_fields")
 test(2,[rd,addr,2033,0,0,0],(lo(0x7386,0,addr,rd),hi(0x10ed00,2033)),"proposal_store_fields")
for _ in range(80):
 rd=rng.randrange(255);a=rng.randrange(255);b=rng.randrange(255);c=rng.randrange(2**23);d=rng.choice([1,2,4,8,16])
 for mode,op,body in [(6,0x7221,0),(7,0x7220,0x400000),(8,0x7209,0x7800000)]:test(mode,[rd,a,b,c,0,0],(lo(op,rd,a,b),hi(body,c)),"synthetic_fields")
 for mode,body in [(4,0x800),(5,0x1000)]:test(mode,[rd,a,c,0,0,0],(lo(0x7308,rd,0,a),hi(body,c)),"synthetic_fields")
 test(3,[rd,a,d,c,0,0],(shfl(rd,a,d),hi(0xe0000,c)),"synthetic_fields")
 test(9,[c,0,0,0,0,0],(0x7b1d,hi(0,c)),"synthetic_fields")
 test(10,[rd,a,c,0,0,0],(lo(0x7820,rd,a,0x3fb8aa3b),hi(0x400000,c)),"synthetic_fields")
 rd=4*rng.randrange(64);addr=2*rng.randrange(128)
 test(1,[rd,addr,c,0,0,0],(lo(0x7381,rd,addr,0),hi(0x1eed00,c)),"synthetic_fields")
 test(2,[rd,addr,c,0,0,0],(lo(0x7386,0,addr,rd),hi(0x10ed00,c)),"synthetic_fields")
for mode,f in [(1,[3,2,0,0,0,0]),(1,[4,3,0,0,0,0]),(2,[255,2,0,0,0,0]),(3,[1,2,3,0,0,0]),(3,[1,2,32,0,0,0]),(4,[255,1,0,0,0,0]),(9,[8388608,0,0,0,0,0]),(0,[0,0,0,512,0,0]),(0,[0,0,0,0,8388608,0]),(6,[0,0,0,0,1,0]),(11,[0]*6)]:test(mode,f,None,"rejected")
f=bytes([0])+b"\0"*24
for bad in [f[:i] for i in range(25)]+[f+b"X"]:
 r=subprocess.run([str(exe)],input=bad,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=2);assert r.returncode==1 and r.stdout==b'';counts["rejected"]=counts.get("rejected",0)+1;h.update(bad+b"\x01")
print(json.dumps({"counts":counts,"frames":sum(counts.values()),"typed_modes":selected,"v2_r4_text_sha256":hashlib.sha256(replayed).hexdigest(),"transcript_sha256":h.hexdigest(),"wall_seconds":time.monotonic()-start,"scope":"actual CPU Rattle encoding only, V2 replay and field templates; candidate SASS program unavailable"},indent=2))

