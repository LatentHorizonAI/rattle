from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["floor-instead-ceil","ceilN n d = (n +n (d -n 1)) /n d","ceilN n d = n /n d"],["wrong-mul48-scale","Q48 (ah *n bh +n mid)\nmul48_identity","B24 (ah *n bh +n mid)\nmul48_identity"],["complement-upper-not-lower","LowerGrid p pl Q48 → UpperGrid (𝟙 + neg p) (Q48 -n pl) Q48","UpperGrid p pl Q48 → UpperGrid (𝟙 + neg p) (Q48 -n pl) Q48"],["accept-cap-overflow","b ≤n GridCap -n a →\n    (a +n b ≤n GridCap)","b ≤n GridCap →\n    (a +n b ≤n GridCap)"],["omit-sharp-dot-term","((yi +n a) +n (b +n c)) Q48\nsharp_grid_upper","((yi +n a) +n b) Q48\nsharp_grid_upper"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

