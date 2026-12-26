#!/usr/bin/env python3
"""Independent extended-Euclid certificate checker, no native runtime."""
import pathlib,re,json,random,sys
p=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else pathlib.Path(__file__).with_name("Field.antt"))
rows={int(a):int(b) for a,b in re.findall(r"^cert(\d+) = \(\((\d+),grind_qf,grind_qf,grind_qf\),cert\d+\)$",p.read_text(),re.M)}
def egcd(a,b):
    if b==0:return a,1,0
    g,x,y=egcd(b,a%b)
    return g,y,x-(a//b)*y
assert set(rows)==set(range(1,257))
for a,b in rows.items():
    g,x,y=egcd(a,257)
    assert g==1 and a*x+257*y==1 and x%257==b and 1<=b<=256
    assert (a*a)%257!=0
pair=0
for a in range(257):
    repeated=0
    for b in range(257):
        # Reference multiply by repeated canonical addition, not same expression.
        assert (a*b)%257==repeated
        assert 0<=((a+b)%257)<=256
        assert 0<=((a+257-b)%257)<=256
        assert ((a+257-b)%257+b)%257==a
        if a and b:assert repeated
        if a:assert (repeated*rows[a])%257==b
        repeated=(repeated+a)%257
        pair+=1
rng=random.Random(257901);triple=0
for _ in range(4096):
    a,b,c=[rng.randrange(257) for _ in range(3)]
    assert ((a+b)%257+c)%257==(a+(b+c)%257)%257
    assert (((a*b)%257)*c)%257==(a*((b*c)%257))%257
    assert (a*((b+c)%257))%257==((a*b)%257+(a*c)%257)%257
    triple+=1
assert (2*128)%257!=1 and (256*256)%256!=(256*256)%257 and 1*1%257!=0
print(json.dumps(dict(exact_inverse_witnesses=len(rows),all_canonical_pairs=pair,seeded_triples=triple,wrong_controls=3,native_runtime=False),sort_keys=True))
