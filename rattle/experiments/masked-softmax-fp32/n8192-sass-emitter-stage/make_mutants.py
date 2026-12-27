from pathlib import Path
import json
s=Path("sass_fields.rt").read_text()
for name,old,new in json.loads("[[\"bad-control-shift\",\"{body+ctrl*2199023255552}\",\"{body+ctrl*1099511627776}\"],[\"bad-load-op\",\"{pack_lo(29569,rd,addr,0)}\",\"{pack_lo(29574,rd,addr,0)}\"],[\"bad-store-field\",\"{pack_lo(29574,0,addr,src)}\",\"{pack_lo(29574,src,addr,0)}\"],[\"bad-shuffle-shift\",\"d*9007199254740992}\",\"d*4503599627370496}\"],[\"bad-align-guard\",\"a>=253||a%4!=0||b>=255\",\"a>=253||b>=255\"]]"):
 assert s.count(old)==1,name
 d=Path(name);d.mkdir(exist_ok=True);(d/"sass_fields.rt").write_text(s.replace(old,new))

