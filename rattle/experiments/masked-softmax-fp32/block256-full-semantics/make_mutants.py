# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re,struct,hashlib,json
d=Path(__file__).parent;s=(d/'Butterfly.antt').read_text()
pat=r'^w(\d+) = \((\d+),(\d+)\)$'
words=[(int(i),int(lo),int(hi)) for i,lo,hi in re.findall(pat,s,re.M)]
assert len(words)==88
assert [x[0] for x in words]==list(range(88))
def fields(lo,hi):
 return dict(op=lo%65536,dst=lo//65536%256,src1=lo//16777216%256,src2=lo//4294967296%256,delta=lo//9007199254740992%32,clamp=lo//1099511627776%32,sign=lo//9223372036854775808,imm=lo//4294967296,offset=lo//1099511627776*4,multiplier=hi%256,control=hi//1099511627776,body=hi%1099511627776)
def raw(ws):
 return b''.join(struct.pack('<QQ',lo,hi) for _,lo,hi in ws)
def replace_word(i,lo,hi):
 old=words[i]
 result=s.replace(f'w{i} = ({old[1]},{old[2]})',f'w{i} = ({lo},{hi})')
 result,n=re.subn(rf'^pub fields{i} : decode w{i} ≡ record .*$',f'pub fields{i} : decode w{i} ≡ record {{'+'; '.join(f'{k} = {v}' for k,v in fields(lo,hi).items())+'}',result,flags=re.M)
 assert n==1
 ws=list(words);ws[i]=(i,lo,hi)
 return result,raw(ws)
mutants={}
mutants['writer-shift']=replace_word(17,(words[17][1]&~(0xff<<32))|(1<<32),words[17][2])
# Actual removed instruction, NOT a length equality control. Keep the
# decoded constant/field lemma but delete its use in all real trace lists.
result=s
for list_name in ['actual_words','body_words','sum_words','all_data_words']:
 pattern=rf'^({list_name} = .*)w36 ∷ (.*)$'
 result,n=re.subn(pattern,r'\1\2',result,flags=re.M);assert n==1,list_name
for list_name,index in [('sum_kinds',36-32),('all_data_kinds',36-8)]:
 def rem(m):
  vs=m[1].split(' ∷ ');assert vs[index]=='b_scaffold';del vs[index];return f'{list_name} = '+' ∷ '.join(vs)
 result,n=re.subn(rf'^{list_name} = (.*)$',rem,result,flags=re.M);assert n==1
mutants['missing-reuse']=(result,raw([w for w in words if w[0]!=36]))
mutants['wrong-max-op']=replace_word(9,(words[9][1]&~0xffff)|0x7221,words[9][2])
mutants['wrong-vjp-sign']=replace_word(75,words[75][1]&~(1<<63),words[75][2])
mutants['wrong-output-stride']=replace_word(2,(words[2][1]&~(0xff<<32))|(4<<32),words[2][2])
results={}
for n,(m,b) in mutants.items():
 (d/f'mutant-{n}.antt').write_text(m)
 results[n]={'source_sha256':hashlib.sha256(m.encode()).hexdigest(),'text_bytes':len(b),'text_sha256':hashlib.sha256(b).hexdigest()}
assert results['writer-shift']['text_sha256']=='36a03b3384cf80b301b64ed7b974399f44751c54e4355c7bc05682a8fc12aa0d'
assert results['missing-reuse']['text_sha256']=='dc4c07b2ae6f5b97b9d9a49184e4a89a856c700746c44c62f9a82b91f42b2485'
(d/'mutant_hashes.json').write_text(json.dumps(results,indent=2)+'\n')
