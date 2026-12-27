#!/usr/bin/env python3
"""Recover exact published legacy cubins from pinned Rattle literal fields.
No compiler or GPU action. Every output must match original independent hashes.
"""
import argparse,hashlib,re,struct
from pathlib import Path
SOURCE_SHA="81b28077021653ea1e13bf50fa46a8097d0bee1968124c66bf105e89d65686a6"
from gpu_backend import PINNED
MODES=[
 ("mode0.cubin","put_mode0_axpby",15,0x000fe2,7),
 ("mode1.cubin","put_mode1_mul_add",15,0x000fe2,7),
 ("mode4.cubin","put_mode4_exp2_shift",17,0x001fe2,5),
 ("mode5.cubin","put_mode5_log2_nll",16,0x000fe2,6),
 ("mode7.cubin","put_mode7_rcp_scale",17,0x000fe2,5),
 ("mode9.cubin","put_mode9_rsqrt_norm",17,0x000fe2,5),
 ("mode12.cubin","put_mode12_matvec",21,0x000fef,1),
 ("swiglu_sm75.cubin","put_swiglu",19,0x03ffef,3)]
def need(c,msg):
 if not c:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def reconstruct(source):
 need(sha(source)==SOURCE_SHA,"published exact Rattle source required")
 need(hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()=="5de86ab4e4bcede090ee68d17fad25b2442d9cc9","source blob")
 s=source.decode("utf8")
 def arr(n):
  m=re.search(r"const "+n+r": \[u8; (\d+)\] = \[([\s\S]*?)\];",s)
  need(m is not None,"missing "+n);v=bytes(int(x.strip()) for x in m[2].split(",") if x.strip());need(len(v)==int(m[1]),"array length");return v
 def body(n):
  start=s.index("fn "+n+"(");end=s.index("\n}",start);t=s[start:end+2];return t[t.index("\n{")+2:]
 def words(t,vars={}):
  out=[]
  for m in re.finditer(r"\b(imm_word|const_word|fadd_neg_word|top_word)\(([^()]*)\)",t):
   a=[vars[x.strip()] if x.strip() in vars else int(x.strip(),0) for x in m[2].split(",")]
   f=m[1]
   if f=="imm_word":v=a[0]+(a[1]<<16)+(a[2]<<24)+(a[3]<<32)
   elif f=="const_word":need(a[3]%4==0,"const offset");v=a[0]+(a[1]<<16)+(a[2]<<24)+((a[3]//4)<<40)
   elif f=="fadd_neg_word":v=a[0]+(a[1]<<16)+(a[2]<<24)+(a[3]<<32)+(a[4]<<63)
   else:v=(a[0]<<40)+a[1]
   need(0<=v<2**64,"word range");out.append(struct.pack("<Q",v))
  need(len(out)%2==0,"lo/hi pairing");return b"".join(out)
 pro=words(body("put_parallel_prologue"));need(len(pro)==96,"prologue")
 suffix=arr("ELF_SUFFIX");h1,h2,h3=[arr("HDR_PART"+str(i)) for i in (1,2,3)]
 nop=struct.pack("<QQ",0x7918,0x000fc0<<40);out={}
 for name,fn,exit,ctrl,nops in MODES:
  b=h1+bytes([exit*4-24])+h2+struct.pack("<H",exit*16)+h3+bytes(496)+pro+words(body(fn))+words(body("put_parallel_epilogue_ctrl"),{"stg_ctrl":ctrl})+nop*nops+suffix
  need(len(b)==2984 and sha(b)==PINNED[name],"image identity "+name);out[name]=b
 return out
def main():
 p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("destination",type=Path);a=p.parse_args()
 images=reconstruct(a.source.read_bytes());a.destination.mkdir(exist_ok=True)
 for n,b in images.items():
  dst=a.destination/n
  if dst.exists():need(dst.read_bytes()==b,"existing image mismatch")
  else:
   with dst.open("xb") as f:f.write(b)
  print(n,len(b),sha(b))
if __name__=="__main__":main()
