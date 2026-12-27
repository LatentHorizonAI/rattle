#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deliberately wrong variants of module M3 (gpu_mm_simt). Each is written to its own copy under
mutants/mNN/ and run through tools/antt_check.sh (theory mutants) or the crate's theorem stage
(tools/build_crate.py --upto theorem, crate mutants). Every one must be REJECTED, and the stated
theorem or export it targets must be among the refused declarations.
Where a wrong definition would otherwise first trip over a proof term that names the old
definition, the mutant also adapts that proof to the new definition (an honest best attempt), so
the refusal lands on the statement that became false.
usage: python3 mutants.py OUT.json [mNN ...]
       python3 mutants.py --reanalyze OUT.json   (recompute refusal locations from the kept logs)
"""
import json, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227")
CHECK = W / "tools" / "antt_check.sh"
BUILD = W / "tools" / "build_crate.py"
CRATE_FILES = ["crate.json", "SpecLib.antt", "GpuSimt.antt", "Lib.antt", "simt.rt"]

# (id, kind, file, [(old, new), ...], what it breaks, target declaration that must be refused)
MUTANTS = [
    ("m01", "theory", "GpuSimt.antt",
     [("wexec (If e s t) active R =\n  wexec t (not_taken_set active e R) (wexec s (taken_set active e R) R)",
       "wexec (If e s t) active R =\n  wexec t (taken_set active e R) (wexec s (taken_set active e R) R)")],
     "wrong split: the else side runs under the taken lanes", "simt_refines_threads"),
    ("m02", "theory", "GpuSimt.antt",
     [("wexec (Assign r e) active R = λ l. cond (active l) (upd (R l) r (eval e l (R l))) (R l)",
       "wexec (Assign r e) active R = λ l. upd (R l) r (eval e l (R l))")],
     "Assign writes inactive lanes too (the active mask is ignored)", "simt_refines_threads"),
    ("m03", "theory", "GpuSimt.antt",
     [("wexec (If e s t) active R =\n  wexec t (not_taken_set active e R) (wexec s (taken_set active e R) R)",
       "wexec (If e s t) active R =\n  wexec t (not_taken_set active e R) R")],
     "the then side's writes are lost: the else side starts from the pre-branch state", "simt_refines_threads"),
    ("m04", "theory", "GpuSimt.antt",
     [("exec (While f e s) lane regs = loop_thread f e (exec s lane) lane regs",
       "exec (While f e s) lane regs = loop_thread (suc f) e (exec s lane) lane regs")],
     "off-by-one fuel: a thread runs one more loop iteration than the warp", "simt_refines_threads"),
    ("m05", "theory", "GpuSimt.antt",
     [("eval (Sub a b) lane regs = w32 (eval a lane regs + (4294967296 - eval b lane regs))",
       "eval (Sub a b) lane regs = w32 (eval a lane regs + eval b lane regs)")],
     "wrong 32-bit Sub semantics (adds); the demo program's closed form must fail", "demo_body_r1_eq"),
    ("m06", "theory", "GpuSimt.antt",
     [("mask_of p = mask_bits 32 0 p", "mask_of p = mask_bits 31 0 p"),
      ("mask_of_lt p = mask_bits_lt 32 0 p", "mask_of_lt p = omega (mask_bits_lt 31 0 p)"),
      ("lane_bit_mask_of p l h = mask_bits_bit 32 0 p l ∙ grind", "lane_bit_mask_of p l h = mask_bits_bit 31 0 p l ∙ grind"),
      ("lane_bit_mask_of_high p l h = mask_bits_bit 32 0 p l ∙ grind", "lane_bit_mask_of_high p l h = mask_bits_bit 31 0 p l ∙ grind")],
     "off-by-one lane count: the mask word holds 31 lanes (proofs adapted to 31)", "lane_bit_mask_of"),
    ("m07", "theory", "GpuSimt.antt",
     [("not_taken_word active cnd = mask_of (λ l. lane_bit active l && not (lane_bit cnd l))",
       "not_taken_word active cnd = mask_of (λ l. lane_bit active l && lane_bit cnd l)"),
      ("not_taken_word_lt a c = mask_of_lt (λ l. lane_bit a l && not (lane_bit c l))",
       "not_taken_word_lt a c = mask_of_lt (λ l. lane_bit a l && lane_bit c l)"),
      ("not_taken_word_bit a c l h = lane_bit_mask_of (λ k. lane_bit a k && not (lane_bit c k)) l h",
       "not_taken_word_bit a c l h = lane_bit_mask_of (λ k. lane_bit a k && lane_bit c k) l h")],
     "the not-taken word drops the complement of the condition (proofs adapted)", "not_taken_word_bit"),
    ("m08", "theory", "GpuSimt.antt",
     [("pub taken_not_taken_cover : (a c : ℕ) → a < 4294967296 → bit_or (taken_word a c) (not_taken_word a c) ≡ a\ntaken_not_taken_cover a c ha =",
       "pub taken_not_taken_cover : (a c : ℕ) → bit_or (taken_word a c) (not_taken_word a c) ≡ a\ntaken_not_taken_cover a c ="),
      ("(taken_word_lt a c) (not_taken_word_lt a c)) ha\n", "(taken_word_lt a c) (not_taken_word_lt a c)) omega\n")],
     "dropped hypothesis a < 2^32 of the cover theorem (the bound is then attempted by omega)", "taken_not_taken_cover"),
    ("m09", "theory", "GpuSimt.antt",
     [("pub uniform_branch_then : (e : Expr) (s t : Stmt) (active : ℕ → Bool) (R : ℕ → ℕ → ℕ) →\n  ((l : ℕ) → active l ≡ true → nz (eval e l (R l)) ≡ true) →\n  (l : ℕ) → wexec (If e s t) active R l ≡ wexec s active R l\nuniform_branch_then e s t active R h l =",
       "pub uniform_branch_then : (e : Expr) (s t : Stmt) (active : ℕ → Bool) (R : ℕ → ℕ → ℕ) →\n  (l : ℕ) → wexec (If e s t) active R l ≡ wexec s active R l\nuniform_branch_then e s t active R l = let h : (l : ℕ) → active l ≡ true → nz (eval e l (R l)) ≡ true = λ l2 a2. refl in")],
     "dropped uniformity hypothesis of uniform_branch_then (attempted by refl)", "uniform_branch_then"),
    ("m10", "theory", "GpuSimt.antt",
     [("loop_warp (suc f) e body active R =\n  loop_warp f e body (taken_set active e R) (body (taken_set active e R) R)",
       "loop_warp (suc f) e body active R =\n  loop_warp f e body (taken_set active e R) (body active R)")],
     "the loop body runs under the whole active set, not the lanes whose condition holds", "loop_refines"),
    ("m11", "crate", "simt.rt", [("    active & !cnd\n", "    active & cnd\n")],
     "gpu_mm_simt_not_taken body computes the taken lanes", "gpu_mm_simt_not_taken"),
    ("m12", "crate", "simt.rt", [("    if mask != 0 { 1 } else { 0 }\n", "    if mask != 0 { 0 } else { 1 }\n")],
     "gpu_mm_simt_any_active inverted (idle reported active, active reported idle)", "gpu_mm_simt_any_active"),
    ("m13", "crate", "simt.rt",
     [("    if k < (lane & 7) { demo_body_impl(r1, k) } else { r1 }\n",
       "    if k <= (lane & 7) { demo_body_impl(r1, k) } else { r1 }\n")],
     "demo loop guard off by one (<= instead of <)", "demo_step_impl"),
    ("m14", "crate", "simt.rt",
     [("        ((((r1 as u64) * 3) % 4294967296 + 1) % 4294967296) as u32\n",
       "        ((((r1 as u64) * 3) % 4294967296 + 2) % 4294967296) as u32\n")],
     "demo loop body computes 3*r1 + 2", "demo_body_impl"),
    ("m15", "crate", "simt.rt", [("    a | b\n", "    a & b\n")],
     "gpu_mm_simt_reconverge body intersects instead of joining", "gpu_mm_simt_reconverge"),
    ("m16", "crate", "simt.rt", [("        x ^ 1515870810\n", "        x ^ 1515870811\n")],
     "demo first branch xors the wrong constant", "demo_init_impl"),
    ("m17", "crate", "simt.rt",
     [("    let s8 = demo_step_impl(lane, s7, 7);\n", "    let s8 = demo_step_impl(lane, s7, 6);\n")],
     "demo export repeats loop step 6 as its last step (an extra iteration when lane & 7 = 7)", "gpu_mm_simt_demo"),
    ("m18", "theory", "GpuSimt.antt",
     [("pub split_warp_independent : (s : Stmt) (A B : ℕ → Bool) (R : ℕ → ℕ → ℕ) →\n  ((l : ℕ) → (A l && B l) ≡ false) →\n  (l : ℕ) → wexec s (λ k. A k || B k) R l ≡ wexec s B (wexec s A R) l\nsplit_warp_independent s A B R h l =",
       "pub split_warp_independent : (s : Stmt) (A B : ℕ → Bool) (R : ℕ → ℕ → ℕ) →\n  (l : ℕ) → wexec s (λ k. A k || B k) R l ≡ wexec s B (wexec s A R) l\nsplit_warp_independent s A B R l = let h : (l : ℕ) → (A l && B l) ≡ false = λ l2. refl in")],
     "dropped disjointness of the two lane groups (a lane in both would run the statement twice; attempted by refl)",
     "split_warp_independent"),
]


M32 = 0xFFFFFFFF


def _word(lanes):
    w = 0
    for l in lanes:
        w |= 1 << l
    return w


def _lanes(m):
    return {l for l in range(32) if (m >> l) & 1}


def model_taken(a, c):
    return _word(_lanes(a) & _lanes(c))


def model_not_taken(a, c):
    return _word(_lanes(a) - _lanes(c))


def model_union(a, b):
    return _word(_lanes(a) | _lanes(b))


def model_any(m):
    return 1 if _lanes(m) else 0


def demo_variant(lane, x, guard_le=False, body_plus=1, xor_k=0x5A5A5A5A, ks=(0, 1, 2, 3, 4, 5, 6, 7)):
    """the oracle's straight-line form; with the defaults it is the program of the README"""
    lane &= M32
    x &= M32
    r1 = (x + lane) & M32 if (lane & 1) == 0 else x ^ xor_k
    for k in ks:
        if (k <= (lane & 7)) if guard_le else (k < (lane & 7)):
            r1 = (r1 * 3 + body_plus) & M32 if (r1 & 1) == 1 else (r1 - k) & M32
    return r1


