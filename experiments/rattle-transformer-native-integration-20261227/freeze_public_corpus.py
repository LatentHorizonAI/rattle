"""Freeze public Python pydoc language-doc byte windows, no user data."""
from pydoc_data.topics import topics
import numpy as np, hashlib, json, re
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
SEEDS=[97021,97022,97023];B=16;T=64;STEPS=160;WARM=8
docs=[]
for key,v in sorted(topics.items()):
    b=re.sub(rb'\s+',b' ',v.encode('utf8')).strip()
    if len(b)<1024:continue
    sh=set(b[i:i+32] for i in range(0,len(b)-32,32))
    if any(len(sh&old)/max(1,len(sh|old))>.55 for _,_,old in docs):continue
    docs.append((key,b,sh))
docs.sort(key=lambda z:H(z[1]))
assert len(docs)>=30
a=int(len(docs)*.65);b=int(len(docs)*.8)
splits={'train':docs[:a],'dev':docs[a:b],'test':docs[b:]}
def draw(r,ds,n):
    rows=[]
    for _ in range(n):
        _,x,_=ds[r.integers(len(ds))];i=r.integers(len(x)-T);rows.append(np.frombuffer(x[i:i+T+1],dtype=np.uint8))
    return np.stack(rows)
arr={}
for s in SEEDS:
    r=np.random.default_rng(s+1000)
    arr[f'train_{s}']=draw(r,splits['train'],(STEPS+WARM+2)*B).reshape(-1,B,T+1)
for k in ['dev','test']:
    arr[k]=draw(np.random.default_rng(5273 if k=='dev' else 5274),splits[k],B*16).reshape(-1,B,T+1)
np.savez_compressed('data.npz',**arr)
manifest={'corpus':'CPython standard library pydoc_data.topics (Python Software Foundation license); UTF8 normalized whitespace, document split by SHA, near-duplicate coarse 32-byte shingle rejection','python':__import__('sys').version,'split':{k:[{'topic':n,'sha256':H(x),'bytes':len(x)} for n,x,_ in v] for k,v in splits.items()},'seeds':SEEDS,'B':B,'T':T,'steps':STEPS,'warmup':WARM,'data_sha256':H(Path('data.npz').read_bytes()),'array_sha256':{k:H(v.tobytes()) for k,v in arr.items()}}
Path('data-manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True))
print({k:len(v) for k,v in splits.items()},manifest['data_sha256'],Path('data.npz').stat().st_size)
