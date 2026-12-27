#!/usr/bin/env python3
"""Deliberately wrong variants of the M6 theory and oracle; every one must be REJECTED.

Each mutant is a copy in mutants/mNN/ with one recorded edit (old text -> new text, each old text
must occur the stated number of times). Theory mutants are checked standalone with
tools/antt_check.sh; oracle mutants go through the crate's theorem stage (tools/build_crate.py
--upto theorem). Writes receipts/mutants.json.
usage: python3 mutants.py RUN_TAG
"""
import json, os, re, shutil, subprocess, sys, time
HERE = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "m6-memmodel")
W = str(__import__("pathlib").Path(__file__).resolve().parents[1])
TAG = sys.argv[1] if len(sys.argv) > 1 else "a"
TH = "GpuMemoryModel.antt"
RT = "memmodel.rt"

M = [
 ("m01", "theory", "relpat-no-fence: drop pattern 3 (fence then strong write) from release patterns", TH,
  [("((isRel es w && eqb a w) || ((isW es a && (isRel es a && (sameLoc es a w && poF es a w))) || (isFence es a && poF es a w)))",
    "((isRel es w && eqb a w) || (isW es a && (isRel es a && (sameLoc es a w && poF es a w))))", 1)]),
 ("m02", "theory", "acqpat-no-acquire-load: an ld.acquire alone is no acquire pattern", TH,
  [("((isAcq es r && eqb r b) || ", "((false && eqb r b) || ", 1)]),
 ("m03", "theory", "sw-without-S: fence.sc order S no longer synchronizes", TH,
  [("swOf n sm rr aq = tab n (λ a b. mget sm a b || anyb n (λ r. mget rr a r && mget aq r b))",
    "swOf n sm rr aq = tab n (λ a b. anyb n (λ r. mget rr a r && mget aq r b))", 1)]),
 ("m04", "theory", "fr-co-reversed: fr = rf⁻¹ ; co⁻¹ instead of rf⁻¹ ; co", TH,
  [("anyb n (λ w. mget rfm w a && mget cm w b)", "anyb n (λ w. mget rfm w a && mget cm b w)", 1)]),
 ("m05", "theory", "checker-drops-fence-sc: the Boolean checker skips the Fence-SC axiom", TH,
  [("fscB n es ca sm = allb n (λ a. allb n (λ b. impB (isFsc es a && (isFsc es b && mget ca a b)) (mget sm a b)))",
    "fscB n es ca sm = true", 1)]),
 ("m06", "theory", "closure-one-squaring: closures by 1 squaring (paths <= 2) instead of 4", TH,
  [("clo n 4", "clo n 1", None), ("clo-sound n 4", "clo-sound n 1", None)]),
 ("m07", "theory", "po-off-by-one: program order uses pos a <= pos b (reflexive)", TH,
  [("ltb (ev es a).pos (ev es b).pos", "ltb (ev es a).pos (suc (ev es b).pos)", 1)]),
 ("m08", "theory", "outcome-weight-off-by-one: observable i weighted 2^(i+1)", TH,
  [("(nE (evsOf t.prog)) t.obs 1", "(nE (evsOf t.prog)) t.obs 2", 1)]),
 ("m09", "theory", "wrong-expected-verdict: claim the SB weak outcome is forbidden", TH,
  [("pub sb-weak-verdict : verdict tSB 0 ≡ true", "pub sb-weak-verdict : verdict tSB 0 ≡ false", 1)]),
 ("m10", "theory", "dropped-hypothesis: verdict-sound without the closure certificate", TH,
  [("(t : Test) (k : ℕ) → closedAll t ≡ true → verdict t k ≡ true → Allowed t k", "(t : Test) (k : ℕ) → verdict t k ≡ true → Allowed t k", 1),
   ("verdict-sound t k hc h = vs-up", "verdict-sound t k h = vs-up", 1),
   ("(closedC (evsOf t.prog)) c hc ip) q.1)", "(closedC (evsOf t.prog)) c refl ip) q.1)", 1)]),
 ("m11", "theory", "table-wrong-mask: export table row 13 (IRIW+F.sc) claims code 5 allowed", TH,
  [("cond (eqb t 13) 65503", "cond (eqb t 13) 65535", 1)]),
 ("m12", "theory", "sc-machine-reads-zero: the SC interleaving machine's loads always return 0", TH,
  [("stepReg es e mem regs i = cond (isR es e && eqb i e) (mem (ev es e).loc) (regs i)",
    "stepReg es e mem regs i = cond (isR es e && eqb i e) 0 (regs i)", 1)]),
 ("m17", "theory", "transcription-error: MP+rel+acq transcribed with ld.relaxed y instead of ld.acquire y", TH,
  [("tMPra = mkT [ [ ST rlx 0 1, ST rel 1 1 ], [ LD acq 1, LD rlx 0 ] ]", "tMPra = mkT [ [ ST rlx 0 1, ST rel 1 1 ], [ LD rlx 1, LD rlx 0 ] ]", 1)]),
 ("m13", "crate", "rt-inverted-bit: gpu_mm_memmodel_allowed returns 1 - bit", RT,
  [("(mask_of(test_id) >> code) % 2", "1 - (mask_of(test_id) >> code) % 2", 1)]),
 ("m14", "crate", "rt-off-by-one-bound: code <= count instead of code < count", RT,
  [("if code < n {", "if code <= n {", 1)]),
 ("m15", "crate", "rt-wrong-weak-code: weak_code(13) returns 3 instead of 5", RT,
  [("if test_id == 13 {\n        5\n", "if test_id == 13 {\n        3\n", 1)]),
 ("m16", "crate", "rt-wrong-mask: mask_of(6) (SB+F.sc) returns 15 instead of 14", RT,
  [("if t == 6 {\n        14\n", "if t == 6 {\n        15\n", 1)]),
]

