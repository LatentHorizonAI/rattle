import pathlib,sys,re
d=pathlib.Path(sys.argv[1]);s=(d/'Butterfly.antt').read_text()
def replace_word(j,modify):
 a=re.search(rf'^w{j} = \((\d+),(\d+)\)$',s,re.M);lo,hi=map(int,a.groups());lo=modify(lo)
 out=s[:a.start()]+f'w{j} = ({lo},{hi})'+s[a.end():]
 vals=(lo%65536,(lo//65536)%256,(lo//16777216)%256,(lo//4294967296)%256,(lo//9007199254740992)%32,(lo//1099511627776)%32,lo//4294967296,(lo//1099511627776)*4,hi%256,hi//1099511627776,hi%1099511627776)
 keys=['op','dst','src1','src2','delta','clamp','imm','offset','multiplier','control','body']
 rec=f'pub fields{j} : decode w{j} ≡ record {{'+'; '.join(f'{k} = {v}' for k,v in zip(keys,vals))+'}'
 out,n=re.subn(rf'^pub fields{j} :.*$',rec,out,flags=re.M);assert n==1
 return out
omit=s.replace('w8 ∷ w9 ∷ w10','w8 ∷ w10').replace('addressop ∷ loadop ∷ shuffleop ∷ addop ∷ shuffleop ∷ addop ∷ shuffleop ∷ addop','addressop ∷ loadop ∷ shuffleop ∷ addop ∷ shuffleop ∷ addop ∷ addop')
m={
'peer-wrong-final-fadd-with-local-fields':replace_word(15,lambda lo:(lo&~(255<<24))|(7<<24)),
'peer-omitted-shuffle-stage':omit,
'wrong-store-value-with-local-fields':replace_word(16,lambda lo:(lo&~(255<<32))|(8<<32)),
'wrong-stride-with-local-fields':replace_word(2,lambda lo:(lo&~(((1<<32)-1)<<32))|(8<<32)),
}
for n,t in m.items():
 assert t!=s
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Butterfly.antt').write_text(t)
