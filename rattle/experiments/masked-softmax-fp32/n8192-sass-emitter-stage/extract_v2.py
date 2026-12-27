#!/usr/bin/env python3
import hashlib,json,re,struct,sys
from pathlib import Path
EXPECTED_BLOB="e1c36ad179ea3838399ae2e84e503ef38a94e66b"
EXPECTED_TEXT="d15b5677d5e487df7125d8567f490ebc5fc73e5d2d5ddd221744b1a3c2382ed7"
def extract(source):
 raw=Path(source).read_bytes(); assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==EXPECTED_BLOB
 s=raw.decode()
 def arr(name):
  m=re.search(r"const "+name+r":\s*\[[^\]]+\]\s*=\s*\[([\s\S]*?)\];",s)
  assert m;v=[int(x,16) for x in re.findall(r"0x[0-9a-fA-F]+",m[1])];assert len(v)==2296;return v
 lo,body,ctrl=(arr(name) for name in ("ALL_LO","ALL_HI_BODY","ALL_CTRL24"))
 result=[]
 for i in range(768,1160):
  assert 0<=body[i]<2**41 and 0<=ctrl[i]<2**23
  hi=(ctrl[i]<<41)|body[i]
  result.append({"slot":i-768,"lo":f"{lo[i]:016x}","hi":f"{hi:016x}","body":f"{body[i]:x}","ctrl":ctrl[i]})
 text=b"".join(struct.pack("<QQ",int(x["lo"],16),int(x["hi"],16)) for x in result)
 assert hashlib.sha256(text).hexdigest()==EXPECTED_TEXT
 return result
if __name__=="__main__":
 Path(sys.argv[2]).write_text(json.dumps(extract(sys.argv[1]),indent=2)+"\n")