ERR = re.compile(r"(error|Error|refused|rejected|TypeMismatch|Scope|ResourceLimit|does not|cannot|failed|mismatch)")

def first_error(text):
    for line in text.splitlines():
        if "warning" in line:
            continue
        if re.match(r"\s*src/Lib\.antt:\d+:\d+: ", line) or re.match(r"\s*\S+\.(antt|rt):\d+:\d+", line) or re.match(r"^error", line):
            return line.strip()[:400]
    for line in text.splitlines():
        if ERR.search(line) and "warning" not in line:
            return line.strip()[:400]
    return ""

def main():
    os.makedirs(os.path.join(HERE, "mutants"), exist_ok=True)
    out = []
    for mid, kind, desc, target, edits in M:
        d = os.path.join(HERE, "mutants", "%s-%s" % (mid, TAG))
        if os.path.exists(d):
            print("exists, choose a new tag:", d); return 2
        os.makedirs(d)
        for f in ("crate.json", "SpecLib.antt", "Lib.antt", TH, RT):
            shutil.copy(os.path.join(HERE, f), os.path.join(d, f))
        p = os.path.join(d, target)
        s = open(p).read()
        recs = []
        for old, new, count in edits:
            c = s.count(old)
            if count is not None and c != count:
                raise SystemExit("%s: expected %d occurrence(s) of %r, found %d" % (mid, count, old, c))
            if c == 0:
                raise SystemExit("%s: edit text not found: %r" % (mid, old))
            s = s.replace(old, new)
            recs.append({"file": target, "old": old, "new": new, "occurrences": c})
        open(p, "w").write(s)
        t0 = time.time()
        if kind == "theory":
            # relative project dir: antt_check.sh then runs with its cache off (no disk use per mutant)
            cmd = [W + "/tools/antt_check.sh", os.path.relpath(d + "/antt", HERE), os.path.relpath(p, HERE)]
        else:
            cmd = ["python3", W + "/tools/build_crate.py", d, d + "/run", "--upto", "theorem"]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=HERE)
        text = r.stdout + "\n" + r.stderr
        if kind == "crate":
            for fn in ("theorem.stderr", "theorem.stdout"):
                q = os.path.join(d, "run", fn)
                if os.path.exists(q):
                    text += "\n" + open(q).read()
        open(os.path.join(d, "check.log"), "w").write(text)
        if r.returncode == 75:
            status = "GATE_TIMEOUT"
        else:
            status = "REJECTED" if r.returncode != 0 else "SURVIVED"
        rec = {"id": mid, "kind": kind, "description": desc, "edits": recs, "command": " ".join(cmd),
               "exit_code": r.returncode, "first_error_line": first_error(text), "status": status,
               "elapsed_s": round(time.time() - t0, 2), "log": os.path.join(d, "check.log")}
        print(mid, status, r.returncode, rec["first_error_line"][:160], flush=True)
        out.append(rec)
    summary = {"schema": "cc-gpu-machine-model.mutants.v1", "module": "m6-memmodel", "tag": TAG,
               "total": len(out), "rejected": sum(1 for x in out if x["status"] == "REJECTED"),
               "survived": [x["id"] for x in out if x["status"] != "REJECTED"], "mutants": out}
    os.makedirs(os.path.join(HERE, "receipts"), exist_ok=True)
    json.dump(summary, open(os.path.join(HERE, "receipts", "mutants.json"), "w"), indent=1, ensure_ascii=False)
    print("total", summary["total"], "rejected", summary["rejected"], "survived", summary["survived"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