def model_demo(lane, x):
    """the program text, run as a while loop with fuel 8"""
    lane &= M32
    x &= M32
    r1 = (x + lane) & M32 if (lane & 1) == 0 else x ^ 0x5A5A5A5A
    r2 = 0
    for _ in range(8):
        if not (r2 < (lane & 7)):
            break
        r1 = (r1 * 3 + 1) & M32 if (r1 & 1) == 1 else (r1 - r2) & M32
        r2 = (r2 + 1) & M32
    return r1


PAIRS = [(a, c) for a in (0, 1, 2, 3, 0x80000000, M32) for c in (0, 1, 2, 3, 0x80000000, M32)]
DEMO_IN = [(l, x) for l in range(32) for x in (0, 1, 2, 3, 0x5A5A5A5B, 12345, M32)]
WITNESS = {
    "m11": ("gpu_mm_simt_not_taken", lambda a, c: a & c, model_not_taken, PAIRS),
    "m12": ("gpu_mm_simt_any_active", lambda m: 0 if m != 0 else 1, model_any, [(0,), (1,), (M32,)]),
    "m13": ("gpu_mm_simt_demo", lambda l, x: demo_variant(l, x, guard_le=True), model_demo, DEMO_IN),
    "m14": ("gpu_mm_simt_demo", lambda l, x: demo_variant(l, x, body_plus=2), model_demo, DEMO_IN),
    "m15": ("gpu_mm_simt_reconverge", lambda a, b: a & b, model_union, PAIRS),
    "m16": ("gpu_mm_simt_demo", lambda l, x: demo_variant(l, x, xor_k=0x5A5A5A5B), model_demo, DEMO_IN),
    "m17": ("gpu_mm_simt_demo", lambda l, x: demo_variant(l, x, ks=(0, 1, 2, 3, 4, 5, 6, 6)), model_demo, DEMO_IN),
}


