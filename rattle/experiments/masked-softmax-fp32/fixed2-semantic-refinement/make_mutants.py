import pathlib,sys,re,struct
d=pathlib.Path(sys.argv[1]);s=(d/'Semantics.antt').read_text()
def replace_word(j,modify):
 a=re.search(rf'^w{j} = \((\d+),(\d+)\)$',s,re.M);lo,hi=map(int,a.groups());lo=modify(lo)
 out=s[:a.start()]+f'w{j} = ({lo},{hi})'+s[a.end():]
 vals=(lo%65536,(lo//65536)%256,(lo//16777216)%256,(lo//4294967296)%256,lo//9223372036854775808,lo//4294967296,hi//1099511627776,hi%1099511627776)
 keys=['op','dst','src1','src2','sign','imm','control','body']
 # Deliberately update local field equation so semantic theorem must fail.
 rec=f'pub fields{j} : decode w{j} ≡ record {{'+'; '.join(f'{k} = {v}' for k,v in zip(keys,vals))+'}'
 out,n=re.subn(rf'^pub fields{j} :.*$',rec,out,flags=re.M);assert n==1
 return out
m={
'wrong-shift-sign-with-local-fields':replace_word(5,lambda lo:lo^(1<<63)),
'wrong-dot-source-with-local-fields':replace_word(19,lambda lo:(lo&~(255<<32))|(8<<32)),
'omitted-denominator':s.replace('inactive ∷ addop ∷ invop ∷ mulop','inactive ∷ inactive ∷ invop ∷ mulop'),
'wrong-mask-admission':s.replace('eligible true false = false','eligible true false = true')
}
for n,t in m.items():
 assert t!=s
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Semantics.antt').write_text(t)
