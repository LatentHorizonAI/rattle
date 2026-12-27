#!/usr/bin/env python3
from reference_pipeline import cfg,candidate_paths
def rows(ins):return [{"pc":16*i,"ins":x} for i,x in enumerate(ins)]
xs=["@P0 EXIT"]+["LDG.E.128"]*8+["BAR.SYNC"]*2+["SHFL.BFLY"]*8
xs+=["@P1 BRA .L_mask"]+["MUFU.EX2"]*32+["MUFU.RCP"]+["BAR.SYNC"]*2+["SHFL.BFLY"]*8+["BRA .L_store"]
store=len(xs);xs+=["STG.E.128"]*8+["EXIT"]
labels={".L_mask":store*16,".L_store":store*16}
r=rows(xs);a,b,c=cfg(r,labels);assert candidate_paths(r,a,b,c)==[[0,0,0,0,0,0],[8,8,2,0,0,8],[8,8,4,32,1,16]]
# Preserve instruction count/target positions for each deliberately wrong CFG.
for label,alter in [("missing_early",["NOP"]+xs[1:]),("reachable_ret",["RET"]+xs[1:]),("extra_rcp",["MUFU.RCP"]+xs[1:])]:
 try:
  r=rows(alter);a,b,c=cfg(r,labels);candidate_paths(r,a,b,c)
 except ValueError:print(label,"rejected")
 else:raise AssertionError(label)