def witness(mid, lib_path):
    if mid not in WITNESS:
        return None
    import ctypes
    name, mutant, model, inputs = WITNESS[mid]
    lib = ctypes.CDLL(str(lib_path))
    f = getattr(lib, name)
    f.argtypes = [ctypes.c_uint32] * len(inputs[0])
    f.restype = ctypes.c_uint32
    for args in inputs:
        mv, rv = mutant(*args), model(*args)
        if mv != rv:
            return {"export": name, "input": list(args), "mutant_body_value": mv, "model_value": rv,
                    "proved_library_value": f(*args), "library": str(lib_path)}
    return {"export": name, "error": "no disagreeing input found in the search set"}


def first_error(text):
    for line in text.splitlines():
        if re.search(r"(error|TypeMismatch|does not follow|Mismatch|Scope|Parse|NotStructural)", line) \
                and "0 rejected" not in line:
            return line.strip()[:400]
    return ""


def refused(text):
    names = set(re.findall(r"in `([^`]+)`", text))
    names |= set(re.findall(r"error: `([^`]+)` has goals", text))
    for m in re.finditer(r"were not checked: ([^\n]+)", text):
        for part in m.group(1).split(","):
            names.add(part.strip().split(" ")[0])
    for m in re.finditer(r"rest on a refused definition[^:]*: ([^\n]+)", text):
        for part in m.group(1).split(","):
            names.add(part.strip().split(" ")[0])
    return sorted(n for n in names if n and n != "…")


