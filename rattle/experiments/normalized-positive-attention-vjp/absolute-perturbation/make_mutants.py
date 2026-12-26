import pathlib,sys
d=pathlib.Path(sys.argv[1]);s=(d/'Attention.antt').read_text()
m={
'omit-total-mass-error':('abs_probability_radius w S T d D = inv T * (d + (inv S * w) * D)','abs_probability_radius w S T d D = inv T * d'),
'accept-empty-anchor':('PositiveWitness [] = ⊥','PositiveWitness [] = Unit {0}'),
'ignore-child-sum-errors':('tree_radius (branch l r e b) = (tree_radius l + tree_radius r) + b','tree_radius (branch l r e b) = b'),
'undercount-tree-addition':('add_count (branch l r e b) = suc (add_count l +n add_count r)','add_count (branch l r e b) = add_count l +n add_count r')
}
for n,(a,b) in m.items():
 assert s.count(a)==1,(n,s.count(a))
 p=d/'mutants'/n;p.mkdir(parents=True,exist_ok=True);(p/'Attention.antt').write_text(s.replace(a,b))
