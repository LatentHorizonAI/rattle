import json,random,subprocess,struct,hashlib
Q=1<<48;L=1<<24;MAX=1<<58
s=open('certificate.py').read();code=s[s.index('def cdiv'):s.index('calls=[]')];exec(code)
R=random.Random(48256);frames=[]
def test(m,a,c):
 z=fit(m,a);ok=z is not None and 0<=c<=MAX and z<=c
 x=bytes([m])+b''.join(struct.pack('>Q',n%2**64) for n in a+[c])
 r=subprocess.run(['./row_cert.elf'],input=x,capture_output=True,timeout=2)
 assert (r.returncode==0)==ok and r.stdout==(struct.pack('<Q',z) if ok else b''),(m,a,c,z,r.returncode,r.stdout)
 frames.append({'m':m,'args':a,'claim':c,'rc':r.returncode,'out':r.stdout.hex()})
for i in range(300):
 m=i%3
 if m==0:
  a=[R.choice([1,L,1<<32]),R.choice([L//2,L,1<<32]),R.randrange(2*Q+1),R.randrange(2*Q+1),R.randrange(Q//8),R.randrange(Q//8),R.randrange(Q//8),R.randrange(Q//8)]
 elif m==1:
  a=[R.randrange(1<<44),R.randrange(1<<40),R.randrange(1<<56),R.randrange(1<<56)]
 else:
  a=[R.randrange(1<<44),R.randrange(2*Q+1),R.randrange(1<<39),R.randrange(1<<56),R.randrange(1<<56),R.randrange(1<<56)]
 z=fit(m,a);test(m,a,MAX)
 if z is not None and z>0:test(m,a,z-1)
# Deliberate overflow/range controls and exact threshold boundaries.
for m,a in [(0,[1,L//2-1,0,0,0,0,0,0]),(0,[1,L,0,0,0,(1<<54)+1,0,0]),(1,[1<<44,1<<40,0,0]),(1,[1<<44,(1<<40)+1,0,0]),(2,[1<<44,2*Q,1<<40,MAX,MAX,MAX]),(2,[1<<44,0,0,MAX+1,0,0]),(2,[1,0,(1<<40)+1,0,0,0]),(2,[0,0,0,0,0,MAX]),(2,[0,0,0,0,0,MAX+1])]:test(m,a,MAX)
x=json.dumps(frames,separators=(',',':')).encode();open('boundary-frames.json','wb').write(x)
print(json.dumps({'frames':len(frames),'accepted':sum(f['rc']==0 for f in frames),'rejected':sum(f['rc']!=0 for f in frames),'sha256':hashlib.sha256(x).hexdigest()}))
