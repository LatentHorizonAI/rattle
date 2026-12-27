#!/usr/bin/env python3
"""Verifier's own wrong-body mutants of gpu_mm_simt (cc-opus55-gpu-mm-v3).
Each mutant: copy the crate files to verify/mutants/vNN/, apply one exact edit to simt.rt,
run tools/build_crate.py <copy> <copy>/run --upto theorem, record exit code and first error,
and find a concrete input where the mutant body's value differs from the model's value,
and check the proved library (runs/final) returns the model's value there.
usage: python3 my_mutants.py OUT.json [vNN ...]"""
import ctypes, json, re, shutil, subprocess, sys, time
from pathlib import Path
M = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m3-simt")
V = M / "verify"
BUILD = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/tools/build_crate.py")
FILES = ["crate.json", "SpecLib.antt", "GpuSimt.antt", "Lib.antt", "simt.rt"]
U = 0xFFFFFFFF

def demo(lane, x, parity_bit=1, sub_extra=0, guard_mask=7):
    # written from the README program text, not from the Rattle code
    lane &= U; x &= U
    r1 = (x + lane) & U if (lane & parity_bit) == 0 else x ^ 0x5A5A5A5A
    r2 = 0
    for _ in range(8):
        if not (r2 < (lane & guard_mask)):
            break
        if (r1 & 1) == 1:
            r1 = (r1 * 3 + 1) & U
        else:
            r1 = (r1 - r2 - sub_extra) & U
        r2 = (r2 + 1) & U
    return r1

TAKEN_FN = "    ensures exact { result ≡ taken_word active cnd }\n{\n    active & cnd\n}"
LOOP_FN = "    ensures exact { result ≡ loop_continue_word active cnd }\n{\n    active & cnd\n}"
MUT = [
 ("v01", "gpu_mm_simt_taken computes the union active | cnd",
  [(TAKEN_FN, TAKEN_FN.replace("    active & cnd\n", "    active | cnd\n"))],
  "gpu_mm_simt_taken", lambda a, c: a | c, lambda a, c: a & c),
 ("v02", "gpu_mm_simt_loop_continue computes the exiting lanes active & !cnd",
  [(LOOP_FN, LOOP_FN.replace("    active & cnd\n", "    active & !cnd\n"))],
  "gpu_mm_simt_loop_continue", lambda a, c: a & (~c & U), lambda a, c: a & c),
 ("v03", "gpu_mm_simt_any_active boundary off by one: mask > 1 (a mask with only lane 0 reported idle)",
  [("    if mask != 0 { 1 } else { 0 }\n", "    if mask > 1 { 1 } else { 0 }\n")],
  "gpu_mm_simt_any_active", lambda m: 1 if m > 1 else 0, lambda m: 1 if m != 0 else 0),
 ("v04", "gpu_mm_simt_taken drops lane 31 (active & cnd & 0x7FFFFFFF)",
  [(TAKEN_FN, TAKEN_FN.replace("    active & cnd\n", "    active & cnd & 2147483647\n"))],
  "gpu_mm_simt_taken", lambda a, c: a & c & 0x7FFFFFFF, lambda a, c: a & c),
 ("v05", "demo_body_impl wrap constant off by one: r1 - k - 1 on the else side",
  [("        (((r1 as u64) + 4294967296 - (k as u64)) % 4294967296) as u32\n",
    "        (((r1 as u64) + 4294967295 - (k as u64)) % 4294967296) as u32\n")],
  "gpu_mm_simt_demo", lambda l, x: demo(l, x, sub_extra=1), lambda l, x: demo(l, x)),
 ("v06", "gpu_mm_simt_not_taken forgets the active mask: !cnd (inactive lanes run the else side)",
  [("    active & !cnd\n", "    !cnd\n")],
  "gpu_mm_simt_not_taken", lambda a, c: ~c & U, lambda a, c: a & (~c & U)),
 ("v07", "demo_init_impl tests the wrong parity bit: lane & 2 == 0",
  [("    if lane & 1 == 0 {\n", "    if lane & 2 == 0 {\n")],
  "gpu_mm_simt_demo", lambda l, x: demo(l, x, parity_bit=2), lambda l, x: demo(l, x)),
 ("v08", "gpu_mm_simt_reconverge uses xor a ^ b (agrees with | only on disjoint inputs)",
  [("    a | b\n", "    a ^ b\n")],
  "gpu_mm_simt_reconverge", lambda a, b: a ^ b, lambda a, b: a | b),
 ("v09", "demo_step_impl trip count uses lane & 3 instead of lane & 7",
  [("    if k < (lane & 7) { demo_body_impl(r1, k) } else { r1 }\n",
    "    if k < (lane & 3) { demo_body_impl(r1, k) } else { r1 }\n")],
  "gpu_mm_simt_demo", lambda l, x: demo(l, x, guard_mask=3), lambda l, x: demo(l, x)),
]
PAIRS = [(a, c) for a in (0, 1, 2, 3, 0x80000000, 0xC0000000, U) for c in (0, 1, 2, 3, 0x80000000, 0xC0000000, U)]
SINGLES = [(m,) for m in (0, 1, 2, 3, 0x80000000, U)]
DEMO_IN = [(l, x) for l in range(32) for x in (0, 1, 2, 3, 4, 12345, 0x5A5A5A5B, U)]

