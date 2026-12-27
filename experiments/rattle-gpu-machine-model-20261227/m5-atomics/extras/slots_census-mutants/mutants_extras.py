#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deliberately wrong variants of the review lemmas in extras/slots_census (module m5-atomics).

  python3 -I mutants_extras.py --make    writes mNN/ (antt-project.json + src/ copied from ../slots_census, ONE exact edit)
  python3 -I mutants_extras.py --run     checks each mNN with `antt check -j 1 --no-cache src` and writes
                                         ../../receipts/v2/extras_mutants.json
  python3 -I mutants_extras.py --from-logs   re-reads the saved mNN/check.log files (no check is run) and rewrites the
                                         refused declarations of that receipt; the first extractor missed the
                                         "(in `name`)" form that TypeMismatch lines use
Run --run inside the suite's gate (one slot for the whole list):
  tools/gate.sh antt python3 -I extras/slots_census-mutants/mutants_extras.py --run
Every mutated statement is FALSE (field why_false gives a witness), so a sound checker has to refuse it;
--no-cache means nothing is read from or written to a cache, so no earlier verdict can be reused.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
M = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(M, "extras", "slots_census")
FILES = ["Lib.antt", "GpuAtomics.antt", "Slots.antt", "Census.antt"]
ANTT = "/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt"
OUT = os.path.join(M, "receipts", "v2", "extras_mutants.json")

