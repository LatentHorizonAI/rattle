#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deliberately wrong variants of the review lemmas in extras/review/src/SimtReview.antt.

usage: python3 -I run_mutants.py prepare          # write mNN/ project copies (one edit each)
       tools/gate.sh antt python3 -I run_mutants.py run OUT.json [mNN ...]
                                                   # check every mNN/ (or the ones named, merging their
                                                   # rows into OUT.json) in one gate slot, in turn

Each mNN/ is a copy of the extras/review project (antt-project.json, src/Lib.antt, the byte copy
src/GpuSimt.antt of the frozen theory) whose src/SimtReview.antt has exactly one mutation. Every
mutant must be REFUSED (antt check exit status 1). The checks share one cache directory
(cache-shared/): the frozen theory is checked once and reused; a mutated module has new text, so
it is always checked afresh. Nothing is deleted.
"""
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = HERE.parent.parent                      # .../m3-simt
BASE = M / "extras" / "review"
ANTT = "/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt"
CACHE = HERE / "cache-shared"

T_NOOP = "uniform_else_then_side_noop"
T_ISSUE = "issue_busy"
T_SPLIT = "branch_cost_splits"
T_DIV = "divergent_branch_cost_both_sides"
T_R09 = "uniform_branch_then_needs_uniformity"
T_R18 = "split_warp_needs_disjointness"
T_R08 = "cover_needs_bound"

MUTANTS = [
  {"id": "m01", "target": T_NOOP,
   "what": "wrong side: claims the ELSE side (not-taken set) is a no-op in a uniform-else branch; "
           "the proof is adapted to that side, with grind asked for the per-lane emptiness",
   "edits": [("  wexec s (taken_set active e R) R2 ≡ R2\nuniform_else_then_side_noop e s active R R2 h =\n"
              "  fun_ext (λ l. inactive_untouched s (taken_set active e R) R2 l (uniform_else_no_divergence e active R h l))",
              "  wexec s (not_taken_set active e R) R2 ≡ R2\nuniform_else_then_side_noop e s active R R2 h =\n"
              "  fun_ext (λ l. inactive_untouched s (not_taken_set active e R) R2 l (grind (h l)))")]},
  {"id": "m02", "target": T_NOOP,
   "what": "dropped uniformity hypothesis; the per-lane emptiness of the taken set is asked of grind",
   "edits": [("  ((l : ℕ) → active l ≡ true → nz (eval e l (R l)) ≡ false) →\n  wexec s (taken_set active e R) R2 ≡ R2\n"
              "uniform_else_then_side_noop e s active R R2 h =\n"
              "  fun_ext (λ l. inactive_untouched s (taken_set active e R) R2 l (uniform_else_no_divergence e active R h l))",
              "  wexec s (taken_set active e R) R2 ≡ R2\n"
              "uniform_else_then_side_noop e s active R R2 =\n"
              "  fun_ext (λ l. inactive_untouched s (taken_set active e R) R2 l grind)")]},
  {"id": "m03", "target": T_NOOP,
   "what": "the dropped-hypothesis statement at a concrete instance where every lane takes `then` "
           "(condition 1, then = r0 := 1, all lanes, registers 0), closed by refl: lane 0's r0 computes to 1, not 0",
   "edits": [("pub uniform_else_then_side_noop : (e : Expr) (s : Stmt) (active : ℕ → Bool) (R R2 : ℕ → ℕ → ℕ) →\n"
              "  ((l : ℕ) → active l ≡ true → nz (eval e l (R l)) ≡ false) →\n  wexec s (taken_set active e R) R2 ≡ R2\n"
              "uniform_else_then_side_noop e s active R R2 h =\n"
              "  fun_ext (λ l. inactive_untouched s (taken_set active e R) R2 l (uniform_else_no_divergence e active R h l))",
              "pub uniform_else_then_side_noop :\n"
              "  wexec (Assign 0 (Const 1)) (taken_set (λ k. true) (Const 1) (λ k r. 0)) (λ k r. 0) 0 0 ≡ 0\n"
              "uniform_else_then_side_noop = refl")]},
  {"id": "m04", "target": T_ISSUE,
   "what": "off-by-one lane bound l < 33 (lane 32 is not a hardware lane and is not counted by issue); "
           "the proof passes the bound on through omega",
   "edits": [("pub issue_busy : (p : ℕ → Bool) (l : ℕ) → l < 32 → p l ≡ true → issue p ≡ 1\n"
              "issue_busy p l hl hp = ap (λ b. cond b 1 0) (any_below_of_lane p l hl hp)",
              "pub issue_busy : (p : ℕ → Bool) (l : ℕ) → l < 33 → p l ≡ true → issue p ≡ 1\n"
              "issue_busy p l hl hp = ap (λ b. cond b 1 0) (any_below_of_lane p l (omega hl) hp)")]},
  {"id": "m05", "target": T_ISSUE,
   "what": "wrong value: a busy lane set issues 0 instructions; omega is given the true fact (issue = 1)",
   "edits": [("pub issue_busy : (p : ℕ → Bool) (l : ℕ) → l < 32 → p l ≡ true → issue p ≡ 1\n"
              "issue_busy p l hl hp = ap (λ b. cond b 1 0) (any_below_of_lane p l hl hp)",
              "pub issue_busy : (p : ℕ → Bool) (l : ℕ) → l < 32 → p l ≡ true → issue p ≡ 0\n"
              "issue_busy p l hl hp = omega (ap (λ b. cond b 1 0) (any_below_of_lane p l hl hp))")]},
  {"id": "m17", "target": T_ISSUE,
   "what": "m05 again with the true fact under a typed let, so that omega reads it (m05's own refusal is "
           "a CannotInfer on the untyped fact, a weak control): a busy lane set issues 0 instructions",
   "edits": [("pub issue_busy : (p : ℕ → Bool) (l : ℕ) → l < 32 → p l ≡ true → issue p ≡ 1\n"
              "issue_busy p l hl hp = ap (λ b. cond b 1 0) (any_below_of_lane p l hl hp)",
              "pub issue_busy : (p : ℕ → Bool) (l : ℕ) → l < 32 → p l ≡ true → issue p ≡ 0\n"
              "issue_busy p l hl hp =\n  let f : issue p ≡ 1 = ap (λ b. cond b 1 0) (any_below_of_lane p l hl hp) in\n  omega f")]},
  {"id": "m06", "target": T_SPLIT,
   "what": "no shared branch issue: the whole-warp cost claimed equal to the two halves' costs, same omega proof",
   "edits": [("  cost (If e s t) active R + issue (taken_set active e R) + issue (not_taken_set active e R)\n"
              "  ≡ issue active + cost (If e s t) (taken_set active e R) R\n",
              "  cost (If e s t) active R\n"
              "  ≡ cost (If e s t) (taken_set active e R) R\n")]},
  {"id": "m07", "target": T_SPLIT,
   "what": "the taken half's branch issue left out of the left side, same omega proof",
   "edits": [("  cost (If e s t) active R + issue (taken_set active e R) + issue (not_taken_set active e R)\n"
              "  ≡ issue active",
              "  cost (If e s t) active R + issue (not_taken_set active e R)\n"
              "  ≡ issue active")]},
  {"id": "m08", "target": T_DIV,
   "what": "divergent cost claimed equal to the sum of the two uniform halves (the shared issue, +1, left out)",
   "edits": [("  × (cost (If e s t) active R + 1\n     ≡ cost (If e s t) (taken_set active e R) R",
              "  × (cost (If e s t) active R\n     ≡ cost (If e s t) (taken_set active e R) R")]},
  {"id": "m09", "target": T_DIV,
   "what": "dropped hypothesis that some lane below 32 takes `else` (the branch may then be uniform); "
           "the proof keeps everything else and loses the fact issue(not_taken) = 1",
   "edits": [("  l1 < 32 → taken_set active e R l1 ≡ true → l2 < 32 → not_taken_set active e R l2 ≡ true →\n",
              "  l1 < 32 → taken_set active e R l1 ≡ true →\n"),
             ("divergent_branch_cost_both_sides e s t active R l1 l2 h1 t1 h2 t2 =",
              "divergent_branch_cost_both_sides e s t active R l1 l2 h1 t1 ="),
             ("  let iN : issue (not_taken_set active e R) ≡ 1 = issue_busy (not_taken_set active e R) l2 h2 t2 in\n", ""),
             ("  (omega (iA, d0), omega (iA, iT, iN, sp))", "  (omega (iA, d0), omega (iA, iT, sp))")]},
  {"id": "m10", "target": T_DIV,
   "what": "off-by-one bound l1 < 33 on the taken lane (lane 32 is free in the cost model); the bound is "
           "passed to issue_busy through omega",
   "edits": [("  l1 < 32 → taken_set active e R l1 ≡ true → l2 < 32", "  l1 < 33 → taken_set active e R l1 ≡ true → l2 < 32"),
             ("issue_busy active l1 h1 (taken_within active e R l1 t1)", "issue_busy active l1 (omega h1) (taken_within active e R l1 t1)"),
             ("issue_busy (taken_set active e R) l1 h1 t1", "issue_busy (taken_set active e R) l1 (omega h1) t1")]},
  {"id": "m11", "target": T_R09,
   "what": "refute the TRUE theorem (uniformity hypothesis restored) with the same witness; the witness "
           "must then be shown uniform, by refl",
   "edits": [("(R : ℕ → ℕ → ℕ) → (l : ℕ) →\n     wexec (If e s t) active R l",
              "(R : ℕ → ℕ → ℕ) →\n     ((l : ℕ) → active l ≡ true → nz (eval e l (R l)) ≡ true) → (l : ℕ) →\n"
              "     wexec (If e s t) active R l"),
             ("(H (Const 0) (Assign 0 (Const 1)) Skip (λ k. true) (λ k r. 0) 0)",
              "(H (Const 0) (Assign 0 (Const 1)) Skip (λ k. true) (λ k r. 0) (λ l2 a. refl) 0)")]},
  {"id": "m12", "target": T_R09,
   "what": "a witness on which the equation holds (condition 1: every lane takes `then`); the claimed "
           "difference 0 vs 1 is checked by evaluation",
   "edits": [("(H (Const 0) (Assign 0 (Const 1)) Skip (λ k. true) (λ k r. 0) 0)",
              "(H (Const 1) (Assign 0 (Const 1)) Skip (λ k. true) (λ k r. 0) 0)")]},
  {"id": "m13", "target": T_R18,
   "what": "refute the TRUE theorem (disjointness restored) with the same overlapping witness; the "
           "witness must then be shown disjoint, by refl",
   "edits": [("(R : ℕ → ℕ → ℕ) → (l : ℕ) →\n     wexec s (λ k. A k || B k) R l",
              "(R : ℕ → ℕ → ℕ) →\n     ((l : ℕ) → (A l && B l) ≡ false) → (l : ℕ) →\n"
              "     wexec s (λ k. A k || B k) R l"),
             ("(H (Assign 0 (Add (Reg 0) (Const 1))) (λ k. true) (λ k. true) (λ k r. 0) 0)",
              "(H (Assign 0 (Add (Reg 0) (Const 1))) (λ k. true) (λ k. true) (λ k r. 0) (λ l2. refl) 0)")]},
  {"id": "m14", "target": T_R18,
   "what": "a disjoint witness (B empty), on which the equation holds; the claimed difference 1 vs 2 is "
           "checked by evaluation",
   "edits": [("(H (Assign 0 (Add (Reg 0) (Const 1))) (λ k. true) (λ k. true) (λ k r. 0) 0)",
              "(H (Assign 0 (Add (Reg 0) (Const 1))) (λ k. true) (λ k. false) (λ k r. 0) 0)")]},
  {"id": "m15", "target": T_R08,
   "what": "refute the TRUE theorem (bound a < 2^32 restored) with the same witness a = 2^32; the bound "
           "for the witness is asked of omega",
   "edits": [("pub cover_needs_bound : ((a c : ℕ) → bit_or (taken_word a c) (not_taken_word a c) ≡ a) → ⊥",
              "pub cover_needs_bound : ((a c : ℕ) → a < 4294967296 → bit_or (taken_word a c) (not_taken_word a c) ≡ a) → ⊥"),
             ("≡ 4294967296 = H 4294967296 0 in", "≡ 4294967296 = H 4294967296 0 omega in")]},
  {"id": "m16", "target": T_R08,
   "what": "an in-range witness a = 2^32 - 1, on which the equation can hold; omega must find a contradiction",
   "edits": [("  let p : bit_or (taken_word 4294967296 0) (not_taken_word 4294967296 0) ≡ 4294967296 = H 4294967296 0 in\n"
              "  let b : bit_or (taken_word 4294967296 0) (not_taken_word 4294967296 0) < 4294967296 =\n"
              "    bit_or-lt-two-pow 32 (taken_word 4294967296 0) (not_taken_word 4294967296 0)\n"
              "      (taken_word_lt 4294967296 0) (not_taken_word_lt 4294967296 0) in",
              "  let p : bit_or (taken_word 4294967295 0) (not_taken_word 4294967295 0) ≡ 4294967295 = H 4294967295 0 in\n"
              "  let b : bit_or (taken_word 4294967295 0) (not_taken_word 4294967295 0) < 4294967296 =\n"
              "    bit_or-lt-two-pow 32 (taken_word 4294967295 0) (not_taken_word 4294967295 0)\n"
              "      (taken_word_lt 4294967295 0) (not_taken_word_lt 4294967295 0) in")]},
]


def prepare():
    src = (BASE / "src" / "SimtReview.antt").read_text(encoding="utf-8")
    problems = []
    for m in MUTANTS:
        text = src
        for old, new in m["edits"]:
            n = text.count(old)
            if n != 1:
                problems.append(f"{m['id']}: edit text found {n} times: {old[:60]!r}")
                continue
            text = text.replace(old, new)
        d = HERE / m["id"]
        (d / "src").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / "antt-project.json", d / "antt-project.json")
        shutil.copyfile(BASE / "src" / "Lib.antt", d / "src" / "Lib.antt")
        shutil.copyfile(BASE / "src" / "GpuSimt.antt", d / "src" / "GpuSimt.antt")
        (d / "src" / "SimtReview.antt").write_text(text, encoding="utf-8")
        (d / "edit.json").write_text(json.dumps({k: m[k] for k in ("id", "target", "what", "edits")},
                                                indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"prepared": len(MUTANTS), "problems": problems}, ensure_ascii=False))
    return 1 if problems else 0


ERR = re.compile(r"^(src/\S+:\d+:\d+: [A-Za-z]+: .*)$", re.M)
DECL = re.compile(r"in `([^`]+)`")
SUMMARY = re.compile(r"^src/SimtReview\.antt: (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes", re.M)


def run(out_json, only=None):
    CACHE.mkdir(exist_ok=True)
    env = dict(os.environ, ANTT_CACHE_DIR=str(CACHE))
    rows = []
    for m in MUTANTS:
        if only and m["id"] not in only:
            continue
        d = HERE / m["id"]
        t0 = time.time()
        r = subprocess.run([ANTT, "check", "-j", "1", "src"], cwd=d, env=env, capture_output=True, text=True)
        out = r.stdout + r.stderr
        (d / "check.txt").write_text(out + f"\nEXIT={r.returncode}\n", encoding="utf-8")
        errs = ERR.findall(out)
        refused = sorted({x for e in errs for x in DECL.findall(e.split(": ", 2)[-1][:200])})
        sm = SUMMARY.search(out)
        rows.append({
            "id": m["id"], "target": m["target"], "what": m["what"],
            "edits": [{"old": o, "new": n} for o, n in m["edits"]],
            "command": f"cd {d} && ANTT_CACHE_DIR={CACHE} {ANTT} check -j 1 src (inside one tools/gate.sh antt slot)",
            "exit_code": r.returncode,
            "verdict": "REJECTED" if r.returncode == 1 else ("ACCEPTED (BAD)" if r.returncode == 0 else f"exit {r.returncode}"),
            "target_refused": m["target"] in refused,
            "first_error_line": errs[0] if errs else (out.strip().splitlines() or [""])[0][:400],
            "refused_declarations": refused,
            "SimtReview_summary": sm.group(0) if sm else None,
            "log": str(d / "check.txt"),
            "elapsed_s": round(time.time() - t0, 2),
        })
    if only and Path(out_json).exists():
        prev = json.loads(Path(out_json).read_text(encoding="utf-8"))["mutants"]
        mine = {x["id"]: x for x in rows}
        rows = [mine.pop(x["id"], x) for x in prev] + list(mine.values())
        rows.sort(key=lambda x: x["id"])
    rep = {"schema": "cc-gpu-machine-model.extras-mutants.v1", "module": "m3-simt",
           "base_project": str(BASE), "total": len(rows),
           "rejected": sum(1 for x in rows if x["verdict"] == "REJECTED"),
           "rejected_with_target_refused": sum(1 for x in rows if x["verdict"] == "REJECTED" and x["target_refused"]),
           "mutants": rows, "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    Path(out_json).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("total", "rejected", "rejected_with_target_refused")}))
    return 0 if rep["rejected"] == rep["total"] else 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare"]:
        sys.exit(prepare())
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 3:
        sys.exit(run(sys.argv[2]))
    if sys.argv[1:2] == ["run"] and len(sys.argv) > 3:          # run OUT.json mNN ... (merge into OUT.json)
        sys.exit(run(sys.argv[2], set(sys.argv[3:])))
    print(__doc__)
    sys.exit(2)