def inputs_for(name):
    return SINGLES if name == "gpu_mm_simt_any_active" else (DEMO_IN if name == "gpu_mm_simt_demo" else PAIRS)

def first_error(text):
    for line in text.splitlines():
        if re.search(r"(error|Mismatch|does not follow|not prove|refused)", line, re.I) and "0 rejected" not in line:
            return line.strip()[:500]
    return ""

def main():
    out = Path(sys.argv[1]); only = set(sys.argv[2:])
    lib = ctypes.CDLL(str(M / "runs/final/gpu_mm_simt_proved.so"))
    res = []
    for mid, what, edits, export, mut, model in MUT:
        if only and mid not in only:
            continue
        d = V / "mutants" / mid
        n = 1
        while (d / f"run{n}").exists():
            n += 1
        d.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            shutil.copyfile(M / f, d / f)
        text = (d / "simt.rt").read_text()
        for old, new in edits:
            cnt = text.count(old)
            assert cnt == 1, (mid, cnt, old[:80])
            text = text.replace(old, new, 1)
        (d / "simt.rt").write_text(text)
        cmd = [sys.executable, str(BUILD), str(d), str(d / f"run{n}"), "--upto", "theorem"]
        t0 = time.time()
        for attempt in range(6):
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode != 75:
                break
            time.sleep(60)
        log = p.stdout + "\n" + p.stderr
        st = d / f"run{n}" / "theorem.stderr"
        if st.exists():
            log += "\n----theorem.stderr----\n" + st.read_text()
        (d / f"run{n}.log").write_text(log)
        f = getattr(lib, export)
        ins = inputs_for(export)
        f.argtypes = [ctypes.c_uint32] * len(ins[0]); f.restype = ctypes.c_uint32
        cx = None; lib_agrees = 0
        for args in ins:
            lv = f(*args)
            if lv == model(*args):
                lib_agrees += 1
            if cx is None and mut(*args) != model(*args):
                cx = {"input": list(args), "mutant_body_value": mut(*args), "model_value": model(*args), "proved_library_value": lv}
        r = {"id": mid, "what": what, "export": export, "edits": [{"old": o, "new": nw} for o, nw in edits],
             "command": " ".join(cmd), "exit_code": p.returncode,
             "verdict": "REJECTED" if p.returncode not in (0, 75) else ("ACCEPTED" if p.returncode == 0 else "GATE-TIMEOUT"),
             "first_error_line": first_error(log), "log": str(d / f"run{n}.log"),
             "counterexample": cx, "library_agrees_with_model_on_inputs": f"{lib_agrees}/{len(ins)}",
             "elapsed_s": round(time.time() - t0, 1)}
        res.append(r)
        print(mid, r["verdict"], p.returncode, r["first_error_line"][:200], "cx=", cx, flush=True)
        out.write_text(json.dumps({"total": len(res), "rejected": sum(1 for x in res if x["verdict"] == "REJECTED"), "mutants": res}, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
