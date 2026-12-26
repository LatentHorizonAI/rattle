import pathlib,sys
d=pathlib.Path(sys.argv[1]);s=(d/'Field.antt').read_text()
m={
'bad-inverse-witness':('cert2 = ((129,','cert2 = ((128,'),
'wrong-square-zero':('→ 1 ≤ mulF a a\nnonzero_square','→ mulF a a ≡ zero\nnonzero_square'),
'bad-multiplier':('mulF a b = (a * b) % 257','mulF a b = (a * b) % 256'),
}
for n,(a,b) in m.items():
 assert s.count(a)==1
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Field.antt').write_text(s.replace(a,b))
