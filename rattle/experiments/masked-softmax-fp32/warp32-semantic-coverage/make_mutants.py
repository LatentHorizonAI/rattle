import pathlib,sys
d=pathlib.Path(sys.argv[1]);s=(d/'Butterfly.antt').read_text()
m={
'self-partner':('d * (1 - ((l / d) % 2))','d * ((l / d) % 2)'),
'repeated-delta':('s8 op f = step 8 op (s16 op f)','s8 op f = step 16 op (s16 op f)'),
'omitted-stage':('s1 op f = step 1 op (s2 op f)','s1 op f = s2 op f'),
'partial-mask-admitted':('FullGuard mask lanes = (mask ≡ 4294967295) × (lanes ≡ 32)','FullGuard mask lanes = Unit {0} × (lanes ≡ 32)'),
}
for n,(a,b) in m.items():
 assert s.count(a)==1,(n,s.count(a))
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Butterfly.antt').write_text(s.replace(a,b))
