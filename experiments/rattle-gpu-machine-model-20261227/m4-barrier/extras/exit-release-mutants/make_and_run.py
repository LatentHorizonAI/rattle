# Negative controls for the review lemmas in extras/exit-release/src/ExitRelease.antt (module M4, 2026-12-27).
# Each mutant mNN is a full copy of the extras project in which ONE theorem STATEMENT is made false (its proof text
# is left as it was). `make` writes the copies and the refutation project; `run` checks every copy with the AnTT
# checker (sequentially, inside one gate slot) and writes receipts/v2/extras_mutants.json. Every mutant must be
# REJECTED. In addition, extras/exit-release-refutations proves in AnTT that each mutated statement is false
# (a concrete counterexample, closed by evaluation), so a rejection is not merely a proof that no longer fits.
# usage: python3 -I make_and_run.py make | run
import sys, os, re, json, shutil, hashlib, subprocess, time, pathlib
M = pathlib.Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier")
BASE = M / "extras/exit-release"
HERE = M / "extras/exit-release-mutants"
REFP = M / "extras/exit-release-refutations"
ANTT = "/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt"
CACHE = HERE / "cache-shared"

# (id, theorem, what the edit says, why it is false, old text, new text)
MUTANTS = [
 ("m01", "ep_release_iff", "drop the hypothesis 1 <= n",
  "n = 0: every participant has (vacuously) acted and been counted, but nothing ever arrives, so the generation stays g",
  "pub ep_release_iff : (n g : ℕ) (xc : Bool) (beh : ℕ → Behav) (s : List ℕ) → 1 ≤ n →\n",
  "pub ep_release_iff : (n g : ℕ) (xc : Bool) (beh : ℕ → Behav) (s : List ℕ) →\n"),
 ("m02", "ep_release_iff", "release from 'every participant acted', without 'and was counted'",
  "xc = false, n = 1, the participant exits and is scheduled: it acted but was not counted, no release (Theorem 6)",
  "  × (((u : ℕ) → u < n → ((ep_run n xc n beh s (ep_init g)).acted u && counted xc (beh u)) ≡ true) →\n        ((ep_run n xc n beh s (ep_init g)).bar.0 ≡ 0)",
  "  × (((u : ℕ) → u < n → ((ep_run n xc n beh s (ep_init g)).acted u) ≡ true) →\n        ((ep_run n xc n beh s (ep_init g)).bar.0 ≡ 0)"),
 ("m03", "ep_release_iff", "released state claims generation g + 2",
  "n = 1, the participant arrives: one release, generation g + 1, not g + 2",
  "((ep_run n xc n beh s (ep_init g)).bar.1 ≡ suc g))\nep_release_iff n g xc beh s n1 =",
  "((ep_run n xc n beh s (ep_init g)).bar.1 ≡ suc (suc g)))\nep_release_iff n g xc beh s n1 ="),
 ("m04", "ep_release_iff_sched", "release when all participants but the last are scheduled (suc u < n)",
  "n = 1, empty schedule: the condition is vacuous but the only participant never acts",
  "  × (((u : ℕ) → u < n → (occurs u s && counted xc (beh u)) ≡ true) →\n        waiter_released g",
  "  × (((u : ℕ) → suc u < n → (occurs u s && counted xc (beh u)) ≡ true) →\n        waiter_released g"),
 ("m05", "ep_release_iff_sched", "release when every participant is scheduled, without 'and counted'",
  "xc = false, n = 1, the scheduled participant exits: no release",
  "  × (((u : ℕ) → u < n → (occurs u s && counted xc (beh u)) ≡ true) →\n        waiter_released g",
  "  × (((u : ℕ) → u < n → (occurs u s) ≡ true) →\n        waiter_released g"),
 ("m06", "ep_all_arrive_releases", "drop the hypothesis that every participant is scheduled",
  "n = 1, empty schedule: nobody arrives",
  "    ((u : ℕ) → u < n → beh u ≡ Arrives) → ((u : ℕ) → u < n → occurs u s ≡ true) →\n",
  "    ((u : ℕ) → u < n → beh u ≡ Arrives) →\n"),
 ("m07", "ep_all_arrive_releases", "drop the hypothesis that every participant arrives (beh u = Arrives)",
  "xc = false, n = 1, the scheduled participant exits: no release",
  "    ((u : ℕ) → u < n → beh u ≡ Arrives) → ((u : ℕ) → u < n → occurs u s ≡ true) →\n",
  "    ((u : ℕ) → u < n → occurs u s ≡ true) →\n"),
 ("m08", "ep_exits_counted_releases", "state it for xc = false instead of xc = true",
  "n = 1, the scheduled participant exits and exits are not counted: no release (Theorem 6)",
  "    ((ep_run n true n beh s (ep_init g)).bar.0 ≡ 0) × ((ep_run n true n beh s (ep_init g)).bar.1 ≡ suc g)\n  × (waiter_released g (ep_run n true n beh s (ep_init g)).bar ≡ true)\nep_exits_counted_releases",
  "    ((ep_run n false n beh s (ep_init g)).bar.0 ≡ 0) × ((ep_run n false n beh s (ep_init g)).bar.1 ≡ suc g)\n  × (waiter_released g (ep_run n false n beh s (ep_init g)).bar ≡ true)\nep_exits_counted_releases"),
 ("m09", "ep_exits_counted_releases", "require only participants u with suc u < n to be scheduled",
  "n = 1, empty schedule: the condition is vacuous, nobody acts, no release",
  "pub ep_exits_counted_releases : (n g : ℕ) (beh : ℕ → Behav) (s : List ℕ) → 1 ≤ n →\n    ((u : ℕ) → u < n → occurs u s ≡ true) →\n",
  "pub ep_exits_counted_releases : (n g : ℕ) (beh : ℕ → Behav) (s : List ℕ) → 1 ≤ n →\n    ((u : ℕ) → suc u < n → occurs u s ≡ true) →\n"),
 ("m10", "exit_counting_decides", "claim that the barrier also releases with xc = false",
  "n = 1, the scheduled participant exits, exits not counted: no release",
  "    (waiter_released g (ep_run n false n beh s (ep_init g)).bar ≡ false)\n",
  "    (waiter_released g (ep_run n false n beh s (ep_init g)).bar ≡ true)\n"),
 ("m11", "exit_counting_decides", "drop the hypothesis that every participant is scheduled",
  "empty schedule: even with xc = true nobody acts, no release",
  "    ((u : ℕ) → u < n → occurs u s ≡ true) →\n    (waiter_released g (ep_run n false n beh s (ep_init g)).bar ≡ false)\n",
  "    (waiter_released g (ep_run n false n beh s (ep_init g)).bar ≡ false)\n"),
 ("m12", "ep_absent_participant_blocks", "drop t0 < n (let the absent thread be a non-participant)",
  "n = 1, t0 = 1 is not a participant and is absent; participant 0 arrives and the barrier releases",
  "pub ep_absent_participant_blocks : (n g t0 : ℕ) (xc : Bool) (beh : ℕ → Behav) (s : List ℕ) → t0 < n →\n",
  "pub ep_absent_participant_blocks : (n g t0 : ℕ) (xc : Bool) (beh : ℕ → Behav) (s : List ℕ) →\n"),
 ("m13", "ep_absent_participant_blocks", "claim the generation advances to g + 1",
  "empty schedule: nothing happens, the generation stays g",
  "    ((ep_run n xc n beh s (ep_init g)).bar.1 ≡ g) × (waiter_released g (ep_run n xc n beh s (ep_init g)).bar ≡ false)\nep_absent",
  "    ((ep_run n xc n beh s (ep_init g)).bar.1 ≡ suc g) × (waiter_released g (ep_run n xc n beh s (ep_init g)).bar ≡ false)\nep_absent"),
 ("m14", "c_release_iff_all_arrived", "drop the hypothesis 1 <= n",
  "n = 0: all threads have (vacuously) arrived, but no arrival ever happens, so the generation stays g0",
  "(g0 : ℕ) (s : List ℕ) →\n    1 ≤ n →\n    (((c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ suc g0) →",
  "(g0 : ℕ) (s : List ℕ) →\n    (((c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ suc g0) →"),
 ("m15", "c_release_iff_all_arrived", "release when all threads but the last have arrived (suc t < n)",
  "n = 1, empty schedule: the condition is vacuous, no arrival, no release",
  "  × (((t : ℕ) → t < n → (c_run n p1 p2 g0 s (c_init m0 r0 g0)).arrived t ≡ true) →\n        (c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ suc g0)",
  "  × (((t : ℕ) → suc t < n → (c_run n p1 p2 g0 s (c_init m0 r0 g0)).arrived t ≡ true) →\n        (c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ suc g0)"),
 ("m16", "c_release_iff_all_arrived", "claim the generation never changes (always g0)",
  "n = 1, empty phase programs, schedule [0]: thread 0 arrives at once and the barrier releases (g0 + 1)",
  "  × (((c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ g0) ⊎ ((c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ suc g0))\n",
  "  × ((c_run n p1 p2 g0 s (c_init m0 r0 g0)).bar.1 ≡ g0)\n"),
 ("m17", "c_fair_schedule_releases", "len (p1 t) events per thread suffice (<= instead of <)",
  "n = 1, empty phase-1 program, empty schedule: 0 <= 0 holds but the thread never arrives",
  "    1 ≤ n → ((t : ℕ) → t < n → len (p1 t) < occ t s) →\n",
  "    1 ≤ n → ((t : ℕ) → t < n → len (p1 t) ≤ occ t s) →\n"),
 ("m18", "c_fair_schedule_releases", "drop the hypothesis 1 <= n",
  "n = 0: the fairness condition is vacuous but no arrival happens, the generation stays g0",
  "    1 ≤ n → ((t : ℕ) → t < n → len (p1 t) < occ t s) →\n",
  "    ((t : ℕ) → t < n → len (p1 t) < occ t s) →\n"),
]

