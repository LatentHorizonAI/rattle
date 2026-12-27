#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Negative controls for module M4 (gpu_mm_barrier).

Each mutant is a copy of the crate in mutants/mNN/ with exactly one deliberate error. Theory mutants
are checked standalone with tools/antt_check.sh; code/contract mutants run the crate's theorem stage
with tools/build_crate.py --upto theorem. Every mutant must be REJECTED (non-zero exit that is not the
gate's 75 = "never ran"). Results: receipts/mutants.json. Nothing is deleted; reruns use new run dirs.
"""
import hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227")
ANTT_CHECK = W / "tools" / "antt_check.sh"
BUILD = W / "tools" / "build_crate.py"
FILES = ["crate.json", "SpecLib.antt", "Lib.antt", "GpuBarrier.antt", "barrier.rt"]

T = "GpuBarrier.antt"
R = "barrier.rt"
MUTANTS = [
  # id, kind, file, what it breaks, old, new, expected count of `old`
  ("m01", "theory", T, "arrive releases one arrival early (off-by-one in the release test); breaks barrier_counts",
   "arrive e s = cond (ltb (suc s.0) e) (suc s.0, s.1) (0, suc s.1)",
   "arrive e s = cond (ltb (suc (suc s.0)) e) (suc s.0, s.1) (0, suc s.1)", 1),
  ("m02", "theory", T, "release resets the count but keeps the generation; breaks barrier_counts / release_frees_waiters",
   "arrive e s = cond (ltb (suc s.0) e) (suc s.0, s.1) (0, suc s.1)",
   "arrive e s = cond (ltb (suc s.0) e) (suc s.0, s.1) (0, s.1)", 1),
  ("m03", "theory", T, "RaceFree ignores read/write conflicts (only write/write); the weakened Theorem 3 is false (race_witness)",
   "RaceFree n prog = (t u a : ℕ) → t < n → u < n → writes (prog t) a ≡ true → touches (prog u) a ≡ true → t ≡ u",
   "RaceFree n prog = (t u a : ℕ) → t < n → u < n → writes (prog t) a ≡ true → writes (prog u) a ≡ true → t ≡ u", 1),
  ("m04", "theory", T, "dropped hypothesis: drf_schedule_independence with RaceFree replaced by a trivial premise",
   "    RaceFree n prog → (s1 s2 : List ℕ) → Complete n prog s1 → Complete n prog s2 →",
   "    (n ≡ n) → (s1 s2 : List ℕ) → Complete n prog s1 → Complete n prog s2 →", 1),
  ("m05", "theory", T, "off-by-one participant bound: thread n also runs (step tests t < n + 1)",
   "step n prog t σ = cond (ltb t n) (exec_next t σ (op_at (prog t) (σ.pc t))) σ",
   "step n prog t σ = cond (ltb t (suc n)) (exec_next t σ (op_at (prog t) (σ.pc t))) σ", 1),
  ("m06", "theory", T, "deadlock theorem stated with exited threads counted as arrived (xc = true); false by exit_counting_matters",
   "    ((ep_run n false e beh s (ep_init g)).bar.1 ≡ g)\n  × ((ep_run n false e beh s (ep_init g)).bar.0 < n)\n  × (waiter_released g (ep_run n false e beh s (ep_init g)).bar ≡ false)",
   "    ((ep_run n true e beh s (ep_init g)).bar.1 ≡ g)\n  × ((ep_run n true e beh s (ep_init g)).bar.0 < n)\n  × (waiter_released g (ep_run n true e beh s (ep_init g)).bar ≡ false)", 1),
  ("m07", "theory", T, "no-early-release bound off by one (claims E + 1 arrivals are needed)",
   "pub sync_waits_for_all : (e a g k : ℕ) → waiter_released g (arrive_n e k (a, g)) ≡ true → e ≤ a + k",
   "pub sync_waits_for_all : (e a g k : ℕ) → waiter_released g (arrive_n e k (a, g)) ≡ true → suc e ≤ a + k", 1),
  ("m08", "theory", T, "race witness claims the two schedules agree on thread 1's register",
   "  × ((run 2 racy_prog sched_b (init zero_mem zero_regs)).regs 1 0 ≡ 0)",
   "  × ((run 2 racy_prog sched_b (init zero_mem zero_regs)).regs 1 0 ≡ 1)", 1),
  ("m09", "theory", T, "pair_race checker misses the case where thread 1 stores; breaks pair_race_complete",
   "pair_race k0 a0 k1 a1 = eqb a0 a1 && ((eqb k0 1 && ltb k1 2) || (eqb k1 1 && ltb k0 2))",
   "pair_race k0 a0 k1 a1 = eqb a0 a1 && (eqb k0 1 && ltb k1 2)", 1),
  ("m10", "theory", T, "a named-barrier arrival also advances every other barrier id; breaks named_other",
   "bar_arrive id e bs j = cond (eqb j id) (arrive e (bs id)) (bs j)",
   "bar_arrive id e bs j = cond (eqb j id) (arrive e (bs id)) (arrive e (bs j))", 1),
  ("m18", "theory", T, "barrier machine without waiting: an arrived thread starts phase 2 before the release",
   "    (cond (ltb g0 c.bar.1) (with2 c (exec_next t (view2 c) (op_at (p2 t) (c.pc2 t)))) c)\n    (c_arrive n t c)",
   "    (with2 c (exec_next t (view2 c) (op_at (p2 t) (c.pc2 t))))\n    (c_arrive n t c)", 1),
  ("m19", "theory", T, "race-freedom checker ignores loads (only store/store conflicts); breaks race_free_b_sound",
   "st_ok (St a e) ul = not (touches ul a)",
   "st_ok (St a e) ul = not (writes ul a)", 1),
  ("m20", "theory", T, "dropped hypothesis n <= E in the deadlock theorem (a smaller expected count can release)",
   "pub divergent_barrier_deadlock : (n e g t0 : ℕ) (beh : ℕ → Behav) → n ≤ e → t0 < n → beh t0 ≡ Exits → (s : List ℕ) →",
   "pub divergent_barrier_deadlock : (n e g t0 : ℕ) (beh : ℕ → Behav) → (e ≡ e) → t0 < n → beh t0 ≡ Exits → (s : List ℕ) →", 1),
  ("m21", "theory", T, "barrier separation claimed with exited threads counted as arrived (xc = true); false",
   "    waiter_released g (ep_run n false n beh s (ep_init g)).bar ≡ true →\n    (u : ℕ) → u < n → ((ep_run n false n beh s (ep_init g)).acted u ≡ true) × (beh u ≡ Arrives)",
   "    waiter_released g (ep_run n true n beh s (ep_init g)).bar ≡ true →\n    (u : ℕ) → u < n → ((ep_run n true n beh s (ep_init g)).acted u ≡ true) × (beh u ≡ Arrives)", 1),
  ("m22", "theory", T, "barrier machine releases after the first arrival (expected count 1 instead of n)",
   "c_arrive n t c = record { mem = c.mem; regs = c.regs; pc1 = c.pc1; pc2 = c.pc2; arrived = updb c.arrived t; bar = arrive n c.bar }",
   "c_arrive n t c = record { mem = c.mem; regs = c.regs; pc1 = c.pc1; pc2 = c.pc2; arrived = updb c.arrived t; bar = arrive 1 c.bar }", 1),
  ("m23", "theory", T, "progress claimed without n >= 1 (with no thread the barrier never releases); false for n = 0",
   "pub barrier_progress : (n : ℕ) (p1 p2 : ℕ → List Op) (m0 : ℕ → ℕ) (r0 : ℕ → ℕ → ℕ) (g0 : ℕ) → 1 ≤ n →",
   "pub barrier_progress : (n : ℕ) (p1 p2 : ℕ → List Op) (m0 : ℕ → ℕ) (r0 : ℕ → ℕ → ℕ) (g0 : ℕ) → (n ≡ n) →", 1),
  ("m11", "code", R, "gpu_mm_barrier_arrive keeps the generation when the barrier releases",
   "(((generation as u64) + 1) % 4294967296) * 4294967296",
   "((generation as u64) % 4294967296) * 4294967296", 1),
  ("m12", "code", R, "gpu_mm_barrier_released off by one (tests arrived < expected)",
   "if (arrived_before as u64) + 1 < (expected as u64) { 0 } else { 1 }",
   "if (arrived_before as u64) < (expected as u64) { 0 } else { 1 }", 1),
  ("m13", "code", R, "gpu_mm_barrier_valid_count accepts multiples of 16",
   "if b % 32 != 0 { return 0; }",
   "if b % 16 != 0 { return 0; }", 1),
  ("m14", "code", R, "gpu_mm_barrier_valid_count rounds the CTA size up one warp too far",
   "let rounded: u64 = (((cta_size as u64) + 31) / 32) * 32;",
   "let rounded: u64 = (((cta_size as u64) + 32) / 32) * 32;", 1),
  ("m15", "code", R, "gpu_mm_barrier_valid_id bound off by one (17 barriers)",
   "if id < 16 { 1 } else { 0 }",
   "if id < 17 { 1 } else { 0 }", 1),
  ("m16", "code", R, "gpu_mm_barrier_blocks makes bar.arrive wait",
   "if kind != 0 { return 0; }",
   "if kind != 0 { return 1; }", 1),
  ("m17", "code", R, "gpu_mm_barrier_pair_race forgets the Ld-vs-St direction",
   "    if k1 == 1 && k0 < 2 { return 1; }\n",
   "", 1),
]

ERR = re.compile(r"^src/Lib\.antt:\d+:\d+: (?!warning|note)")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(cmd):
    t0 = time.monotonic()
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr, round(time.monotonic() - t0, 2)


def main():
    only = set(sys.argv[1:])
    results = []
    for mid, kind, fname, what, old, new, count in MUTANTS:
        if only and mid not in only:
            continue
        d = HERE / "mutants" / mid
        d.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            shutil.copyfile(HERE / f, d / f)
        text = (d / fname).read_text()
        n = text.count(old)
        if n != count:
            results.append({"id": mid, "error": f"edit anchor found {n} times, expected {count}"})
            continue
        (d / fname).write_text(text.replace(old, new))
        rec = {"id": mid, "kind": kind, "file": fname, "breaks": what, "old": old, "new": new,
               "mutated_sha256": sha(d / fname), "original_sha256": sha(HERE / fname)}
        for attempt in range(1, 6):
            if kind == "theory":
                cmd = [str(ANTT_CHECK), str(d / ("antt" + os.environ.get("MUT_TAG", "_r2"))), str(d / fname)]
            else:
                rd = d / f"run_a{attempt}"
                k = attempt
                while rd.exists():
                    k += 1
                    rd = d / f"run_a{k}"
                cmd = ["python3", str(BUILD), str(d), str(rd), "--upto", "theorem"]
            rc, so, se, el = run(cmd)
            if rc != 75:
                break
            time.sleep(60)
        rec.update({"command": " ".join(cmd), "exit_code": rc, "elapsed_s": el, "attempts": attempt})
        first = None
        if kind == "theory":
            for line in (so + "\n" + se).splitlines():
                if ERR.match(line):
                    first = line.strip(); break
        else:
            st = Path(cmd[3]) / "theorem.stderr"
            if st.exists():
                for line in st.read_text().splitlines():
                    if line.startswith("error"):
                        first = line.strip(); break
            if first is None:
                first = (so + se).strip().splitlines()[-1] if (so + se).strip() else None
        rec["first_error_line"] = first
        rec["verdict"] = "REJECTED" if (rc != 0 and rc != 75) else ("GATE_NEVER_OPENED" if rc == 75 else "ACCEPTED")
        (d / "result.json").write_text(json.dumps(rec, indent=2) + "\n")
        print(mid, rec["verdict"], rc, first, flush=True)
        results.append(rec)
    out = {"schema": "cc-gpu-machine-model.mutants.v1", "module": "m4-barrier",
           "total": len(results), "rejected": sum(1 for r in results if r.get("verdict") == "REJECTED"),
           "all_rejected": all(r.get("verdict") == "REJECTED" for r in results) and len(results) > 0,
           "original_theory_sha256": sha(HERE / T), "original_rt_sha256": sha(HERE / R),
           "generated_at_unix": time.time(), "mutants": results}
    target = HERE / "receipts" / ("mutants.json" if not only else "mutants_partial.json")
    target.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: out[k] for k in ("total", "rejected", "all_rejected")}))
    return 0 if out["all_rejected"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
