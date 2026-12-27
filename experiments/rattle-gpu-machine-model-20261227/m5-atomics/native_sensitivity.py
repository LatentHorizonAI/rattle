#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Sensitivity check of test_native.py: it must pass a correct stand-in library and flag wrong ones.

Compiles small C libraries (cc -O2 -shared) that export the same ten gpu_mm_atomics_* symbols: one
correct, and several each with ONE subtle bug. Runs test_native.py --so on each (with fewer random cases)
and records mismatches per export. These C files are test scaffolding only; the deliverable library is
runs/final/gpu_mm_atomics_proved.so.   Run: python3 -I native_sensitivity.py
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "work", "sens")
BASE = r'''
#include <stdint.h>
uint32_t gpu_mm_atomics_add(uint32_t o, uint32_t v) { ADD }
uint32_t gpu_mm_atomics_min(uint32_t o, uint32_t v) { return v < o ? v : o; }
uint32_t gpu_mm_atomics_max(uint32_t o, uint32_t v) { MAX }
uint32_t gpu_mm_atomics_exch(uint32_t o, uint32_t v) { return v; }
uint32_t gpu_mm_atomics_cas(uint32_t o, uint32_t c, uint32_t n) { CAS }
uint32_t gpu_mm_atomics_inc(uint32_t o, uint32_t b) { INC }
uint32_t gpu_mm_atomics_dec(uint32_t o, uint32_t b) { DEC }
uint32_t gpu_mm_atomics_and(uint32_t o, uint32_t v) { return o & v; }
uint32_t gpu_mm_atomics_or(uint32_t o, uint32_t v) { return o | v; }
uint32_t gpu_mm_atomics_xor(uint32_t o, uint32_t v) { return o ^ v; }
'''
OK = {"ADD": "return o + v;", "MAX": "return o < v ? v : o;", "CAS": "return o == c ? n : o;",
      "INC": "return o >= b ? 0 : o + 1;", "DEC": "return (o == 0 || o > b) ? b : o - 1;"}
VARIANTS = [
    ("correct", {}, None),
    ("add_saturating", {"ADD": "uint32_t s = o + v; return s < o ? 0xFFFFFFFFu : s;"}, "add"),
    ("max_signed_compare", {"MAX": "return (int32_t)o < (int32_t)v ? v : o;"}, "max"),
    ("cas_low16_compare", {"CAS": "return (o & 0xFFFF) == (c & 0xFFFF) ? n : o;"}, "cas"),
    ("inc_strict_bound", {"INC": "return o > b ? 0 : o + 1;"}, "inc"),
    ("dec_bound_off_by_one", {"DEC": "return (o == 0 || o >= b) ? b : o - 1;"}, "dec"),
]


def main():
    os.makedirs(D, exist_ok=True)
    out = []
    for name, over, bad_export in VARIANTS:
        sub = dict(OK); sub.update(over)
        src = BASE
        for k, v in sub.items():
            src = src.replace(k, v)
        c = os.path.join(D, name + ".c"); so = os.path.join(D, name + ".so"); js = os.path.join(D, name + ".json")
        open(c, "w").write(src)
        subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, c], check=True)
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "test_native.py"), "--so", so,
                            "--random", "20000", "--out", js], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        r = json.load(open(js))
        per = {k: v["mismatches"] for k, v in r["exports"].items()}
        flagged = [k for k, v in per.items() if v]
        ok = (p.returncode == 0 and not flagged) if bad_export is None else (p.returncode == 1 and flagged == [bad_export])
        out.append({"variant": name, "c_source": os.path.relpath(c, HERE), "expected_flagged_export": bad_export,
                    "test_exit_code": p.returncode, "mismatches_per_export": per,
                    "schedule_mismatches": r["schedule_mismatches"], "flagged_exports": flagged,
                    "first_mismatch": r["first_mismatch"], "as_expected": ok})
        print(name, p.returncode, flagged, "OK" if ok else "UNEXPECTED", flush=True)
    rec = {"schema": "cc-gpu-machine-model.native_sensitivity.v1", "module": "m5-atomics",
           "note": "stand-in C libraries, not the proved library; shows test_native.py detects single subtle bugs",
           "random_cases_per_export": 20000, "variants": out, "all_as_expected": all(v["as_expected"] for v in out),
           "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(rec, open(os.path.join(HERE, "receipts", "native_test_sensitivity.json"), "w"), indent=1)
    return 0 if rec["all_as_expected"] else 1


if __name__ == "__main__":
    sys.exit(main())
