# SPDX-License-Identifier: Apache-2.0
import re,hashlib,struct
from pathlib import Path
d=Path(__file__).parent
asm=(d/'block_softmax.disasm.txt').read_text()
rows=re.findall(r'/\*([0-9a-f]{4})\*/\s+(.*?)\s*;\s*/\* (0x[0-9a-f]{16}) \*/\s*\n\s*/\* (0x[0-9a-f]{16}) \*/',asm.split('.text.softmax_block256:')[1])
assert len(rows)==88
assert [int(x[0],16) for x in rows]==list(range(0,1408,16))
raw=b''.join(struct.pack('<QQ',int(lo,16),int(hi,16)) for _,_,lo,hi in rows)
assert hashlib.sha256(raw).hexdigest()=='b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8'
def fields(lo,hi):
 return dict(op=lo%65536,dst=lo//65536%256,src1=lo//16777216%256,src2=lo//4294967296%256,delta=lo//9007199254740992%32,clamp=lo//1099511627776%32,sign=lo//9223372036854775808,imm=lo//4294967296,offset=lo//1099511627776*4,multiplier=hi%256,control=hi//1099511627776,body=hi%1099511627776)
out=[]
for j,(_,op,l,h) in enumerate(rows):
 lo,hi=int(l,16),int(h,16)
 out += [f'abbrev pub w{j} : Word',f'w{j} = ({lo},{hi})',f'pub fields{j} : decode w{j} ≡ record {{'+'; '.join(f'{k} = {v}' for k,v in fields(lo,hi).items())+'}',f'fields{j} = refl']
def words(name,start,end):
 return [f'abbrev pub {name} : List Word',f'{name} = '+' ∷ '.join(f'w{i}' for i in range(start,end))+' ∷ []']
out += words('actual_words',0,88)
out += words('body_words',0,81)
for name,a,b in [('load_words',0,8),('max_words',8,29),('weight_words',29,32),('sum_words',32,53),('prob_words',53,56),('dot_words',56,75),('tail_words',75,81),('padding_words',81,88)]:
 out+=words(name,a,b)
(d/'Words.generated.antt').write_text('\n'.join(out)+'\n')
