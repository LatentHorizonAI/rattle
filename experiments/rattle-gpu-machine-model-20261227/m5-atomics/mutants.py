#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mutation check for m5-atomics: every deliberately wrong variant must be REJECTED.

Each mutant is a copy of the module's files in mutants/mNN/ with one exact text edit (or a small set of
edits for a dropped hypothesis), checked by
  theory mutants: tools/antt_check.sh --fresh mutants/mNN/antt mutants/mNN/GpuAtomics.antt   (fresh cache)
  crate mutants:  tools/build_crate.py mutants/mNN mutants/mNN/run --upto theorem
A mutant counts as rejected when the check exits non-zero for a reason other than the gate (exit 75).
Writes receipts/mutants.json.   Run: python3 -I mutants.py
"""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
W = str(__import__("pathlib").Path(__file__).resolve().parents[1])
ANTT_CHECK = W + "/tools/antt_check.sh"
BUILD = W + "/tools/build_crate.py"
FILES = ["crate.json", "SpecLib.antt", "Lib.antt", "GpuAtomics.antt", "atomics.rt"]

MUTANTS = [
 ("m01", "theory", "GpuAtomics.antt", "add_new without the 2^32 wrap (wrong definition)",
  [("add_new old b = (old + b) % 4294967296", "add_new old b = old + b")]),
 ("m02", "theory", "GpuAtomics.antt", "inc_new tests old > b instead of old >= b (off by one)",
  [("inc_new old b = cond (leb b old) 0 (old + 1)", "inc_new old b = cond (ltb b old) 0 (old + 1)")]),
 ("m03", "theory", "GpuAtomics.antt", "dec_new tests old >= b instead of old > b (off by one)",
  [("dec_new old b = cond (eqb old 0 || ltb b old) b (old - 1)", "dec_new old b = cond (eqb old 0 || leb b old) b (old - 1)")]),
 ("m04", "theory", "GpuAtomics.antt", "cas_new with its two branches swapped (wrong definition)",
  [("cas_new old c n = cond (eqb old c) n old", "cas_new old c n = cond (eqb old c) old n")]),
 ("m05", "theory", "GpuAtomics.antt", "tickets_unique with the hypothesis n <= 2^32 dropped",
  [("→ init < 4294967296 → length s ≤ 4294967296\n    → j < k → k < length s", "→ init < 4294967296\n    → j < k → k < length s"),
   ("tickets_unique init s j k h hn hjk hk e =", "tickets_unique init s j k h hjk hk e =")]),
 ("m06", "theory", "GpuAtomics.antt", "tickets_unique with the bound off by one (n <= 2^32 + 1)",
  [("length s ≤ 4294967296", "length s ≤ 4294967297")]),
 ("m07", "theory", "GpuAtomics.antt", "atom.xor modelled as bitwise or (wrong definition)",
  [("xor_new old b = bit_xor old b", "xor_new old b = bit_or old b")]),
 ("m08", "theory", "GpuAtomics.antt", "atom.exch modelled as max (wrong definition; exch would become order independent)",
  [("exch_new old b = b", "exch_new old b = max old b")]),
 ("m09", "theory", "GpuAtomics.antt", "non-atomic machine whose st increments memory itself (no update can be lost)",
  [("ni_mem m pc r = cond (eqb pc 2) r m", "ni_mem m pc r = cond (eqb pc 2) ((m + 1) % 4294967296) m")]),
 ("m10", "theory", "GpuAtomics.antt", "add_list_closed with the hypothesis init < 2^32 dropped",
  [("pub add_list_closed : (init : ℕ) (vs : List ℕ) → init < 4294967296\n", "pub add_list_closed : (init : ℕ) (vs : List ℕ)\n"),
   ("add_list_closed init [] h = omega", "add_list_closed init [] = omega"),
   ("add_list_closed init (v ∷ vs) h = add_list_closed ((init + v) % 4294967296) vs omega ∙ omega",
    "add_list_closed init (v ∷ vs) = add_list_closed ((init + v) % 4294967296) vs ∙ omega")]),
 ("m11", "crate", "atomics.rt", "gpu_mm_atomics_max body returns the minimum (wrong body)",
  [("    if old < v { v } else { old }\n", "    if old < v { old } else { v }\n")]),
 ("m12", "crate", "atomics.rt", "gpu_mm_atomics_inc body compares old > b instead of old >= b (off by one)",
  [("    if old >= b { 0 } else { old + 1 }\n", "    if old > b { 0 } else { old + 1 }\n")]),
 ("m13", "crate", "atomics.rt", "gpu_mm_atomics_dec body compares old >= b instead of old > b (off by one)",
  [("    if old == 0 { b } else if old > b { b } else { old - 1 }\n", "    if old == 0 { b } else if old >= b { b } else { old - 1 }\n")]),
 ("m14", "crate", "atomics.rt", "gpu_mm_atomics_add body adds one too many (wrong body)",
  [("    (wide % 4294967296) as u32\n", "    ((wide + 1) % 4294967296) as u32\n")]),
 ("m15", "crate", "atomics.rt", "gpu_mm_atomics_cas body with the comparison negated (wrong body)",
  [("    if old == cmp { val } else { old }\n", "    if old != cmp { val } else { old }\n")]),
 ("m16", "crate", "atomics.rt", "gpu_mm_atomics_xor body computes or (wrong body)",
  [("    old ^ v\n", "    old | v\n")]),
 ("m17", "crate", "atomics.rt", "gpu_mm_atomics_add contract names the wrong model operation (amax instead of aadd)",
  [("    ensures model { result ≡ atom_new (aadd v) old }", "    ensures model { result ≡ atom_new (amax v) old }")]),
]

ERR = re.compile(r"(TypeMismatch|TacticRefused|Scope|Parse|Layout|CannotInfer|MissingCases|ResourceLimit|NotStructural|unsolved|error)")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


THEORY_ERR = re.compile(r"^src/Lib\.antt:(\d+):(\d+): (?!warning|note)([A-Za-z]+): in `([^`]+)`")


def analyze(text):
    """First error line, every declaration the checker refused, failing crate goals, first counterexample."""
    first, refused, skipped, goals, cex = "", [], [], [], ""
    for line in text.splitlines():
        s = line.strip()
        m = THEORY_ERR.match(s)
        if m:
            first = first or s[:600]
            (skipped if m.group(3) == "DependsOnUnadmitted" else refused).append(m.group(4))
            continue
        dm = re.match(r"^src/Lib\.antt:\d+:\d+: DependsOnUnadmitted: .* were not checked: (.*)$", s)
        if dm:
            skipped += [x.strip().split(" ")[0] for x in dm.group(1).split(",") if x.strip()]
            continue
        if s.startswith("error"):
            first = first or s[:600]
            continue
        g = re.match(r"^goal ([\w-]+), line (\d+) :", s)
        if g:
            goals.append(g.group(1) + "@line" + g.group(2))
        if not cex and (s.startswith("-- at ") or ", at `" in s or "fails, at `" in s):
            cex = s[:600]
    summary = ""
    for line in text.splitlines():
        if re.match(r"^src/Lib\.antt: \d+ declaration", line.strip()):
            summary = line.strip()[:300]
    return {"first_error": first, "refused_declarations": sorted(set(refused)),
            "not_checked_depends_on_refused": sorted(set(skipped)),
            "failing_goals": list(dict.fromkeys(goals)), "first_counterexample": cex, "checker_summary": summary}


def first_error(text):
    return analyze(text)["first_error"]


def run(cmd, log):
    for attempt in range(4):
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = p.stdout
        if p.returncode != 75:
            break
        time.sleep(60)
    with open(log, "w") as f:
        f.write(out)
    return p.returncode, out


def from_logs():
    """Rebuild receipts/mutants.json from the saved logs of a finished run (no re-check, no new caches)."""
    rp = os.path.join(HERE, "receipts", "mutants.json")
    rec = json.load(open(rp))
    for r in rec["mutants"]:
        d = os.path.join(HERE, "mutants", r["id"])
        out = open(os.path.join(d, "check.log")).read()
        if r["kind"] == "crate":
            rdir = r["command"].split()[3]
            sp = os.path.join(rdir, "theorem.stderr")
            if os.path.exists(sp):
                out += "\n" + open(sp).read()
        r.update(analyze(out))
    rec["first_error_extraction"] = "re-extracted from the saved logs by analyze() (python3 -I mutants.py --from-logs)"
    with open(rp, "w") as f:
        json.dump(rec, f, indent=1)
    for r in rec["mutants"]:
        print(r["id"], r["exit_code"], "REJECTED" if r["rejected"] else "NOT REJECTED", r["refused_declarations"] or r["failing_goals"], "|", r["first_error"][:140])
    print("total", rec["total"], "rejected", rec["rejected"])
    return 0 if rec["all_rejected"] else 1


def main():
    if "--from-logs" in sys.argv:
        return from_logs()
    results = []
    for mid, kind, target, desc, edits in MUTANTS:
        d = os.path.join(HERE, "mutants", mid)
        os.makedirs(d, exist_ok=True)
        for fn in FILES:
            shutil.copyfile(os.path.join(HERE, fn), os.path.join(d, fn))
        path = os.path.join(d, target)
        text = open(path).read()
        for old, new in edits:
            n = text.count(old)
            if n != 1:
                raise SystemExit(f"{mid}: edit anchor occurs {n} times: {old!r}")
            text = text.replace(old, new)
        open(path, "w").write(text)
        if kind == "theory":
            cmd = [ANTT_CHECK, "--fresh", os.path.join(d, "antt"), path]
        else:
            rdir = os.path.join(d, "run")
            if os.path.exists(rdir):
                k = 2
                while os.path.exists(rdir + f"{k}"):
                    k += 1
                rdir = rdir + f"{k}"
            cmd = ["python3", BUILD, d, rdir, "--upto", "theorem"]
        t0 = time.time()
        rc, out = run(cmd, os.path.join(d, "check.log"))
        if kind == "crate":
            stderr_path = os.path.join(rdir, "theorem.stderr")
            if os.path.exists(stderr_path):
                out = out + "\n" + open(stderr_path).read()
        info = analyze(out)
        err = info["first_error"]
        rejected = rc not in (0, 75)
        results.append({"id": mid, "kind": kind, "file": target, "description": desc,
                        "edits": [{"from": o, "to": n} for o, n in edits],
                        "command": " ".join(cmd), "exit_code": rc, "rejected": rejected,
                        "first_error": err, **{k: v for k, v in info.items() if k != "first_error"},
                        "mutant_sha256": sha(path),
                        "log": os.path.join("mutants", mid, "check.log"), "elapsed_s": round(time.time() - t0, 2)})
        print(mid, kind, "rc=%d" % rc, "REJECTED" if rejected else "NOT REJECTED", "|", err[:160], flush=True)
    rec = {"schema": "cc-gpu-machine-model.mutants.v1", "module": "m5-atomics",
           "original_sha256": {fn: sha(os.path.join(HERE, fn)) for fn in FILES},
           "total": len(results), "rejected": sum(r["rejected"] for r in results),
           "all_rejected": all(r["rejected"] for r in results), "mutants": results,
           "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    os.makedirs(os.path.join(HERE, "receipts"), exist_ok=True)
    with open(os.path.join(HERE, "receipts", "mutants.json"), "w") as f:
        json.dump(rec, f, indent=1)
    print("total", rec["total"], "rejected", rec["rejected"])
    return 0 if rec["all_rejected"] else 1


if __name__ == "__main__":
    sys.exit(main())
