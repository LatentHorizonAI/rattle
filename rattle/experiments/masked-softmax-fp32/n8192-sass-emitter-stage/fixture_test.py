#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Replay exact prior publicly qualified block256 cubin fixture, not the
# N8192 candidate. No GPU execution.
import hashlib,json,re,struct,sys
from pathlib import Path
from reference_pipeline import read_section,parse_disasm,text_from_rows,cfg,candidate_paths,make_emitter,check_tool,need
entry="softmax_block256"
dis=Path(sys.argv[2]).read_text();scaffold=bytes.fromhex(Path(sys.argv[1]).read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(dis.encode())=="ed5a664984189635e4d2b7b31e7a5483d023862eb5e7c67aae5a1a79388f6079"
rows,labels=parse_disasm(dis,entry);text=text_from_rows(rows);assert len(text)==1408
assert sha(text)=="b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8"
off,size,zero=read_section(scaffold,".text."+entry);assert (off,size)==(1792,1408) and zero==bytes(size)
raw=scaffold[:off]+text+scaffold[off+size:];assert sha(raw)=="408e3117afe993325eb9f1397751607fed7db50eea4d50b7b37fb8be97406a36"
assert read_section(raw,".text."+entry)[2]==text
edges,reach,order=cfg(rows,labels);assert len(reach)==81
emitter=make_emitter(text);calls=re.findall(r"slot\(join32\((\d+),(\d+)\),pack_hi\((\d+),(\d+)\)\)",emitter)
packed=b"".join(struct.pack("<QQ",int(a)|(int(b)<<32),int(c)|(int(d)<<41)) for a,b,c,d in calls);assert packed==text
bad={}
def rejects(name,fn):
 try:fn();bad[name]=False
 except (ValueError,AssertionError):bad[name]=True
rejects("wrong_fixture_cannot_pass_candidate",lambda:candidate_paths(rows,edges,reach,order))
rejects("truncated_elf",lambda:read_section(raw[:-1024],".text."+entry))
rejects("corrupt_word",lambda:need((text[:4]+bytes([text[4]^1])+text[5:])==text_from_rows(rows),"word mismatch"))
badrows=[dict(r) for r in rows];badrows[0]["ins"]="BRA .L_nonexistent"
rejects("unresolved_target",lambda:cfg(badrows,labels))
badrows2=[dict(r) for r in rows];badrows2[0]["ins"]="BRA 0x0000"
rejects("reachable_cycle",lambda:cfg(badrows2,labels))
rejects("missing_tool",lambda:check_tool("/nonexistent/ptxas","0"*64))
rejects("wrong_tool_hash",lambda:check_tool(sys.executable,"0"*64))
assert all(bad.values()),bad
print(json.dumps({"fixture_scope":"prior block256 direct cubin only; not candidate","fixture_cubin_sha256":sha(raw),"fixture_text_sha256":sha(text),"decoded_slots":len(rows),"reachable_slots":len(reach),"generated_emitter_sha256":sha(emitter.encode()),"emitter_source_static_roundtrip_slots":len(calls),"negative_controls":bad},indent=2))