# hand-written refutations: each proves (mutated statement) -> ⊥ by a concrete counterexample
OCC0 = ("  let o0 : occurs 0 (0 ∷ []) ≡ true = refl in\n"
        "  let ho : (u : ℕ) → u < 1 → occurs u (0 ∷ []) ≡ true =\n"
        "        λ u l. let e : u ≡ 0 = omega l in ap (λ v. occurs v (0 ∷ [])) e ∙ o0 in\n")
REFUTE = {
 "m01": "  let q : 0 ≡ 1 = ((h 0 0 false (λ u. Arrives) []).1 (λ u l. absurd (omega l))).1 in\n  absurd (omega q)\n",
 "m02": ("  let a0 : (ep_run 1 false 1 (λ u. Exits) (0 ∷ []) (ep_init 0)).acted 0 ≡ true = refl in\n"
         "  let hall : (u : ℕ) → u < 1 → (ep_run 1 false 1 (λ u. Exits) (0 ∷ []) (ep_init 0)).acted u ≡ true =\n"
         "        λ u l. let e : u ≡ 0 = omega l in ap (λ v. (ep_run 1 false 1 (λ w. Exits) (0 ∷ []) (ep_init 0)).acted v) e ∙ a0 in\n"
         "  let q : 0 ≡ 1 = ((h 1 0 false (λ u. Exits) (0 ∷ []) omega).1 hall).1 in\n  absurd (omega q)\n"),
 "m03": ("  let a0 : ((ep_run 1 false 1 (λ u. Arrives) (0 ∷ []) (ep_init 0)).acted 0 && counted false Arrives) ≡ true = refl in\n"
         "  let hall : (u : ℕ) → u < 1 → ((ep_run 1 false 1 (λ u. Arrives) (0 ∷ []) (ep_init 0)).acted u && counted false Arrives) ≡ true =\n"
         "        λ u l. let e : u ≡ 0 = omega l in\n"
         "          ap (λ v. (ep_run 1 false 1 (λ w. Arrives) (0 ∷ []) (ep_init 0)).acted v && counted false Arrives) e ∙ a0 in\n"
         "  let q : 1 ≡ 2 = ((h 1 0 false (λ u. Arrives) (0 ∷ []) omega).1 hall).1 in\n  absurd (omega q)\n"),
 "m04": "  let q : false ≡ true = (h 1 0 false (λ u. Arrives) [] omega).1 (λ u l. absurd (omega l)) in\n  tf (sym q)\n",
 "m05": OCC0 + "  let q : false ≡ true = (h 1 0 false (λ u. Exits) (0 ∷ []) omega).1 ho in\n  tf (sym q)\n",
 "m06": "  let q : 0 ≡ 1 = (h 1 0 false (λ u. Arrives) [] omega (λ u l. refl)).1 in\n  absurd (omega q)\n",
 "m07": OCC0 + "  let q : 0 ≡ 1 = (h 1 0 false (λ u. Exits) (0 ∷ []) omega ho).1 in\n  absurd (omega q)\n",
 "m08": OCC0 + "  let q : 0 ≡ 1 = (h 1 0 (λ u. Exits) (0 ∷ []) omega ho).1 in\n  absurd (omega q)\n",
 "m09": "  let q : 0 ≡ 1 = (h 1 0 (λ u. Arrives) [] omega (λ u l. absurd (omega l))).1 in\n  absurd (omega q)\n",
 "m10": OCC0 + "  let q : false ≡ true = (h 1 0 0 (λ u. Exits) omega refl (0 ∷ []) ho).0 in\n  tf (sym q)\n",
 "m11": "  let q : false ≡ true = (h 1 0 0 (λ u. Exits) omega refl []).1 in\n  tf (sym q)\n",
 "m12": "  let q : 1 ≡ 0 = (h 1 0 1 false (λ u. Arrives) (0 ∷ []) refl).0 in\n  absurd (omega q)\n",
 "m13": "  let q : 0 ≡ 1 = (h 1 0 0 false (λ u. Arrives) [] omega refl).0 in\n  absurd (omega q)\n",
 "m14": "  let q : 0 ≡ 1 = (h 0 (λ t. []) (λ t. []) zero_mem zero_regs 0 []).1 (λ t l. absurd (omega l)) in\n  absurd (omega q)\n",
 "m15": "  let q : 0 ≡ 1 = (h 1 (λ t. []) (λ t. []) zero_mem zero_regs 0 [] omega).1 (λ t l. absurd (omega l)) in\n  absurd (omega q)\n",
 "m16": "  let q : 1 ≡ 0 = (h 1 (λ t. []) (λ t. []) zero_mem zero_regs 0 (0 ∷ []) omega).2 in\n  absurd (omega q)\n",
 "m17": ("  let q : 0 ≡ 1 = (h 1 (λ t. []) (λ t. []) zero_mem zero_regs 0 [] omega (λ t l. let z : 0 ≤ 0 = omega in z)).1 in\n"
         "  absurd (omega q)\n"),
 "m18": "  let q : 0 ≡ 1 = (h 0 (λ t. []) (λ t. []) zero_mem zero_regs 0 [] (λ t l. absurd (omega l))).1 in\n  absurd (omega q)\n",
}

