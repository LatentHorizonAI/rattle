# SPDX-License-Identifier: Apache-2.0
# Generate explicit semantic calls from independent disassembly mnemonics.
# Raw low instruction words are not read. Upper word is used solely to extract
# observed schedule control; fields for instruction bodies are encoded below.
from pathlib import Path
import re,json
def parse_reference(path):
 lines=Path(path).read_text().splitlines()
 out=[]
 def reg(s):
  return 255 if s=='RZ' else int(s[1:].split('.')[0])
 def n(s):return int(s,0)
 def hexn(n):return f'0x{n:x}'
 for i,l in enumerate(lines):
  m=re.search(r'/\*([0-9a-f]{4})\*/\s+([@A-Z][^;]*);\s+/\*',l)
  if not m:continue
  off=int(m[1],16)
  if off!=len(out)*16:raise ValueError((off,len(out)))
  inst=m[2].strip()
  ctrl=int(re.search(r'0x([\da-f]+)',lines[i+1])[1],16)>>40
  # All body constants derived from known instruction forms, not raw words.
  match=lambda p:re.fullmatch(p,inst)
  body=0;kind='';args=[]
  if (q:=match(r'MOV (R\d+), c\[0x0\]\[(0x[\da-f]+)\]')):
   kind='cb';args=[0x7a02,reg(q[1]),0,n(q[2])];body=0xf00
  elif (q:=match(r'S2R (R\d+), SR_TID.X')):
   kind='pack';args=[0x7919,reg(q[1]),0,0];body=0x2100
  elif (q:=match(r'MOV (R\d+), (0x[\da-f]+)')):
   kind='pack';args=[0x7802,reg(q[1]),0,n(q[2])];body=0xf00
  elif (q:=match(r'IMAD.WIDE.U32 (R\d+), (R\d+), (R\d+), c\[0x0\]\[(0x[\da-f]+)\]')):
   kind='cb';args=[0x7625,reg(q[1]),reg(q[2]),n(q[4])];body=0x78e0000+reg(q[3])
  elif (q:=match(r'LDG.E.64.SYS (R\d+), \[(R\d+)\]')):
   kind='pack';args=[0x7381,reg(q[1]),reg(q[2]),0];body=0x1eeb00
  elif (q:=match(r'LOP3.LUT P0, RZ, (R\d+(?:\.reuse)?), (0x[\da-f]+), RZ, (0x[\da-f]+), !PT')):
   kind='lop3';args=[255,reg(q[1]),n(q[2])];body=f'lop3_body(0,{n(q[3])},255)'
  elif (q:=match(r'LOP3.LUT (R\d+), (R\d+), (0x[\da-f]+), RZ, (0x[\da-f]+), !PT')):
   kind='lop3';args=[reg(q[1]),reg(q[2]),n(q[3])];body=f'lop3_body(14,{n(q[4])},255)'
  elif (q:=match(r'SHF.L.U32 (R\d+), (R\d+), (0x[\da-f]+), RZ')):
   kind='shf';args=[reg(q[1]),reg(q[2]),n(q[3])];body='shf_body(6,255)'
  elif (q:=match(r'SHF.R.U32.HI (R\d+), RZ, (0x[\da-f]+), (R\d+)')):
   kind='shf';args=[reg(q[1]),255,n(q[2])];body=f'shf_body(278,{reg(q[3])})'
  elif (q:=match(r'SHFL.BFLY PT, (R\d+), (R\d+), (0x[\da-f]+), 0x1f')):
   kind='shuffle';args=[reg(q[1]),reg(q[2]),[16,8,4,2,1].index(n(q[3]))];body=0xe0000
  elif (q:=match(r'FMNMX (R\d+), (R\d+), (R\d+), !PT')):
   kind='pack';args=[0x7209,reg(q[1]),reg(q[2]),reg(q[3])];body=0x7800000
  elif (q:=match(r'@!P0 STS \[(R\d+)\], (R\d+)')):
   kind='pack';args=[0x8388,0,reg(q[1]),reg(q[2])];body=0x800
  elif match(r'BAR.SYNC 0x0'):
   kind='pack';args=[0x7b1d,0,0,0];body=0
  elif (q:=match(r'LDS.U (R\d+), \[(R\d+)\]')):
   kind='pack';args=[0x7984,reg(q[1]),reg(q[2]),0];body=0x1800
  elif (q:=match(r'FADD (R\d+), (R\d+), -(R\d+)')):
   kind='negadd';args=[reg(q[1]),reg(q[2]),reg(q[3])]
  elif (q:=match(r'FADD (R\d+), (R\d+), (R\d+)')):
   kind='pack';args=[0x7221,reg(q[1]),reg(q[2]),reg(q[3])]
  elif (q:=match(r'FMUL (R\d+), (R\d+), 1.4426950216293334961')):
   kind='pack';args=[0x7820,reg(q[1]),reg(q[2]),0x3fb8aa3b];body=0x400000
  elif (q:=match(r'MUFU.(EX2|RCP) (R\d+), (R\d+)')):
   kind='pack';args=[0x7308,reg(q[2]),0,reg(q[3])];body=0x800 if q[1]=='EX2' else 0x1000
  elif (q:=match(r'FMUL (R\d+), (R\d+), (R\d+)')):
   kind='pack';args=[0x7220,reg(q[1]),reg(q[2]),reg(q[3])];body=0x400000
  elif (q:=match(r'STG.E.64.SYS \[(R\d+)\], (R\d+)')):
   kind='pack';args=[0x7386,0,reg(q[1]),reg(q[2])];body=0x10eb00
  elif match(r'EXIT'):
   kind='pack';args=[0x794d,0,0,0];body=0x3800000
  elif match(r'BRA .*'):
   kind='pack';args=[0x7947,0,0,0xfffffff0];body=0x383ffff
  elif match(r'NOP'):
   kind='pack';args=[0x7918,0,0,0]
  else:raise ValueError(inst)
  astr=[hexn(a) for a in args]
  if kind=='shuffle':astr[-1]=f'stage_delta({args[-1]})'
  out.append({'slot':off//16,'inst':inst,'kind':kind,'args':args,'control':ctrl,'body':body,'call':f' let _i{off//16}=emit({kind}({",".join(astr)}),upper({hexn(ctrl)},{hexn(body) if isinstance(body,int) else body}));'})
 assert len(out)==88
 return out
if __name__=='__main__':
 out=parse_reference('block_softmax.disasm.txt')
 Path('semantic_slots.json').write_text(json.dumps(out,indent=2)+'\n')
 Path('semantic_calls.rt.txt').write_text('\n'.join(a['call'] for a in out)+'\n')

