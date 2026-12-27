#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Adapted crate mutants m11a, m12a, m15a, m17a for module M3 (gpu_mm_simt).

The builder's crate mutants m11, m12, m15 and m17 (receipts/mutants.json) were refused at the
hand-written proof term in Lib.antt (a type mismatch), not by a tactic on the false equation.
Here each wrong body is the builder's exact edit of simt.rt, and Lib.antt is ADAPTED: the proof of
that export is rewritten as an honest best attempt for the wrong body, so that the step the
checker must refuse is the false equation itself (a false bit identity, an omega goal with a
counterexample, or a grind goal on the extra loop step). The other exports' proofs are unchanged.

usage: python3 -I run_crate_mutants.py prepare
       python3 -I run_crate_mutants.py run OUT.json     # build_crate.py --upto theorem per mutant
Each mutant folder holds crate.json, SpecLib.antt, GpuSimt.antt (byte copies of the frozen
files), the mutated simt.rt, the adapted Lib.antt, edit.json, and run1/ (the theorem stage).
Nothing is deleted.
"""
import ctypes, json, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = HERE.parent.parent
W = M.parent
BUILD = W / "tools" / "build_crate.py"
LIB_SO = M / "runs" / "final" / "gpu_mm_simt_proved.so"
U = 0xFFFFFFFF

IMPORT_OLD = "from std.Path use sym, ap, ◌∙◌\n"
SPEC_OLD = "    any_active_word, any_active_zero, any_active_nonzero, demo_iter, demo_exec_unrolled\n"

NT_OLD = ("pub gpu_mm_simt_not_taken-returns-clause-exact {𝓁} : gpu_mm_simt_not_taken-returns-clause-exact-goal {𝓁}\n"
          "gpu_mm_simt_not_taken-returns-clause-exact known =\n"
          "  sym (not_taken_word_hw known.args.active known.args.cnd known.ranges.active known.ranges.cnd)\n")
NT_NEW = ("-- adapted proof (mutant m11a): lane l of the body's word `active & cnd` must be lane l of the\n"
          "-- not-taken word; a Bool identity, proved case by case (each case by evaluation)\n"
          "not_taken_bit_attempt : (x y : Bool) → (x && y) ≡ (x && not y)\n"
          "not_taken_bit_attempt true true = refl\n"
          "not_taken_bit_attempt true false = refl\n"
          "not_taken_bit_attempt false true = refl\n"
          "not_taken_bit_attempt false false = refl\n\n"
          "pub gpu_mm_simt_not_taken-returns-clause-exact {𝓁} : gpu_mm_simt_not_taken-returns-clause-exact-goal {𝓁}\n"
          "gpu_mm_simt_not_taken-returns-clause-exact known =\n"
          "  word_eq_of_bits (bit_and known.args.active known.args.cnd) (not_taken_word known.args.active known.args.cnd)\n"
          "    (omega (bit_and-le_left known.args.active known.args.cnd, known.ranges.active))\n"
          "    (not_taken_word_lt known.args.active known.args.cnd)\n"
          "    (λ l hl. test_bit-bit_and known.args.active known.args.cnd l\n"
          "             ∙ not_taken_bit_attempt (test_bit known.args.active l) (test_bit known.args.cnd l)\n"
          "             ∙ sym (not_taken_word_bit known.args.active known.args.cnd l hl))\n")

RC_OLD = ("pub gpu_mm_simt_reconverge-returns-clause-exact {𝓁} : gpu_mm_simt_reconverge-returns-clause-exact-goal {𝓁}\n"
          "gpu_mm_simt_reconverge-returns-clause-exact known =\n"
          "  sym (reconverge_word_hw known.args.a known.args.b known.ranges.a known.ranges.b)\n")
RC_NEW = ("-- adapted proof (mutant m15a): lane l of the body's word `a & b` must be lane l of the\n"
          "-- reconverged word (the union); a Bool identity, proved case by case\n"
          "reconverge_bit_attempt : (x y : Bool) → (x && y) ≡ (x || y)\n"
          "reconverge_bit_attempt true true = refl\n"
          "reconverge_bit_attempt true false = refl\n"
          "reconverge_bit_attempt false true = refl\n"
          "reconverge_bit_attempt false false = refl\n\n"
          "pub gpu_mm_simt_reconverge-returns-clause-exact {𝓁} : gpu_mm_simt_reconverge-returns-clause-exact-goal {𝓁}\n"
          "gpu_mm_simt_reconverge-returns-clause-exact known =\n"
          "  word_eq_of_bits (bit_and known.args.a known.args.b) (reconverge_word known.args.a known.args.b)\n"
          "    (omega (bit_and-le_left known.args.a known.args.b, known.ranges.a))\n"
          "    (reconverge_word_lt known.args.a known.args.b)\n"
          "    (λ l hl. test_bit-bit_and known.args.a known.args.b l\n"
          "             ∙ reconverge_bit_attempt (test_bit known.args.a l) (test_bit known.args.b l)\n"
          "             ∙ sym (reconverge_word_bit known.args.a known.args.b l hl))\n")

AA_OLD = ("    [ inl way ↦ way.value-is ∙ sym (any_active_nonzero known.args.mask known.ranges.mask way.if-mask-ne0.is)\n"
          "    | inr way ↦ way.value-is ∙ sym (ap any_active_word way.if-mask-ne0.is ∙ any_active_zero) ]\n")
AA_NEW = ("    [ inl way ↦ omega (way.value-is, any_active_nonzero known.args.mask known.ranges.mask way.if-mask-ne0.is)\n"
          "    | inr way ↦ omega (way.value-is, ap any_active_word way.if-mask-ne0.is ∙ any_active_zero) ]\n")

DM_OLD1 = ("pub gpu_mm_simt_demo-returns-clause-exact {𝓁} : gpu_mm_simt_demo-returns-clause-exact-goal {𝓁}\n"
           "gpu_mm_simt_demo-returns-clause-exact known =\n"
           "  known.demo_step_impl-s8.ensures.exact ∙ ap (λ v. demo_iter known.args.lane v 7)\n")
DM_NEW1 = ("-- adapted proof (mutant m17a): the body's 8th step runs with counter 6, the model's with 7, so\n"
           "-- the chain needs step 6 to equal step 7 on the value after seven steps; grind is asked for\n"
           "-- it, with the bound (lane & 7) <= 7\n"
           "last_step_attempt : (lane V : ℕ) → demo_iter lane V 6 ≡ demo_iter lane V 7\n"
           "last_step_attempt lane V = grind (bit_and-le_right lane 7)\n\n"
           "pub gpu_mm_simt_demo-returns-clause-exact {𝓁} : gpu_mm_simt_demo-returns-clause-exact-goal {𝓁}\n"
           "gpu_mm_simt_demo-returns-clause-exact known =\n"
           "  known.demo_step_impl-s8.ensures.exact ∙ ap (λ v. demo_iter known.args.lane v 6)\n")
DM_OLD2 = ("   known.demo_init_impl-s0.ensures.exact)))))))\n"
           "  ∙ sym (demo_exec_unrolled known.args.lane known.args.x known.ranges.lane known.ranges.x)\n")
DM_NEW2 = ("   known.demo_init_impl-s0.ensures.exact)))))))\n"
           "  ∙ last_step_attempt known.args.lane _\n"
           "  ∙ sym (demo_exec_unrolled known.args.lane known.args.x known.ranges.lane known.ranges.x)\n")

BOOL_IMPORTS = ("from std.Path use refl, sym, ap, ◌∙◌, ◌≡◌\n"
                "from Prim.Native.Nat use bit_and\n"
                "from native.Bits use test_bit, test_bit-bit_and, bit_and-le_left\n"
                "from std.Bool use Bool, false, true, not, ◌&&◌, ◌||◌\n")


def u32(x):
    return x & U


def demo_iter_py(lane, r1, k):
    if k < (lane & 7):
        return ((r1 * 3) % 2**32 + 1) % 2**32 if (r1 & 1) == 1 else (r1 + 2**32 - k) % 2**32
    return r1


def demo_m17(lane, x):                      # the mutant body: s8 = demo_step_impl(lane, s7, 6)
    r = (x + lane) % 2**32 if (lane & 1) == 0 else x ^ 1515870810
    for k in (0, 1, 2, 3, 4, 5, 6, 6):
        r = demo_iter_py(lane, r, k)
    return r


MUTANTS = [
  {"id": "m11a", "builder_mutant": "m11", "export": "gpu_mm_simt_not_taken",
   "what": "gpu_mm_simt_not_taken body computes the taken lanes (active & cnd); Lib.antt proves the "
           "contract bit by bit (word_eq_of_bits), so the refused step is the per-lane identity "
           "(x && y) = (x && not y)",
   "rt": [("    active & !cnd\n", "    active & cnd\n")],
   "lib": [(IMPORT_OLD, BOOL_IMPORTS),
           (SPEC_OLD, SPEC_OLD.rstrip("\n") + ",\n    not_taken_word, not_taken_word_bit, not_taken_word_lt, word_eq_of_bits\n"),
           (NT_OLD, NT_NEW)],
   "inputs": [(1, 1), (0xFFFFFFFF, 0), (0xF0F0F0F0, 0xFF00FF00)],
   "body": lambda a, c: a & c, "nargs": 2},
  {"id": "m12a", "builder_mutant": "m12", "export": "gpu_mm_simt_any_active",
   "what": "gpu_mm_simt_any_active inverted (if mask != 0 { 0 } else { 1 }); Lib.antt hands omega each "
           "branch's value and the model's value (as verifier mutant v10 did), so omega refuses the "
           "false equation with a counterexample",
   "rt": [("    if mask != 0 { 1 } else { 0 }\n", "    if mask != 0 { 0 } else { 1 }\n")],
   "lib": [(AA_OLD, AA_NEW)],
   "inputs": [(0,), (1,), (0x80000000,)],
   "body": lambda m: 0 if m != 0 else 1, "nargs": 1},
  {"id": "m15a", "builder_mutant": "m15", "export": "gpu_mm_simt_reconverge",
   "what": "gpu_mm_simt_reconverge body intersects (a & b); Lib.antt proves the contract bit by bit, so "
           "the refused step is the per-lane identity (x && y) = (x || y)",
   "rt": [("    a | b\n", "    a & b\n")],
   "lib": [(IMPORT_OLD, BOOL_IMPORTS),
           (SPEC_OLD, SPEC_OLD.rstrip("\n") + ",\n    reconverge_word, reconverge_word_bit, reconverge_word_lt, word_eq_of_bits\n"),
           (RC_OLD, RC_NEW)],
   "inputs": [(0, 1), (1, 0), (0xF000F000, 0x00F000F0)],
   "body": lambda a, b: a & b, "nargs": 2},
  {"id": "m17a", "builder_mutant": "m17", "export": "gpu_mm_simt_demo",
   "what": "gpu_mm_simt_demo repeats loop step 6 as its last step; Lib.antt chains the step contracts as "
           "before and asks grind for the one remaining equation demo_iter lane V 6 = demo_iter lane V 7, "
           "which is false exactly when lane & 7 = 7",
   "rt": [("    let s8 = demo_step_impl(lane, s7, 7);\n", "    let s8 = demo_step_impl(lane, s7, 6);\n")],
   "lib": [(IMPORT_OLD, "from std.Path use sym, ap, ◌∙◌, ◌≡◌\nfrom Prim.Native.Nat use ℕ\nfrom native.Bits use bit_and-le_right\n"),
           (DM_OLD1, DM_NEW1), (DM_OLD2, DM_NEW2)],
   "inputs": [(7, 0), (15, 1), (31, 0x5A5A5A5A)],
   "body": demo_m17, "nargs": 2},
]


def edit(text, pairs, what):
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{what}: edit text found {n} times: {old[:70]!r}")
        text = text.replace(old, new)
    return text


def prepare():
    rt = (M / "simt.rt").read_text(encoding="utf-8")
    lib = (M / "Lib.antt").read_text(encoding="utf-8")
    for m in MUTANTS:
        d = HERE / m["id"]
        d.mkdir(exist_ok=True)
        for f in ("crate.json", "SpecLib.antt", "GpuSimt.antt"):
            shutil.copyfile(M / f, d / f)
        (d / "simt.rt").write_text(edit(rt, m["rt"], m["id"] + "/simt.rt"), encoding="utf-8")
        (d / "Lib.antt").write_text(edit(lib, m["lib"], m["id"] + "/Lib.antt"), encoding="utf-8")
        (d / "edit.json").write_text(json.dumps({"id": m["id"], "builder_mutant": m["builder_mutant"],
            "export": m["export"], "what": m["what"],
            "simt.rt": [{"old": o, "new": n} for o, n in m["rt"]],
            "Lib.antt": [{"old": o, "new": n} for o, n in m["lib"]]}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"prepared": [m["id"] for m in MUTANTS]}))
    return 0


ERRLINE = re.compile(r"^error: .*$", re.M)
SITE = re.compile(r"-->\s+(\S+?):(\d+):(\d+)")


def run(out_json):
    lib = ctypes.CDLL(str(LIB_SO))
    rows = []
    for m in MUTANTS:
        d = HERE / m["id"]
        out = d / "run1"
        t0 = time.time()
        if not (out / "build_receipt.json").exists():
            r = subprocess.run([sys.executable, str(BUILD), str(d), str(out), "--upto", "theorem"],
                               capture_output=True, text=True)
            (d / "run1.log").write_text(r.stdout + r.stderr + f"\nEXIT={r.returncode}\n", encoding="utf-8")
            rc = r.returncode
        else:                                   # built before (or by a parallel chain): wait until it is complete
            while not json.loads((out / "build_receipt.json").read_text()).get("steps"):
                time.sleep(10)
            rc = json.loads((out / "build_receipt.json").read_text())["steps"][-1]["returncode"]
        err = (out / "theorem.stderr").read_text(encoding="utf-8") if (out / "theorem.stderr").exists() else ""
        first = ERRLINE.search(err)
        sites = []
        for mm in SITE.finditer(err):
            path, line = mm.group(1), int(mm.group(2))
            src = Path(path).read_text(encoding="utf-8").splitlines() if Path(path).exists() else []
            decl = None
            for i in range(min(line, len(src)) - 1, -1, -1):
                mt = re.match(r"^(?:pub )?([^\s:]+) .*:", src[i]) if src[i] and not src[i].startswith((" ", "-", "\t")) else None
                if mt:
                    decl = mt.group(1)
                    break
            sites.append({"file": Path(path).name, "line": line, "text": src[line - 1].strip() if 0 < line <= len(src) else None,
                          "declaration": decl})
        f = getattr(lib, m["export"])
        f.argtypes = [ctypes.c_uint32] * m["nargs"]
        f.restype = ctypes.c_uint32
        cx = []
        for args in m["inputs"]:
            mv, pv = m["body"](*args) & U, f(*args)
            cx.append({"input": list(args), "mutant_body_value": mv, "proved_library_value": pv, "differs": mv != pv})
        rows.append({"id": m["id"], "builder_mutant": m["builder_mutant"], "export": m["export"], "what": m["what"],
                     "edits": json.loads((d / "edit.json").read_text(encoding="utf-8")),
                     "command": f"python3 {BUILD} {d} {out} --upto theorem",
                     "exit_code": rc, "verdict": "REJECTED" if rc == 1 else ("ACCEPTED (BAD)" if rc == 0 else f"exit {rc}"),
                     "first_error_line": first.group(0) if first else None,
                     "refusal_sites": sites, "stderr": str(out / "theorem.stderr"),
                     "counterexamples": cx, "elapsed_s": round(time.time() - t0, 1)})
        Path(out_json).write_text(json.dumps({"schema": "cc-gpu-machine-model.crate-mutants-adapted.v1",
            "module": "m3-simt", "library_for_model_values": str(LIB_SO), "mutants": rows,
            "total": len(rows), "rejected": sum(1 for x in rows if x["verdict"] == "REJECTED")},
            indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"total": len(rows), "rejected": sum(1 for x in rows if x["verdict"] == "REJECTED")}))
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare"]:
        sys.exit(prepare())
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 3:
        sys.exit(run(sys.argv[2]))
    print(__doc__)
    sys.exit(2)