REF_HEAD = """-- SPDX-License-Identifier: Apache-2.0
-- Refutations of the negative controls of extras/exit-release (module M4 review, 2026-12-27). GENERATED by
-- extras/exit-release-mutants/make_and_run.py: each Mnn below is the exact statement of mutant mNN (copied from
-- that mutant's ExitRelease.antt), and refute_mNN proves it false with a concrete counterexample.
from Prim.Native.Nat use ℕ, zero, suc, ◌+◌, ◌<◌, ◌≤◌
from std.Bool use Bool, cond, false, true, ◌&&◌, not
from std.List use List, [], ◌∷◌
from std.Logic use inl, inr, ◌⊎◌
from std.Path use ap, refl, sym, ◌∙◌, ◌≡◌
from gpumodel.GpuBarrier use waiter_released, Behav, Arrives, Exits, counted, ep_run, ep_init, tf, Op, c_run, c_init,
    len, zero_mem, zero_regs
from gpumodel.ExitRelease use occurs, occ
"""

def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

def statement(text, name):
    m = re.search(r"(?ms)^pub " + re.escape(name) + r" :(.*?)\n(?=" + re.escape(name) + r" )", text)
    assert m, name
    return m.group(1).strip()

def make():
    base = (BASE / "src/ExitRelease.antt").read_text()
    refs = [REF_HEAD]
    for mid, thm, what, why, old, new in MUTANTS:
        assert base.count(old) == 1, (mid, base.count(old))
        d = HERE / mid
        (d / "src").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / "antt-project.json", d / "antt-project.json")
        shutil.copyfile(BASE / "src/Lib.antt", d / "src/Lib.antt")
        shutil.copyfile(BASE / "src/GpuBarrier.antt", d / "src/GpuBarrier.antt")
        mtext = base.replace(old, new)
        (d / "src/ExitRelease.antt").write_text(mtext)
        st = statement(mtext, thm)
        refs.append(f"\n-- {mid}: {thm}: {what}. False because: {why}.\nabbrev pub M{mid[1:]} : Type 0\nM{mid[1:]} =\n    {st}\n\n"
                    f"pub refute_{mid} : M{mid[1:]} → ⊥\nrefute_{mid} h =\n{REFUTE[mid]}")
    (REFP / "src").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASE / "antt-project.json", REFP / "antt-project.json")
    shutil.copyfile(BASE / "src/GpuBarrier.antt", REFP / "src/GpuBarrier.antt")
    shutil.copyfile(BASE / "src/ExitRelease.antt", REFP / "src/ExitRelease.antt")
    (REFP / "src/Lib.antt").write_text("pub mod GpuBarrier\npub mod ExitRelease\npub mod Refutations\n")
    (REFP / "src/Refutations.antt").write_text("".join(refs))
    print("made", len(MUTANTS), "mutants; refutations", len(REFUTE))

