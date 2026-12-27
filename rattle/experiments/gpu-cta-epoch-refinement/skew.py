"""Concrete schedules in the exchange model. Never run racy variants on a GPU."""
import json
from pathlib import Path
import hashlib
UNWRITTEN = 0xdeadbeef

def run(first,second):
    # One block, 8 warps. Prefer one warp until it waits, then take the
    # lowest runnable warp. Give producer warp 1 priority at the read phase.
    shared=[UNWRITTEN]*256
    pc=[0]*8
    out={}
    trace=[]
    releases=0
    errors=[]
    while min(pc)<32:
        def blocked(x):
            return x==32 or (x%4==1 and first) or (x%4==3 and second)
        ready=[w for w in (1,0,2,3,4,5,6,7) if not blocked(pc[w])]
        if not ready:
            if len(set(pc))!=1: raise ValueError('deadlocked')
            releases+=1
            trace.append(['release',pc[0]//4,pc[0]%4])
            pc=[x+1 for x in pc]
            continue
        w=ready[0]
        e,op=divmod(pc[w],4)
        pc[w]+=1
        if op==0:
            for i in range(32*w,32*w+32):
                shared[i]=e*16384+i
            trace.append(['write',e,w])
        if op==2:
            trace.append(['read',e,w])
            for i in range(32*w,32*w+32):
                p=(i+33)%256
                obs=shared[p]
                out[e,i]=obs
                if obs!=e*16384+p:
                    errors.append({'round':e,'consumer':i,'slot':p,'observed':obs,
                                   'expected':e*16384+p,'prefix':trace.copy()})
    if len(out)!=2048: raise ValueError('incomplete')
    return dict(first=first,second=second,releases=releases,errors=len(errors),
                first_error=errors[0] if errors else None)
runs=[run(True,True),run(False,True),run(True,False)]
if runs[0]['errors'] or runs[0]['releases']!=16: raise ValueError('correct program failed')
if runs[1]['first_error']['observed']!=UNWRITTEN: raise ValueError('missed stale read')
if runs[2]['first_error']['observed']!=16417: raise ValueError('missed future read')
print(json.dumps({'source':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  'one_CTA_model':runs},indent=2))