def refusal_sites(log, mdir):
    """map each `--> FILE:LINE` of a crate refusal to the enclosing declaration of that file"""
    sites = []
    for m in re.finditer(r"--> (\S+?):(\d+):\d+", log):
        path, line = Path(m.group(1)), int(m.group(2))
        if not path.exists() or path.parent != mdir:
            continue
        lines = path.read_text().splitlines()
        name = None
        for i in range(min(line, len(lines)) - 1, -1, -1):
            hit = re.match(r"^(?:pub )?(?:extern \"C\" )?(?:pub extern \"C\" )?(?:fn )?([A-Za-z_][\w-]*)", lines[i])
            if path.suffix == ".antt":
                hit = re.match(r"^pub ([A-Za-z_][\w-]*) ", lines[i])
            else:
                hit = re.match(r"^(?:pub )?(?:extern \"C\" )?fn ([A-Za-z_]\w*)", lines[i]) or \
                      re.match(r"^pub extern \"C\" fn ([A-Za-z_]\w*)", lines[i])
            if hit:
                name = hit.group(1)
                break
        sites.append({"file": path.name, "line": line, "declaration": name})
    return sites


def reanalyze(out):
    summary = json.loads(out.read_text())
    for r in summary["mutants"]:
        if r.get("kind") != "crate" or "log" not in r:
            continue
        log = Path(r["log"]).read_text()
        sites = refusal_sites(log, Path(r["log"]).parent)
        r["refusal_sites"] = sites
        hit = r["target"] in log or any((s["declaration"] or "").startswith(r["target"]) for s in sites)
        r["target_refused"] = bool(hit)
        cx = r.get("counterexample") or {}
        r["counterexample_confirms"] = bool(cx) and "error" not in cx and \
            cx["mutant_body_value"] != cx["model_value"] and cx["proved_library_value"] == cx["model_value"]
    summary["rejected_with_target_refused"] = sum(1 for r in summary["mutants"]
                                                  if r.get("verdict") == "REJECTED" and r.get("target_refused"))
    summary["crate_mutants_with_confirming_counterexample"] = sum(1 for r in summary["mutants"]
                                                                  if r.get("counterexample_confirms"))
    summary["reanalyzed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    out.write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("total", "rejected", "rejected_with_target_refused",
                                               "crate_mutants_with_confirming_counterexample")}))
    return 0 if summary["rejected"] == summary["total"] else 1


