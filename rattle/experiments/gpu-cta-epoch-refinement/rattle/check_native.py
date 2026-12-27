"""Run a checked build against the inverse producer map and device digests."""
import ctypes as C, itertools, struct, hashlib, json, sys
from pathlib import Path
root = Path(__file__).resolve().parent
build = Path(sys.argv[1]).resolve()
manifest = json.loads((build/'build.json').read_text())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
if not all(sha(root/f)==v for f,v in manifest['source'].items()): raise ValueError('source changed')
so = build/'exchange.so'
if manifest['steps'][-1]!=['verdict',sha(so)]: raise ValueError('library changed')
lib = C.CDLL(str(so))
word, state = lib.exchange_word, lib.exchange_state
for fn in word, state:
    fn.argtypes = (C.c_int64,)*3
    fn.restype = C.c_int64
N = 131072
values = [-1] * N
for p in range(N):
    row, t = divmod(p,256)
    e,b = divmod(row,64)
    consumer = (t-33)%256
    got = word(b,e,consumer)
    if got != p: raise ValueError((b,e,t,p,got))
    values[row*256+consumer] = got
digest = hashlib.sha256(struct.pack('<131072I', *values)).hexdigest()
for file in ('rtx2060.json','rtx2060_smid.json'):
    run=json.loads((root.parent/'silicon'/file).read_text())
    if run['payload_sha256']!=digest or not run['pass']: raise ValueError(file)
edges = (-2**63,-1,0,1,7,8,63,64,222,223,255,256,2**63-1)
bad=0
for b,e,t in itertools.product(edges,repeat=3):
    if not (0<=b<64 and 0<=e<8 and 0<=t<256):
        if word(b,e,t)!=-1: raise ValueError((b,e,t))
        bad+=1
# Generate all reachable projections by advancing each legal phase once.
reachable = {}
for q in range(16):
    w, r = (q+1)//2, q//2
    reachable[q,w,r] = q%2
    reachable[q,w+(1-q%2),r+(q%2)] = 2
reachable[16,8,8]=3
lim = lambda n: [-(2**63),*range(-1,n+2),2**63-1]
count=0
for args in itertools.product(lim(16),lim(8),lim(8)):
    if state(*args)!=reachable.get(args,-1): raise ValueError(args)
    count+=1
print(json.dumps(dict(native_sha256=sha(so),payload_sha256=digest,matched_device_reports=2,
   exact_words=N,invalid_descriptors=bad,projection_tests=count,reachable_projections=len(reachable),
   total_native_calls=N+bad+count,mismatches=0),indent=2))