def run():
    CACHE.mkdir(exist_ok=True)
    env = dict(os.environ, ANTT_CACHE_DIR=str(CACHE))
    res = []
    base_sha = sha(BASE / "src/ExitRelease.antt")
    for mid, thm, what, why, old, new in MUTANTS:
        d = HERE / mid
        t0 = time.time()
        p = subprocess.run([ANTT, "check", "-j", "1", "src"], cwd=d, env=env, capture_output=True, text=True)
        out = (p.stdout + "\n" + p.stderr).splitlines()
        err = next((l for l in out if "error" in l.lower() or "refused" in l.lower() or "not admitted" in l.lower()), out[0] if out else "")
        (d / "check.txt").write_text(p.stdout + "\n--- stderr ---\n" + p.stderr + f"\nRC={p.returncode}\n")
        res.append({"id": mid, "theorem": thm, "edit": what, "why_false": why, "old": old, "new": new,
                    "mutant_sha256": sha(d / "src/ExitRelease.antt"), "theory_copy_sha256": sha(d / "src/GpuBarrier.antt"),
                    "command": f"cd {d} && ANTT_CACHE_DIR={CACHE} {ANTT} check -j 1 src", "exit_code": p.returncode,
                    "elapsed_s": round(time.time() - t0, 1), "first_error_line": err[:400],
                    "log": str(d / "check.txt"), "refutation": f"refute_{mid} in extras/exit-release-refutations/src/Refutations.antt",
                    "verdict": "REJECTED" if p.returncode != 0 else "ACCEPTED (BAD)"})
        print(mid, p.returncode, err[:160], flush=True)
    rec = {"schema": "m4-barrier.extras_mutants.v1", "base": "extras/exit-release/src/ExitRelease.antt",
           "base_sha256": base_sha, "theory_sha256": sha(BASE / "src/GpuBarrier.antt"),
           "frozen_theory_sha256": sha(M / "GpuBarrier.antt"), "checker": ANTT, "cache": str(CACHE),
           "how": "each mutant checked sequentially inside one gate slot (tools/gate.sh antt python3 -I make_and_run.py run)",
           "total": len(res), "rejected": sum(r["exit_code"] != 0 for r in res),
           "all_rejected": all(r["exit_code"] != 0 for r in res), "mutants": res}
    (M / "receipts/v2/extras_mutants.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    print("total", rec["total"], "rejected", rec["rejected"])

if __name__ == "__main__":
    {"make": make, "run": run}[sys.argv[1]]()