def main():
    if sys.argv[1] == "--reanalyze":
        return reanalyze(Path(sys.argv[2]).resolve())
    out = Path(sys.argv[1]).resolve()
    only = set(sys.argv[2:])
    results = []
    for mid, kind, fname, edits, what, target in MUTANTS:
        if only and mid not in only:
            continue
        d = HERE / "mutants" / mid
        n = 1
        while (d / f"run{n}").exists() or (d / f"check{n}.log").exists():
            n += 1
        d.mkdir(parents=True, exist_ok=True)
        for f in CRATE_FILES:
            shutil.copyfile(HERE / f, d / f)
        text = (d / fname).read_text()
        bad_site = None
        for old, new in edits:
            c = text.count(old)
            if c != 1:
                bad_site = f"edit site found {c} times: {old[:60]!r}"
                break
            text = text.replace(old, new, 1)
        if bad_site:
            results.append({"id": mid, "kind": kind, "file": fname, "what": what, "verdict": "NOT-RUN", "error": bad_site})
            print(mid, "NOT-RUN", bad_site, flush=True)
            continue
        (d / fname).write_text(text)
        t0 = time.time()
        if kind == "theory":
            # one shared AnTT project (and cache) for all theory mutants keeps the folder small;
            # the cache is content-addressed, so a changed declaration is always checked again
            cmd = ["bash", str(CHECK), str(HERE / "mutants" / "antt-shared"), str(d / fname)]
        else:
            cmd = [sys.executable, str(BUILD), str(d), str(d / f"run{n}"), "--upto", "theorem"]
        for attempt in range(6):
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode != 75:
                break
            time.sleep(60)
        log = p.stdout + "\n" + p.stderr
        if kind == "crate":
            st = d / f"run{n}" / "theorem.stderr"
            if st.exists():
                log += "\n" + st.read_text()
        (d / f"check{n}.log").write_text(log)
        rejected = p.returncode not in (0, 75)
        names = refused(log)
        target_hit = target in names or (kind == "crate" and target in log)
        wit = witness(mid, HERE / "runs" / "final" / "gpu_mm_simt_proved.so") if kind == "crate" else None
        results.append({"id": mid, "kind": kind, "file": fname, "what": what, "target": target,
                        "edits": [{"old": o, "new": nw} for o, nw in edits],
                        "command": " ".join(cmd), "exit_code": p.returncode,
                        "verdict": "REJECTED" if rejected else ("GATE-TIMEOUT" if p.returncode == 75 else "ACCEPTED"),
                        "target_refused": target_hit,
                        "counterexample": wit,
                        "first_error_line": first_error(log), "refused_declarations": names,
                        "log": str(d / f"check{n}.log"), "elapsed_s": round(time.time() - t0, 2)})
        r = results[-1]
        print(mid, r["verdict"], p.returncode, "target_refused=%s" % r["target_refused"], r["first_error_line"][:150], flush=True)
    summary = {"total": len(results),
               "rejected": sum(1 for r in results if r.get("verdict") == "REJECTED"),
               "rejected_with_target_refused": sum(1 for r in results if r.get("verdict") == "REJECTED" and r.get("target_refused")),
               "mutants": results}
    out.write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("total", "rejected", "rejected_with_target_refused")}))
    reanalyze(out)
    return 0 if summary["rejected"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
