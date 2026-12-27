#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Fail-closed independent assembler/decoder and exact direct text emitter
# generation. Vendor tools are qualification-time only, never at runtime.
import argparse,hashlib,json,os,re,struct,subprocess,sys
from pathlib import Path
from audit_ptx import audit
ENTRY="fwd_r6_blk256_v8_8192"
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def read_section(raw,name):
 need(len(raw)>=64 and raw[:6]==b"\x7fELF\x02\x01","ELF64 little-endian")
 h=struct.unpack_from("<16sHHIQQQIHHHHHH",raw)
 ident,typ,machine,ver,entry,phoff,shoff,flags,ehsize,phentsz,phnum,shentsz,shnum,shstr=h
 need(machine==190 and typ==2 and (flags&255)==75,"CUDA sm75 executable")
 need(ehsize==64 and shentsz==64 and 0<shnum<4096 and shstr<shnum and shoff+shnum*64<=len(raw),"section table bounds")
 ss=[struct.unpack_from("<IIQQQQIIQQ",raw,shoff+i*64) for i in range(shnum)]
 strtab=ss[shstr];off,size=strtab[4:6];need(off+size<=len(raw),"strtab bounds");names=raw[off:off+size]
 def sname(n):
  need(n<len(names),"name bounds");end=names.find(b"\0",n);need(end!=-1,"unterminated name");return names[n:end].decode("ascii")
 matches=[x for x in ss if sname(x[0])==name];need(len(matches)==1,"unique section "+name)
 x=matches[0];off,size=x[4:6]
 if name.startswith(".text."):
  need(x[1]==1 and x[2]&4 and size>0 and size%16==0 and off%16==0 and off+size<=len(raw),"text bounds/type/alignment")
  return off,size,raw[off:off+size]
 need(x[1]==8,"expected NOBITS shared section")
 return off,size,None

def parse_disasm(s,entry):
 need("EF_CUDA_SM75" in s,"sm75 disassembly metadata")
 start=re.search(r"^\s*\.text\."+re.escape(entry)+r":\s*$",s,re.M)
 need(start is not None,"entry disassembly")
 body=s[start.end():].split("//---------------------",1)[0]
 pat=re.compile(r"/\*([0-9a-fA-F]+)\*/\s*([^\n;]+?)\s*;\s*/\* 0x([0-9a-fA-F]{16}) \*/\s*/\* 0x([0-9a-fA-F]{16}) \*/")
 rows=[];labels={};end=0
 for m in pat.finditer(body):
  pc=int(m[1],16);need(pc==16*len(rows),"contiguous decoded words")
  for label in re.findall(r"^\s*(\.L_[A-Za-z0-9_]+):\s*$",body[end:m.start()],re.M):need(label not in labels,"duplicate label");labels[label]=pc
  ins=m[2].strip();rows.append({"pc":pc,"ins":ins,"lo":int(m[3],16),"hi":int(m[4],16)});end=m.end()
 need(rows,"no decoded instructions")
 return rows,labels

def text_from_rows(rows):return b"".join(struct.pack("<QQ",r["lo"],r["hi"]) for r in rows)
def op_parts(ins):
 t=ins.split();need(t,"empty instruction")
 predicate=t[0].startswith("@");op=t[1] if predicate else t[0]
 return predicate,op

def cfg(rows,labels):
 n=len(rows);pcs={r["pc"] for r in rows};edges={};unsupported=[]
 for r in rows:
  pc,ins=r["pc"],r["ins"];pred,op=op_parts(ins);fall=pc+16
  if op.startswith(("BRA","JMP")):
   match=re.search(r"\.L_[A-Za-z0-9_]+",ins)
   if match:need(match[0] in labels,"unknown branch label");target=labels[match[0]]
   else:
    m=re.search(r"\b0x([0-9a-fA-F]+)\s*$",ins);need(m is not None,"unknown branch target");target=int(m[1],16)
   need(target in pcs,"branch outside text");edges[pc]=([target,fall] if pred else [target])
  elif op.startswith("EXIT"):edges[pc]=[fall] if pred else []
  elif op.startswith(("RET","CALL","BRX","JMX","BSSY","BSYNC","BPT","BRK","SSY","SYNC","WARPSYNC","YIELD")):
   unsupported.append((pc,op));edges[pc]=[fall]
  else:edges[pc]=[fall]
 reach=set();vis=set();order=[]
 def dfs(pc):
  need(pc in pcs,"reachable fallthrough outside text");need(pc not in vis,"reachable control cycle")
  if pc in reach:return
  vis.add(pc)
  for q in edges[pc]:dfs(q)
  vis.remove(pc);reach.add(pc);order.append(pc)
 dfs(0)
 bad=[x for x in unsupported if x[0] in reach];need(not bad,"unsupported reachable control form "+str(bad[:3]))
 return edges,reach,order