MUTANTS = [
    # ---- Slots.antt
    ("m01", "Slots.antt", "lt_of_get_elem", "off-by-one conclusion",
     "get_elem? s k ≡ some t → k < length s\n", "get_elem? s k ≡ some t → suc k < length s\n",
     "s = [5], k = 0, t = 5: get_elem? s 0 = some 5 but 1 < 1 fails"),
    ("m02", "Slots.antt", "lt_of_get_elem", "hypothesis dropped (replaced by t ≡ t)",
     "(k t : ℕ) → get_elem? s k ≡ some t → k < length s\n", "(k t : ℕ) → t ≡ t → k < length s\n",
     "s = [], k = 0: 0 < 0 fails"),
    ("m03", "Slots.antt", "sum_take_suc", "off-by-one conclusion",
     "    → sum (map v (take (suc k) s)) ≡ sum (map v (take k s)) + v t\n",
     "    → sum (map v (take (suc k) s)) ≡ sum (map v (take k s)) + v t + 1\n",
     "s = [5], k = 0, t = 5, v = id: v 5 = 0 + v 5 + 1 fails"),
    ("m04", "Slots.antt", "sum_take_suc", "hypothesis dropped (replaced by t ≡ t)",
     "(k t : ℕ) → get_elem? s k ≡ some t\n    → sum", "(k t : ℕ) → t ≡ t\n    → sum",
     "s = [], k = 0, t = 0, v = 1: 0 = 0 + 1 fails"),
    ("m05", "Slots.antt", "sum_take_mono", "hypothesis reversed (k ≤ j)",
     "(j k : ℕ) → j ≤ k\n", "(j k : ℕ) → k ≤ j\n",
     "v = 1, s = [0], j = 1, k = 0: 1 ≤ 0 fails"),
    ("m06", "Slots.antt", "sum_take_mono", "strict conclusion",
     "    → sum (map v (take j s)) ≤ sum (map v (take k s))\n",
     "    → sum (map v (take j s)) < sum (map v (take k s))\n",
     "j = k = 0: 0 < 0 fails"),
    ("m07", "Slots.antt", "sum_take_le", "strict conclusion",
     "→ sum (map v (take k s)) ≤ sum (map v s)\n", "→ sum (map v (take k s)) < sum (map v s)\n",
     "s = [], k = 0: 0 < 0 fails"),
    ("m08", "Slots.antt", "sum_take_le", "conclusion reversed",
     "→ sum (map v (take k s)) ≤ sum (map v s)\n", "→ sum (map v s) ≤ sum (map v (take k s))\n",
     "v = 1, s = [0], k = 0: 1 ≤ 0 fails"),
    ("m09", "Slots.antt", "add_slots_disjoint", "bound hypothesis dropped (replaced by init ≡ init)",
     "    → init + sum (map v s) ≤ 4294967296\n    → j < k\n", "    → init ≡ init\n    → j < k\n",
     "v = wrap_v (2^31, 2^31, 1), init 0, s = [0,1,2], j = 0, k = 2, a = 0: slots [0, 2^31) and [0, 1) meet at 0"),
    ("m10", "Slots.antt", "add_slots_disjoint", "bound one past (≤ 2^32 + 1)",
     "    → init + sum (map v s) ≤ 4294967296\n    → j < k\n", "    → init + sum (map v s) ≤ 4294967297\n    → j < k\n",
     "the wrap_v witness has init + Σv = 2^32 + 1 and overlapping slots"),
    ("m11", "Slots.antt", "add_slots_disjoint", "j < k weakened to j ≤ k",
     "\n    → j < k\n", "\n    → j ≤ k\n",
     "j = k = 0, s = [0], v = 1, init 0: a = 0 lies in slot [0, 1) 'twice'"),
    ("m12", "Slots.antt", "add_slots_overlap_on_wrap", "wrong returned value (no wrap)",
     "≡ 0 ∷ 2147483648 ∷ 0 ∷ [])", "≡ 0 ∷ 2147483648 ∷ 1 ∷ [])",
     "the third atom.add returns (2^31 + 2^31) % 2^32 = 0, not 1"),
    ("m13", "Slots.antt", "add_slots_overlap_on_wrap", "wrong total (exactly at the bound)",
     "≡ 4294967297)", "≡ 4294967296)",
     "2^31 + 2^31 + 1 = 2^32 + 1"),
    ("m14", "Slots.antt", "add_slots_bound_needed", "the bound put back into the negated statement",
     "(j k tj tk rj rk : ℕ)\n        → j < k\n", "(j k tj tk rj rk : ℕ)\n        → init + sum (map v s) ≤ 4294967296\n        → j < k\n",
     "with the bound the inner statement is add_slots_disjoint, which holds, so its negation is false"),
    ("m15", "Slots.antt", "add_slots_bound_needed", "inner slot j made empty ([rj, rj))",
     "        → (a : ℕ) → ¬ ((rj ≤ a) × (a < rj + v tj) × (rk ≤ a) × (a < rk + v tk)))",
     "        → (a : ℕ) → ¬ ((rj ≤ a) × (a < rj) × (rk ≤ a) × (a < rk + v tk)))",
     "rj ≤ a < rj is impossible, so the inner statement holds and its negation is false"),
    # ---- Census.antt
    ("m16", "Census.antt", "list_eqb_refl", "definition: list_eqb [] [] = false",
     "list_eqb [] [] = true\n", "list_eqb [] [] = false\n",
     "a = []: list_eqb [] [] would be false"),
    ("m17", "Census.antt", "list_eqb_refl", "conclusion compares a with 0 ∷ a",
     "→ list_eqb a a ≡ true\n", "→ list_eqb a (0 ∷ a) ≡ true\n",
     "a = []: list_eqb [] [0] = false"),
    ("m18", "Census.antt", "list_eqb_sound", "definition: list_eqb (x ∷ xs) [] = true",
     "list_eqb (x ∷ xs) [] = false\n", "list_eqb (x ∷ xs) [] = true\n",
     "a = [0], b = []: list_eqb is true but [0] ≠ []"),
    ("m19", "Census.antt", "list_eqb_sound", "definition: || in place of &&",
     "list_eqb (x ∷ xs) (y ∷ ys) = eqb x y && list_eqb xs ys\n", "list_eqb (x ∷ xs) (y ∷ ys) = eqb x y || list_eqb xs ys\n",
     "a = [0, 1], b = [1, 1]: list_eqb is true but a ≠ b"),
    ("m20", "Census.antt", "occ_append", "off-by-one conclusion",
     "≡ occ l xs + occ l ys\n", "≡ occ l xs + occ l ys + 1\n",
     "xs = ys = []: 0 = 1 fails"),
    ("m21", "Census.antt", "occ_append", "second list not counted",
     "≡ occ l xs + occ l ys\n", "≡ occ l xs\n",
     "l = [], xs = [], ys = [[]]: 1 = 0 fails"),
    ("m22", "Census.antt", "occ_map_cons_nil", "wrong count",
     "→ occ [] (map (λ m. c ∷ m) S) ≡ 0\n", "→ occ [] (map (λ m. c ∷ m) S) ≡ 1\n",
     "S = []: 0 = 1 fails"),
    ("m23", "Census.antt", "occ_map_cons_nil", "the map dropped",
     "→ occ [] (map (λ m. c ∷ m) S) ≡ 0\n", "→ occ [] S ≡ 0\n",
     "S = [[]]: occ [] [[]] = 1"),
    ("m24", "Census.antt", "cond_and_step", "wrong else value",
     "    → cond (b1 && b2) 1 0 + A ≡ cond b1 (cond b2 1 0 + C) 0\n", "    → cond (b1 && b2) 1 0 + A ≡ cond b1 (cond b2 1 0 + C) 1\n",
     "b1 = false, A = 0: 0 = 1 fails"),
    ("m25", "Census.antt", "cond_and_step", "|| in place of &&",
     "    → cond (b1 && b2) 1 0 + A ≡", "    → cond (b1 || b2) 1 0 + A ≡",
     "b1 = false, b2 = true, A = 0: 1 = 0 fails"),
    ("m26", "Census.antt", "occ_map_cons_cons", "branches swapped",
     "≡ cond (eqb c x) (occ xs S) 0\n", "≡ cond (eqb c x) 0 (occ xs S)\n",
     "c = x = 0, xs = [], S = [[]]: 1 = 0 fails"),
    ("m27", "Census.antt", "occ_map_cons_cons", "head not removed",
     "≡ cond (eqb c x) (occ xs S) 0\n", "≡ cond (eqb c x) (occ (x ∷ xs) S) 0\n",
     "c = x = 0, xs = [], S = [[]]: occ [0] [[0]] = 1 but occ [0] [[]] = 0"),
    ("m28", "Census.antt", "eqb_suc", "only one side shifted",
     "pub eqb_suc : (a b : ℕ) → eqb (suc a) (suc b) ≡ eqb a b\n", "pub eqb_suc : (a b : ℕ) → eqb (suc a) b ≡ eqb a b\n",
     "a = b = 0: eqb 1 0 = false but eqb 0 0 = true"),
    ("m29", "Census.antt", "eqb_suc", "wrong right side",
     "pub eqb_suc : (a b : ℕ) → eqb (suc a) (suc b) ≡ eqb a b\n", "pub eqb_suc : (a b : ℕ) → eqb (suc a) (suc b) ≡ eqb a (suc b)\n",
     "a = b = 0: eqb 1 1 = true but eqb 0 1 = false"),
    ("m30", "Census.antt", "and_false", "|| in place of &&",
     "pub and_false : (b : Bool) → b && false ≡ false\n", "pub and_false : (b : Bool) → b || false ≡ false\n",
     "b = true: true || false = true"),
    ("m31", "Census.antt", "and_false", "wrong right side",
     "pub and_false : (b : Bool) → b && false ≡ false\n", "pub and_false : (b : Bool) → b && false ≡ b\n",
     "b = true: true && false = false ≠ true"),
    ("m32", "Census.antt", "seqs01_exactly_once", "every schedule claimed twice",
     "≡ cond (is01 n l) 1 0\n", "≡ cond (is01 n l) 2 0\n",
     "n = 0, l = []: occ [] [[]] = 1 ≠ 2"),
    ("m33", "Census.antt", "seqs01_exactly_once", "definition: is01 without the length test",
     "is01 n l = eqb (length l) n && all01 l\n", "is01 n l = all01 l\n",
     "n = 1, l = []: occ [] (seqs01 1) = 0 but cond (all01 []) 1 0 = 1"),
    ("m34", "Census.antt", "seqs01_exactly_once", "definition: all01 accepts 2 instead of 1",
     "all01 (x ∷ xs) = (eqb x 0 || eqb x 1) && all01 xs\n", "all01 (x ∷ xs) = (eqb x 0 || eqb x 2) && all01 xs\n",
     "n = 1, l = [1]: occ [1] (seqs01 1) = 1 but is01 1 [1] would be false"),
    ("m35", "GpuAtomics.antt", "seqs01_exactly_once", "theory copy: seqs01 lists the 0-branch twice, the 1-branch never",
     "seqs01 (suc n) = map (λ l. 0 ∷ l) (seqs01 n) ++ map (λ l. 1 ∷ l) (seqs01 n)\n",
     "seqs01 (suc n) = map (λ l. 0 ∷ l) (seqs01 n) ++ map (λ l. 0 ∷ l) (seqs01 n)\n",
     "n = 1, l = [0]: [0] occurs twice in the mutated seqs01 1 = [[0], [0]]"),
]

