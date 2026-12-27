from pathlib import Path
import json
s=Path("Integration.antt").read_text()
for name,old,new in json.loads("[[\"missing-reuse-barrier\",\"(31517,4481609394814976) ∷\\n    \",\"\"],[\"colliding-site-tag\",\"site_tag pc warp = 8 * pc + warp\",\"site_tag pc warp = 4 * pc + warp\"],[\"admit-duplicate\",\"AtMost count es = (t : ℕ) → count t + C.occurrences t es ≤ 1\",\"AtMost count es = (t : ℕ) → count t + C.occurrences t es ≤ 2\"],[\"wrong-register\",\"incoming s warp reg t = reg s.0 warp s.4 t\",\"incoming s warp reg t = reg s.0 warp s.3 t\"],[\"wrong-mask\",\"(C.MaskAgreement n e.3 M) × (e.5 ≡ input e.0)\",\"(C.MaskAgreement n e.3 e.3) × (e.5 ≡ input e.0)\"],[\"early-barrier\",\"s.2 ≡ 2 → G.All 256 full s.1 clock →\",\"s.2 ≡ 2 → G.Valid 256 full s.1 clock →\"],[\"wrong-reader-event\",\"read_event t active = (2,t,t % 8,active)\",\"read_event t active = (2,t,t % 4,active)\"]]"):
 assert s.count(old)==1,name
 d=Path("final-"+name);d.mkdir(exist_ok=True);(d/"Integration.antt").write_text(s.replace(old,new))