def candidate_paths(rows,edges,reach,order):
 by={r["pc"]:r for r in rows};state={};zero=(0,0,0,0,0,0)
 for pc in order:
  pred,op=op_parts(by[pc]["ins"]);kind=None
  if op.startswith("LDG"):need(".128" in op,"non-vector global load");kind=0
  if op.startswith("STG"):need(".128" in op,"non-vector global store");kind=1
  if op.startswith("BAR.SYNC"):kind=2
  if op.startswith("MUFU.EX2"):kind=3
  if op.startswith("MUFU.RCP"):kind=4
  if op.startswith("SHFL.BFLY"):kind=5
  need(not (pred and kind is not None),"predicated counted operation requires semantic review")
  paths=set.union(*(state[q] for q in edges[pc])) if edges[pc] else {zero}
  if pred and op.startswith("EXIT"):paths=paths|{zero}
  if kind is not None:paths={tuple(x+(i==kind) for i,x in enumerate(p)) for p in paths}
  need(len(paths)<=256,"path-count explosion")
  state[pc]=paths
 normal=(8,8,4,32,1,16);masked=(8,8,2,0,0,8)
 allowed={zero,normal,masked}
 need(state[0]==allowed,"candidate path shape requires review "+str(sorted(state[0])))
 return [list(x) for x in sorted(state[0])]

def make_emitter(raw):
 # Only called after independent byte/CFG/resource qualification.
 need(0<len(raw)<=65536 and len(raw)%16==0,"bounded complete slots")
 a=["#![dialect(Rattle)]","// Generated from independently qualified reference words; no runtime ptxas.",
 "#[total]\npub fn pack_hi(body:u64,ctrl:u64)->u64\n requires {body < 2199023255552 × ctrl < 8388608}\n ensures {result % 2199023255552 ≡ body × result / 2199023255552 ≡ ctrl}\n{body+ctrl*2199023255552}",
 "#[total]\npub fn join32(lo:u64,hi:u64)->u64\n requires {lo < 4294967296 × hi < 4294967296}\n ensures {result % 4294967296 ≡ lo × result / 4294967296 ≡ hi}\n{lo+hi*4294967296}",
 'unsafe extern "C" {#[total] safe fn putchar(c:u32)->u32;}',
 "#[total]\nfn out64(v:u64)->u8{"+''.join(f"let _b{i}=putchar(((v/{1<<(8*i)})%256) as u32);" for i in range(8))+"0}",
 "#[total]\nfn slot(lo:u64,hi:u64)->u8{let _a=out64(lo);let _b=out64(hi);0}",
 "fn main()->u8{"]
 for i,(lo,hi) in enumerate(struct.iter_unpack("<QQ",raw)):
  a.append(f"let _s{i}=slot(join32({lo&0xffffffff},{lo>>32}),pack_hi({hi&((1<<41)-1)},{hi>>41}));")
 a.append("0}\n");return "\n".join(a)

def check_tool(path,expected):
 p=Path(path);need(p.is_file() and os.access(p,os.X_OK),"missing executable "+str(p));need(re.fullmatch(r"[0-9a-f]{64}",expected) is not None,"explicit tool SHA required");need(sha(p.read_bytes())==expected,"tool SHA mismatch");return str(p.resolve())