ERR = re.compile(r"^(src/[^:]+):(\d+):(\d+): (\w+): in `([^`]+)`")
LOC = re.compile(r"^(src/[^:]+):(\d+):(\d+): (\w+):")
TAIL = re.compile(r"\(in `([^`]+)`\)\s*$")
SKIP = {"DependsOnUnadmitted", "note", "warning"}


def parse(log):
    errors, deps, summ = [], [], {}
    for line in log.splitlines():
        m = LOC.match(line)
        if m and m.group(4) not in SKIP:
            a = ERR.match(line)
            b = TAIL.search(line)
            decl = a.group(5) if a else (b.group(1) if b else None)
            errors.append({"file": m.group(1), "line": int(m.group(2)), "kind": m.group(4), "declaration": decl})
        m = DEP.match(line)
        if m:
            deps.append(line[:300])
        m = SUMMARY.match(line)
        if m:
            summ[m.group(1)] = {"admitted": int(m.group(2)), "rejected": int(m.group(3)), "holes": int(m.group(4))}
    first = next((l for l in log.splitlines() if LOC.match(l) and LOC.match(l).group(4) not in SKIP), "")
    return errors, deps, summ, first


def from_logs():
    rec = json.load(open(OUT, encoding="utf-8"))
    for it in rec["mutants"]:
        log = open(os.path.join(HERE, it["id"], "check.log"), encoding="utf-8").read()
        m = re.search(r"\nexit=(\d+)\n?$", log)
        assert m and int(m.group(1)) == it["exit_code"], (it["id"], m and m.group(1), it["exit_code"])
        errors, deps, summ, first = parse(log)
        refused = sorted({e["declaration"] for e in errors if e["declaration"]})
        it["refused_declarations"] = refused
        it["target_refused"] = it["target_theorem"] in refused
        it["first_error"] = first[:600]
        it["errors"] = errors
        it["not_checked_dependents"] = deps
        it["per_file"] = summ
    rec["target_refused"] = sum(1 for i in rec["mutants"] if i["target_refused"])
    rec["reextracted_from_logs_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rec["reextraction_note"] = ("refused_declarations, target_refused, first_error and errors were re-read from the saved "
        "mNN/check.log files by mutants_extras.py --from-logs, because the first extractor (mutants_extras_v1.py) missed "
        "the '(in `name`)' form of TypeMismatch lines (m11, m28, m29). No check was re-run; exit codes are those of the run, "
        "and each matches the 'exit=N' line that the run wrote at the end of its log. The first extraction is kept in "
        "receipts/v2/extras_mutants_first_extract.json.")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
    for i in rec["mutants"]:
        print(i["id"], i["exit_code"], i["target_theorem"], i["target_refused"], i["refused_declarations"])
    print(json.dumps({k: rec[k] for k in ("total", "rejected", "target_refused")}))
