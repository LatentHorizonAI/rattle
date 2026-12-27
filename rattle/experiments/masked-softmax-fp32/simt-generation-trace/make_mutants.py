from pathlib import Path
import json
source=Path("Field.antt").read_text()
for name, old, new in json.loads("[[\"early-release\",\"StepOK n M owner g clock (suc zero,t,a,active) = All n M g clock\",\"StepOK n M owner g clock (suc zero,t,a,active) = Valid n M g clock\"],[\"skip-arrival\",\"arrive g clock t u = pick (eqnat u t) (suc g) (clock u)\",\"arrive g clock t u = pick (eqnat u t) g (clock u)\"],[\"mixed-phase\",\"(Enabled n M (3,t,a,active)) × (clock t ≡ g) × (g % 2 ≡ 0) × (owner a ≡ t)\",\"(Enabled n M (3,t,a,active)) × (clock t ≡ g) × (g % 2 ≡ 1) × (owner a ≡ t)\"],[\"wrong-writer\",\"(owner a ≡ t)\\nStepOK\",\"(owner a ≡ owner a)\\nStepOK\"],[\"waiting-reader\",\"(Enabled n M (2,t,a,active)) × (clock t ≡ g) × (g % 2 ≡ 1)\",\"(Enabled n M (2,t,a,active)) × (clock t ≡ suc g) × (g % 2 ≡ 1)\"],[\"inactive-source\",\"(active dst ≡ true) × (active src ≡ true)\",\"(active dst ≡ true) × (active src ≡ active src)\"],[\"mixed-generation\",\"(gen dst ≡ gen src) × (tag dst ≡ tag src)\",\"(gen dst ≡ gen dst) × (tag dst ≡ tag src)\"]]"):
    assert source.count(old)==1, name
    d=Path(name);d.mkdir(exist_ok=True);(d/"Field.antt").write_text(source.replace(old,new))
