#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Structural source check; not vendor assembly, GPU execution or full semantics.
import re,json,hashlib,sys
from pathlib import Path
def require(ok,msg):
 if not ok:raise ValueError(msg)
def audit(s):
 require(".target sm_75" in s and ".reqntid 256, 1, 1" in s,"target/block")
 require("setp.ne.u32 %p0, %r1, 8192" in s and "setp.ge.u32 %p0, %r3, %r0" in s,"uniform N/B guard")
 require("mul.wide.u32 %rd2, %r3, 32768" in s and "mul.wide.u32 %rd3, %r4, 16" in s,"row/lane byte stride")
 loads=re.findall(r"ld\.global\.v4\.f32 \{([^}]+)\}, \[%rd5\+(\d+)\];",s)
 stores=re.findall(r"st\.global\.v4\.f32 \[%rd6\+(\d+)\], \{([^}]+)\};",s)
 want=[(", ".join(f"%v{4*g+k}" for k in range(4)),str(4096*g)) for g in range(8)]
 require(loads==want and stores==[(off,regs) for regs,off in want],"exact eight float4 load/store mapping")
 require(len(re.findall(r"\bld\.global\.",s))==8 and len(re.findall(r"\bst\.global\.",s))==8,"no other global accesses")
 require('setp.ne.u32 %p0, %r2, 0;\n    @%p0 bra.uni DONE;' in s and s.index('setp.ne.u32 %p0, %r2, 0;')<s.index('ld.global.v4.f32'), 'causal=0 guard before memory')
 require('rem.u32' not in s and 'MASK_DONE:' in s,'noncausal specialization; no dynamic remainder')
 for i in range(32):
  require(f"sub.rn.f32 %v{i}, %v{i}, %m;\n    mul.rn.f32 %v{i}, %v{i}, 0f3FB8AA3B;\n    ex2.approx.ftz.f32 %v{i}, %v{i};" in s,"exact per-element shift/exp source")
  require(f"mul.rn.f32 %v{i}, %v{i}, %inv;" in s,"per-element normalization source")
  require(f"mov.f32 %v{i}, 0f00000000;" in s,"all masked zero")
 ds=[int(x) for x in re.findall(r"shfl\.sync\.bfly\.b32 %tmp, %(?:m|sum), (\d+), 31, 0xffffffff;",s)]
 require(ds==[16,8,4,2,1,4,2,1]*2,"shuffle schedule")
 require(s.count("bar.sync 0;")==4,"four CTA barriers normal path")
 require(s.count("st.shared.f32 [%r11]")==2 and s.count("ld.shared.f32 %")==2,"shared max/sum exchange")
 require("setp.eq.f32 %p4, %m, 0fFF800000;\n    @%p4 bra.uni ALL_MASKED;" in s,"all masked branch")
 require(s.count("ex2.approx.ftz.f32")==32 and s.count("rcp.approx.ftz.f32")==1,"SFU source count")
 require(s.index("MASK_DONE:")<s.index("setp.eq.f32 %p4")<s.index("ALL_MASKED:")<s.index("STORE:")<s.index("DONE:\n    ret"),"source order")
 # Independent index ownership check from the actual parsed byte offsets.
 seen=set()
 for _,off in loads:
  for t in range(256):
   for k in range(4):
    i=(int(off)+16*t+4*k)//4
    require(0<=i<8192 and i not in seen,"source overlap")
    seen.add(i)
 require(len(seen)==8192,"exact source coverage")
 return {"ptx_sha256":hashlib.sha256(s.encode()).hexdigest(),"load_groups":len(loads),"store_groups":len(stores),"exact_elements":len(seen),"normal_source_barriers":4,"normal_source_shuffle_count":len(ds),"source_ex2":32,"scope":"source structural only; assembler/physical checks pending"}
def negative(s):
 mutations=[
 ("missing_vector",s.replace("    ld.global.v4.f32 {%v28, %v29, %v30, %v31}, [%rd5+28672];","",1)),
 ("wrong_vector_offset",s.replace("[%rd5+28672]","[%rd5+24576]",1)),
 ("wrong_causal_guard",s.replace("setp.ne.u32 %p0, %r2, 0;","setp.eq.u32 %p0, %r2, 0;",1)),
 ("removed_causal_guard",s.replace("    setp.ne.u32 %p0, %r2, 0;\n    @%p0 bra.uni DONE;\n","",1)),
 ("wrong_shuffle",s.replace("%tmp, %m, 16, 31","%tmp, %m, 8, 31",1)),
 ("missing_reuse_bar",s.replace("ld.shared.f32 %m, [%r13];\n    bar.sync 0;","ld.shared.f32 %m, [%r13];",1)),
 ("wrong_output",s.replace("[%rd6+28672]","[%rd6+24576]",1)),
 ("wrong_exp_source",s.replace("ex2.approx.ftz.f32 %v31, %v31;","ex2.approx.ftz.f32 %v31, %v30;",1)),
 ("wrong_all_masked",s.replace("mov.f32 %v31, 0f00000000;","mov.f32 %v31, 0f3f800000;",1)),
 ]
 out={}
 for label,mut in mutations:
  require(mut!=s,label+" mutation not applied")
  try:audit(mut);out[label]=False
  except ValueError:out[label]=True
 require(all(out.values()),"negative source audit")
 return out
if __name__=="__main__":
 p=Path(sys.argv[1] if len(sys.argv)>1 else "candidate.ptx")
 s=p.read_text();r=audit(s);r["negative_controls"]=negative(s);print(json.dumps(r,indent=2))