DEP = re.compile(r"^(src/[^:]+):(\d+):(\d+): DependsOnUnadmitted: .*?depend on `([^`]+)`")
SUMMARY = re.compile(r"^(src/[^:]+): (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes")


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def make():
    for (mid, fname, thm, kind, old, new, why) in MUTANTS:
        d = os.path.join(HERE, mid)
        os.makedirs(os.path.join(d, "src"), exist_ok=True)
        shutil.copyfile(os.path.join(SRC, "antt-project.json"), os.path.join(d, "antt-project.json"))
        for f in FILES:
            shutil.copyfile(os.path.join(SRC, "src", f), os.path.join(d, "src", f))
        p = os.path.join(d, "src", fname)
        text = open(p, encoding="utf-8").read()
        n = text.count(old)
        if n != 1:
            sys.exit(f"{mid}: the text to replace occurs {n} times in {fname}")
        open(p, "w", encoding="utf-8").write(text.replace(old, new, 1))
    print(f"made {len(MUTANTS)} mutants")


def run():
    items = []
    t00 = time.time()
    for (mid, fname, thm, kind, old, new, why) in MUTANTS:
        d = os.path.join(HERE, mid)
        cmd = [ANTT, "check", "-j", "1", "--no-cache", "src"]
        t0 = time.time()
        r = subprocess.run(cmd, cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = r.stdout.decode("utf-8", "replace")
        open(os.path.join(d, "check.log"), "w", encoding="utf-8").write(log + f"\nexit={r.returncode}\n")
        errors, deps, summ, first = parse(log)   # mutants_extras_v1.py parsed inline and missed "(in `name`)"
        refused = sorted({e["declaration"] for e in errors if e["declaration"]})
        items.append({
            "id": mid, "file": "src/" + fname, "target_theorem": thm, "kind": kind,
            "edit": {"old": old, "new": new}, "why_false": why,
            "command": "cd extras/slots_census-mutants/" + mid + " && antt check -j 1 --no-cache src",
            "exit_code": r.returncode, "rejected": r.returncode == 1,
            "target_refused": thm in refused,
            "refused_declarations": refused, "first_error": first[:600],
            "not_checked_dependents": deps, "per_file": summ,
            "mutated_file_sha256": sha256(os.path.join(d, "src", fname)),
            "elapsed_s": round(time.time() - t0, 2),
        })
        print(mid, "exit", r.returncode, "refused", refused, flush=True)
    rec = {
        "schema": "cc-gpu-machine-model.extras_mutants.v1", "module": "m5-atomics",
        "project": "extras/slots_census", "antt": ANTT,
        "base_sha256": {f: sha256(os.path.join(SRC, "src", f)) for f in FILES},
        "total": len(items), "rejected": sum(1 for i in items if i["rejected"]),
        "target_refused": sum(1 for i in items if i["target_refused"]),
        "mutants": items, "elapsed_s": round(time.time() - t00, 1),
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: rec[k] for k in ("total", "rejected", "target_refused", "elapsed_s")}))
    return 0 if rec["rejected"] == rec["total"] else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--make", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--from-logs", action="store_true")
    a = ap.parse_args()
    if a.from_logs:
        from_logs()
    if a.make:
        make()
    if a.run:
        sys.exit(run())
