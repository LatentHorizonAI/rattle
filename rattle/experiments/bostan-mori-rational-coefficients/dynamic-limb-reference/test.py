import ctypes as c, math, random, struct, time, json, os
from pathlib import Path
lib=c.CDLL(os.environ.get("RLN_LIB",str(Path(__file__).with_name("rln.so"))))
fn=lib.rln_eval;fn.argtypes=[c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_size_t,c.POINTER(c.c_size_t)];fn.restype=c.c_int
rng=random.Random(2781627)
def digits(x):
 return x.to_bytes(2*((x.bit_length()+15)//16), "little")
def frame(op,a,b):
 A=digits(a);B=digits(b)
 return struct.pack("<4sB3xII",b"RLN1",op,len(A)//2,len(B)//2)+A+B
def raw(inp,budget=16384,outcap=16384,alias=False):
 n=len(inp);v=c.create_string_buffer(max(n,outcap,1) if alias else max(n,1))
 if n:c.memmove(v,inp,n)
 o=v if alias else c.create_string_buffer(b"\xa5"*max(outcap,1))
 before=bytes(o.raw);written=c.c_size_t(0x12345678)
 s=fn(v,n,o,outcap,budget,c.byref(written))
 if s:
  assert bytes(o.raw)==before and written.value==0x12345678,(s,inp[:16],budget,outcap)
  return s,None
 q=bytes(o.raw[:written.value]);a,b=struct.unpack_from("<II",q)
 assert len(q)==8+2*(a+b) and 0<=written.value<=outcap
 A=q[8:8+2*a];B=q[8+2*a:]
 assert (not A or A[-2:]!=b"\0\0") and (not B or B[-2:]!=b"\0\0")
 return s,(int.from_bytes(A,"little"),int.from_bytes(B,"little"))
def oracle(op,a,b):
 if op==1:return a+b,0
 if op==2:return a-b,0
 if op==3:return a*b,0
 if op==4:return divmod(a,b)
 if op==5:return math.gcd(a,b),0
cnt={op:0 for op in range(1,6)};mal=resources=alias=0;maxbits=0;maxproduct=0
def valid(op,a,b,budget=16384,aliasmode=False):
 global maxbits,maxproduct,alias
 status,result=raw(frame(op,a,b),budget=budget,alias=aliasmode)
 assert status==0 and result==oracle(op,a,b),(op,status,a.bit_length(),b.bit_length(),result)
 cnt[op]+=1;maxbits=max(maxbits,a.bit_length(),b.bit_length())
 if op==3:maxproduct=max(maxproduct,result[0].bit_length())
 alias+=aliasmode
lengths=[0,1,2,7,8,9,15,16,17,31,32,63,64,127,128,255,256,511,512,1024]
def gen(n,style):
 if n==0:return 0
 if style==0:return rng.getrandbits(16*n-1)|(1<<(16*n-1))
 if style==1:return (1<<(16*n))-1
 return 1<<(16*n-1)
for n in lengths:
 for m in lengths:
  for style in range(3):
   a=gen(n,style);b=gen(m,style)
   valid(1,a,b,aliasmode=(style==2 and n<64 and m<64))
   valid(2,max(a,b),min(a,b))
   valid(3,a,b)
for n in range(320):
 a=gen(rng.randrange(1,65),n%3);b=gen(rng.randrange(1,49),n%3)
 valid(4,a,b);valid(4,a*b+a%b,b)
 if n<80: valid(5,a,b)
# large long-division and structured gcd
for n in [128,256,512,1024]:
 for style in range(3):
  a=gen(n,style);b=gen(max(1,n//2),style)
  valid(4,a,b);valid(5,b*65537,b*17)
for a,b in [(0,0),(0,1),(1,0),(1,1),(2**16384-1,0),(0,2**16384-1)]:
 valid(5,a,b)
for op in range(1,6):
 good=frame(op,1,1)
 for k in [0,1,4,8,12,15,len(good)-1]:
  assert raw(good[:k])[0]==1;mal+=1
 bads=[b"BAD!"+good[4:],good+b"\xff",good[:5]+b"\x01"+good[6:],good[:8]+struct.pack("<II",2**32-1,2**32-1)+good[16:],struct.pack("<4sB3xII",b"RLN1",op,2,1)+b"\x01\x00\x00\x00\x01\x00"]
 for bad in bads:
  assert raw(bad)[0]==1;mal+=1
 for cap in [0,1,2]:
  s,_=raw(good,budget=cap)
  assert s==3;resources+=1
 assert raw(good,outcap=7)[0]==4;resources+=1
assert raw(frame(2,1,2))[0]==2;assert raw(frame(4,1,0))[0]==2;resources+=2
print(json.dumps(dict(counts=cnt,malformed=mal,resource_domain_output_fail=resources,alias=alias,maxbits=maxbits,maxproduct=maxproduct,all_pass=True)))

