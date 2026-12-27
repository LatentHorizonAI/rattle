from pathlib import Path
import json
source=Path("Field.antt").read_text()
for name, old, new in json.loads("[[\"wrong-binade\",\"lattice (suc e) zero ≡ lattice e (base - 1) + spacing e\",\"lattice (suc e) zero ≡ lattice e (base - 1) + spacing (suc e)\"],[\"underestimate-span\",\"value (b + k) ≤ value b + k * spacing (exponent (b + k))\",\"value (b + k) ≤ value b + k * spacing (exponent b)\"],[\"omit-reference-rounding\",\"(stepError * (2 * den) + referenceSpacing * den)\\nreference_plus_approx\",\"(stepError * (2 * den))\\nreference_plus_approx\"],[\"omit-ftz\",\"numerator ≤ (base - 1) * den + preError\",\"numerator ≤ preError\"],[\"invalid-positive-range\",\"(pow2 298 ≤ pow2 275 * v)\",\"(pow2 298 ≤ pow2 274 * v)\"],[\"omit-unprobed-premise\",\"¬ (Sampled omitted) → ¬ (Within bad (ideal omitted) k)\",\"((x : ℕ) → Sampled x) → ¬ (Within bad (ideal omitted) k)\"]]"):
    assert source.count(old)==1, name
    d=Path(name);d.mkdir(exist_ok=True);(d/"Field.antt").write_text(source.replace(old,new))
