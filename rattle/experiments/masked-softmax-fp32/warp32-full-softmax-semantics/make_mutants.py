import pathlib,sys,re
d=pathlib.Path(sys.argv[1]);s=(d/'Butterfly.antt').read_text()
def replace_word(j,modify):
 a=re.search(rf'^w{j} = \((\d+),(\d+)\)$',s,re.M);lo,hi=map(int,a.groups());lo=modify(lo)
 out=s[:a.start()]+f'w{j} = ({lo},{hi})'+s[a.end():]
 vals=(lo%65536,(lo//65536)%256,(lo//16777216)%256,(lo//4294967296)%256,(lo//9007199254740992)%32,(lo//1099511627776)%32,lo//9223372036854775808,lo//4294967296,(lo//1099511627776)*4,hi%256,hi//1099511627776,hi%1099511627776)
 keys=['op','dst','src1','src2','delta','clamp','sign','imm','offset','multiplier','control','body']
 rec=f'pub fields{j} : decode w{j} ≡ record {{'+'; '.join(f'{k} = {v}' for k,v in zip(keys,vals))+'}'
 out,n=re.subn(rf'^pub fields{j} :.*$',rec,out,flags=re.M);assert n==1
 return out
m={
'peer-max-to-add-with-local-fields':replace_word(6,lambda lo:(lo&~65535)|0x7221),
'peer-vjp-sign-with-local-fields':replace_word(41,lambda lo:lo^(1<<63)),
'wrong-denom-operand-with-local-fields':replace_word(27,lambda lo:(lo&~(255<<24))|(0<<24)),
'wrong-dot-operand-with-local-fields':replace_word(40,lambda lo:(lo&~(255<<24))|(0<<24)),
}
for n,t in m.items():
 assert t!=s
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Butterfly.antt').write_text(t)
