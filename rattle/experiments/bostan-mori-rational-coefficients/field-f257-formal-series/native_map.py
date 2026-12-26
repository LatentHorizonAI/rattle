#!/usr/bin/env python3
# Read-only mapping of the exact published degree8 local source and recorded
# native frames to the independent modular Cauchy / recurrence reference.
import json,re,hashlib,struct,pathlib,sys,collections
P=pathlib.Path(sys.argv[1]);M=257
pins={'bostan_mod_native.rt':'e4672efd496089afe14789517c6e4e09ddfdb6df9803ad3c89316b4249000d84','frames.json':'0ab68858a0329fd4e537c637672614f134e99bea4e5b62bb0d1f07ac467d11f1'}
for n,h in pins.items():assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
s=(P/'bostan_mod_native.rt').read_text()
for k in range(17):
    f=re.search(r'pub fn signed'+str(k)+r'\([^\n]+\).*?\n\{([^\n]+)\}',s,re.S)
    assert f
    terms=[tuple(map(int,x)) for x in re.findall(r'rawterm\(p(\d+),q(\d+),(\d+)\)',f.group(1))]
    expect=[(k-j,j,j%2) for j in range(9) if 0<=k-j<9]
    assert terms==expect,(k,terms,expect)
    assert re.search(r'if k=='+str(k)+r'\{return signed'+str(k)+r'\(',s)
for i in range(9):
    assert f'let a{i}=project(project_index({i},parity),' in s
    assert f'let b{i}=project(project_index({i},0),' in s
    assert f'p{i}=a{i};' in s and f'q{i}=b{i};' in s
assert 'k=k/2;' in s and 'if b0==0{return 257;}' in s and 'times(p0,inv)' in s
def at(a,k):return a[k] if 0<=k<len(a) else 0
def signed(a,b,k):
    return sum(at(a,k-j)*b[j]*(1 if j%2==0 else -1) for j in range(len(b)))%M if k<17 else 0
def project(a,b,p):return [signed(a,b,2*i+p) for i in range(9)]
def bm(a,b,k):
    if b[0]==0:return None
    while k:
        old=a,b;a=project(old[0],old[1],k%2);b=project(old[1],old[1],0)
        assert b[0]>0 and all(signed(old[1],old[1],j)==0 for j in range(1,17,2))
        k//=2
    return a[0]*pow(b[0],-1,M)%M
def solve(a,b,k):
    out=[];bi=pow(b[0],-1,M)
    for j in range(k+1):out.append((at(a,j)-sum(b[i]*out[j-i] for i in range(1,min(j+1,9))))*bi%M)
    return out[-1]
def parse(raw):
    if len(raw)<9 or raw[0] not in (1,2,3):return None
    op=raw[0];n=int.from_bytes(raw[1:9],'big');i=9;v=[]
    for _ in range(18):
        if i+3>len(raw):return None
        sg=raw[i];ln=int.from_bytes(raw[i+1:i+3],'big');i+=3
        if sg>1 or not(1<=ln<=256) or i+ln>len(raw):return None
        x=0
        for d in raw[i:i+ln]:
            if d>9:return None
            x=(10*x+d)%M
        i+=ln
        v.append((-x if sg else x)%M)
    if i!=len(raw) or v[9]==0:return None
    return op,n,v[:9],v[9:]
rows=json.loads((P/'frames.json').read_bytes());cnt=collections.Counter();small=0;invalid=0;maxn=0
for label,h,expected,actual in rows:
    raw=bytes.fromhex(h);frame=parse(raw)
    if frame is None:out='00';invalid+=1
    else:
        op,n,a,b=frame;maxn=max(maxn,n)
        if op==1:
            v=bm(a,b,n)
            if n<=160:assert v==solve(a,b,n);small+=1
        elif op==2:v=signed(a,b,n)
        else:v=signed(b,b,n)
        out=(bytes([1])+int(v).to_bytes(2,'big')).hex()
        cnt[str(op)]+=1
    assert out==expected==actual,(label,out,expected,actual)
print(json.dumps(dict(frames=len(rows),op_counts=cnt,invalid=invalid,small_independent_recurrence=small,maximum_index=maxn,exact_source_signed_equations=17,exact_projection_sites=18),sort_keys=True))

