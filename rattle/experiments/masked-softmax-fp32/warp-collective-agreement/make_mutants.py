from pathlib import Path
import json
source=Path("Field.antt").read_text()
for name, old, new in json.loads("[[\"wrong-mask\",\"(MaskAgreement n e.3 M) × (count e.0 ≡ zero)\",\"(MaskAgreement n e.3 e.3) × (count e.0 ≡ zero)\"],[\"wrong-instance\",\"(e.1 ≡ generation) ×\\n    (e.2 ≡ tag)\",\"(e.1 ≡ e.1) ×\\n    (e.2 ≡ tag)\"],[\"wrong-qualifier\",\"(e.2 ≡ tag) × (MaskAgreement n e.3 M)\",\"(e.2 ≡ e.2) × (MaskAgreement n e.3 M)\"],[\"duplicate-arrival\",\"(count e.0 ≡ zero) × (e.5 ≡ input e.0)\",\"(count e.0 ≡ count e.0) × (e.5 ≡ input e.0)\"],[\"wrong-register\",\"(count e.0 ≡ zero) × (e.5 ≡ input e.0)\",\"(count e.0 ≡ zero) × (e.5 ≡ e.5)\"],[\"incomplete-return\",\"(Complete n M count) × (Member n M dst)\",\"(zero ≡ zero) × (Member n M dst)\"],[\"inactive-source\",\"(active dst ≡ true) × (active src ≡ true)\",\"(active dst ≡ true) × (active src ≡ active src)\"],[\"wrong-butterfly\",\"bfly_source base off d side = base + off + pick side 0 d\",\"bfly_source base off d side = base + off + pick side d 0\"]]"):
    assert source.count(old)==1, name
    d=Path(name);d.mkdir(exist_ok=True);(d/"Field.antt").write_text(source.replace(old,new))