def run_oracle(ns):
 source=Path(ns.ptx);src=source.read_text();ptx_audit=audit(src)
 ptxas=check_tool(ns.ptxas,ns.ptxas_sha256);nvdisasm=check_tool(ns.nvdisasm,ns.nvdisasm_sha256)
 out=Path(ns.output);need(not out.exists(),"output must be fresh");out.mkdir()
 try:
  env={**os.environ,"CUDA_VISIBLE_DEVICES":""}
  def call(argv):return subprocess.run(argv,capture_output=True,text=True,timeout=60,env=env,check=True)
  pv=call([ptxas,"--version"]).stdout;dv=call([nvdisasm,"--version"]).stdout
  proc=call([ptxas,"-arch=sm_75","-O3","--fmad=false","-v",str(source.resolve()),"-o",str((out/"reference.cubin").resolve())])
  log=proc.stdout+proc.stderr;(out/"ptxas.log").write_text(log)
  dis=call([nvdisasm,"-hex",str((out/"reference.cubin").resolve())]).stdout;(out/"reference.disasm.txt").write_text(dis)
  blob=(out/"reference.cubin").read_bytes();off,size,text=read_section(blob,".text."+ENTRY);_,shared,_=read_section(blob,".nv.shared."+ENTRY)
  rows,labels=parse_disasm(dis,ENTRY);need(text_from_rows(rows)==text,"ELF/disassembly text mismatch")
  edges,reach,order=cfg(rows,labels);counts=candidate_paths(rows,edges,reach,order)
  r=re.search(r"Used (\d+) registers",log);spill=re.search(r"(\d+) bytes stack frame, (\d+) bytes spill stores, (\d+) bytes spill loads",log)
  need(r is not None and spill is not None,"resource metadata absent")
  regs=int(r[1]);stack,ss,sl=map(int,spill.groups());need(shared==32 and stack==0 and ss==0 and sl==0,"unexpected shared/stack/spills: candidate needs review")
  zeroed=blob[:off]+bytes(size)+blob[off+size:];(out/"zero_text_scaffold.cubin").write_bytes(zeroed);(out/"emit_candidate.rt").write_text(make_emitter(text))
  receipt={"status":"static reference qualified; native emission and physical tests still separate","ptx":ptx_audit,"ptxas_version":pv.strip(),"nvdisasm_version":dv.strip(),"ptxas_sha256":ns.ptxas_sha256,"nvdisasm_sha256":ns.nvdisasm_sha256,"entry":ENTRY,"text_offset":off,"text_bytes":size,"text_sha256":sha(text),"reference_cubin_sha256":sha(blob),"scaffold_sha256":sha(zeroed),"emitter_source_sha256":sha((out/"emit_candidate.rt").read_bytes()),"reachable_slots":len(reach),"decoded_slots":len(rows),"structural_path_counts_ld_st_bar_ex2_rcp_shfl":counts,"registers":regs,"shared_bytes":shared,"stack_bytes":stack,"spill_stores":ss,"spill_loads":sl,"physical_execution":False}
  (out/"reference.json").write_text(json.dumps(receipt,indent=2)+"\n")
 except BaseException as exc:
  (out/"blocked.json").write_text(json.dumps({"status":"blocked before emitter qualification","error":str(exc)},indent=2)+"\n")
  raise

def finalize(ns):
 d=Path(ns.reference);r=json.loads((d/"reference.json").read_text());emitter=check_tool(ns.rattle_emitter,ns.rattle_emitter_sha256);text=subprocess.run([emitter],capture_output=True,timeout=20,check=True).stdout
 need(len(text)==r["text_bytes"] and sha(text)==r["text_sha256"],"native emitted text mismatch")
 scaffold=(d/"zero_text_scaffold.cubin").read_bytes();need(sha(scaffold)==r["scaffold_sha256"],"scaffold mismatch");off=r["text_offset"];n=r["text_bytes"];need(scaffold[off:off+n]==bytes(n),"scaffold not zeroed")
 cubin=scaffold[:off]+text+scaffold[off+n:];need(sha(cubin)==r["reference_cubin_sha256"] and cubin==(d/"reference.cubin").read_bytes(),"cubin mismatch")
 dst=Path(ns.output);need(not dst.exists(),"output exists");dst.write_bytes(cubin);print(json.dumps({"native_emitted_bytes":len(text),"cubin_sha256":sha(cubin),"exact":True,"physical_execution":False}))
if __name__=="__main__":
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
 a=sub.add_parser("assemble");a.add_argument("--ptx",default="candidate.ptx");a.add_argument("--ptxas",required=True);a.add_argument("--ptxas-sha256",required=True);a.add_argument("--nvdisasm",required=True);a.add_argument("--nvdisasm-sha256",required=True);a.add_argument("--output",required=True)
 b=sub.add_parser("finalize");b.add_argument("--reference",required=True);b.add_argument("--rattle-emitter",required=True);b.add_argument("--rattle-emitter-sha256",required=True);b.add_argument("--output",required=True)
 ns=p.parse_args();run_oracle(ns) if ns.mode=="assemble" else finalize(ns)
