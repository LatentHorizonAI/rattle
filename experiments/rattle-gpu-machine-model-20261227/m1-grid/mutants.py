#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mutation receipts for module M1 (gpu_mm_grid): deliberately wrong variants must be REJECTED.

usage: python3 -I mutants.py [--suffix S]      (writes mutants/mNN[S]/ and receipts/mutants.json)

Each mutant is one textual edit of one crate file (the theory GpuGrid.antt or the oracle
gpu_mm_grid.rt). The whole crate is copied to its own new folder mutants/mNN/, the edit is
applied there (the original text must occur exactly once), and the copy is checked:
  * theory mutants: tools/antt_check.sh mutants/antt-shared mutants/mNN/GpuGrid.antt
  * oracle mutants: tools/build_crate.py mutants/mNN mutants/mNN/run --upto theorem
A mutant counts as REJECTED iff the check exits non-zero; the first error line is recorded.
Nothing is deleted (folders are new each run).
"""
import hashlib, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "tools")
FILES = ["crate.json", "SpecLib.antt", "GpuGrid.antt", "Lib.antt", "gpu_mm_grid.rt"]

T, R = "GpuGrid.antt", "gpu_mm_grid.rt"
STRIDE_BODY = ("    ((g : ℕ) × (j : ℕ) × (g < p) × (k ≡ stride_index g j p))\n"
               "    × ((g1 j1 g2 j2 : ℕ) → g1 < p → g2 < p → k ≡ stride_index g1 j1 p → k ≡ stride_index g2 j2 p\n"
               "        → (g1 ≡ g2) × (j1 ≡ j2))\n")
MUTANTS = [
    ("m01", T, "wrong definition: decode y divides by dy instead of dx",
     "coord_y i dx dy = (i / dx) % dy", "coord_y i dx dy = (i / dy) % dy"),
    ("m02", T, "wrong definition: extents swapped in the linearisation x + dy * (y + dx * z)",
     "\nlinear3 x y z dx dy = x + dx * (y + dy * z)\n", "\nlinear3 x y z dx dy = x + dy * (y + dx * z)\n"),
    ("m03", T, "off-by-one in the lane mask: one active lane too many",
     "active_lanes nt w = min 32 (nt - 32 * w)", "active_lanes nt w = min 32 (nt - 32 * w + 1)"),
    ("m04", T, "off-by-one in a bound: decode_encode assumes y <= dy instead of y < dy",
     "pub linear3_decode_encode : (x y z dx dy : ℕ) → x < dx → y < dy →",
     "pub linear3_decode_encode : (x y z dx dy : ℕ) → x < dx → y ≤ dy →"),
    ("m05", T, "dropped hypothesis: grid_stride_cover without 0 < P (proof must now derive it)",
     "pub grid_stride_cover : (n p k : ℕ) → zero < p → k < n →\n" + STRIDE_BODY + "grid_stride_cover n p k hp hk =\n",
     "pub grid_stride_cover : (n p k : ℕ) → k < n →\n" + STRIDE_BODY + "grid_stride_cover n p k hk = let hp : zero < p = omega in\n"),
    ("m06", T, "dropped hypothesis: lane_mask_bit without l < 32 (proof must now derive it)",
     "pub lane_mask_bit : (nt w l : ℕ) → l < 32 → (bit l (lane_mask nt w) ≡ 1) ↔ (32 * w + l < nt)\nlane_mask_bit nt w l hl =\n",
     "pub lane_mask_bit : (nt w l : ℕ) → (bit l (lane_mask nt w) ≡ 1) ↔ (32 * w + l < nt)\nlane_mask_bit nt w l = let hl : l < 32 = omega in\n"),
    ("m07", T, "wrong definition: warps_per_cta rounds down (nt / 32)",
     "warps_per_cta nt = (nt + 31) / 32", "warps_per_cta nt = nt / 32"),
    ("m08", T, "wrong definition: warp size 16 (warp_of t = t / 16)",
     "warp_of t = t / 32", "warp_of t = t / 16"),
    ("m09", T, "wrong statement: lane_mask claimed below 2^31",
     "pub lane_mask_lt : (nt w : ℕ) → lane_mask nt w < 4294967296",
     "pub lane_mask_lt : (nt w : ℕ) → lane_mask nt w < 2147483648"),
    ("m10", T, "off-by-one in the grid-stride index g + j * P + 1",
     "stride_index g j p = g + j * p", "stride_index g j p = g + j * p + 1"),
    ("m11", R, "wrong body: thread_linear swaps ntx and nty",
     "    (tx as u64) + (ntx as u64) * ((ty as u64) + (nty as u64) * (tz as u64))",
     "    (tx as u64) + (nty as u64) * ((ty as u64) + (ntx as u64) * (tz as u64))"),
    ("m12", R, "off-by-one in a mask: lane_mask treats the partial warp w = nt / 32 as full",
     "    if w < full {\n        return 4294967295;", "    if w <= full {\n        return 4294967295;"),
    ("m13", R, "dropped guard: global_id without the t < nt check",
     "    if t >= nt {\n        return 18446744073709551615;\n    }\n    if c > (18446744073709551614 - t) / nt {",
     "    if c > (18446744073709551614 - t) / nt {"),
    ("m14", R, "wrong body: warps_per_cta rounds down",
     "    if nt % 32 == 0 { nt / 32 } else { nt / 32 + 1 }", "    nt / 32"),
    ("m15", R, "wrong body: stride_iter returns the owner k % p",
     "    k / p\n}", "    k % p\n}"),
    ("m16", R, "dropped guard: thread_x without the t < T range check",
     "    if t / (ntx as u64) / (nty as u64) >= (ntz as u64) {\n        return 4294967295;\n    }\n    (t % (ntx as u64)) as u32",
     "    (t % (ntx as u64)) as u32"),
    ("m17", R, "wrong contract: lane_mask promises the mask of warp w + 1",
     "    ensures exact { result ≡ lane_mask nt w }", "    ensures exact { result ≡ lane_mask nt (w + 1) }"),
    ("m18", R, "wrong body: stride_trips rounds down (drops the + 1 of the ceiling)",
     "    if r % p == 0 { r / p } else { r / p + 1 }", "    if r % p == 0 { r / p } else { r / p }"),
    ("m19", T, "off-by-one in the trip count (n - g + p) / p",
     "stride_trips n p g = (n - g + p - 1) / p", "stride_trips n p g = (n - g + p) / p"),
    ("m20", T, "wrong statement: ceil_div_inexact claims the floor r / p",
     "→ r % p ≢ 0 → (r + p - 1) / p ≡ r / p + 1\n", "→ r % p ≢ 0 → (r + p - 1) / p ≡ r / p\n"),
]


def first_error(text, kind):
    for line in text.splitlines():
        s = line.strip()
        if kind == "theory":
            if re.match(r"^src/Lib\.antt:\d+:\d+: ", s) and ": warning:" not in s:
                return s[:400]
        else:
            if s.startswith("error"):
                return s[:400]
    for line in text.splitlines():
        if re.search(r"(?i)error|refus|reject|not proved|does not follow", line):
            return line.strip()[:400]
    return ""


def main():
    suffix = ""
    if "--suffix" in sys.argv:
        suffix = sys.argv[sys.argv.index("--suffix") + 1]
    src = {f: open(os.path.join(HERE, f), encoding="utf-8").read() for f in FILES}
    for mid, f, desc, old, new in MUTANTS:      # validate every edit before touching the disk
        n = src[f].count(old)
        if n != 1:
            raise SystemExit(f"{mid}: original text occurs {n} times in {f}")
    results = []
    for mid, f, desc, old, new in MUTANTS:
        d = os.path.join(HERE, "mutants", mid + suffix)
        if os.path.exists(d):
            raise SystemExit(f"{d} exists: pick another --suffix")
        os.makedirs(d)
        for g in FILES:
            text = src[g].replace(old, new, 1) if g == f else src[g]
            with open(os.path.join(d, g), "w", encoding="utf-8") as h:
                h.write(text)
        if f == T:
            kind = "theory"
            # one shared AnTT project (and cache) for all theory mutants keeps the folder small; a
            # shared cache can only make a check pass more easily, never fail, so a rejection stands
            cmd = [os.path.join(TOOLS, "antt_check.sh"), os.path.join(HERE, "mutants", "antt-shared" + suffix), os.path.join(d, T)]
        else:
            kind = "oracle"
            cmd = ["python3", os.path.join(TOOLS, "build_crate.py"), d, os.path.join(d, "run"), "--upto", "theorem"]
        t0 = time.time()
        p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=3000)
        out = p.stdout + "\n" + p.stderr
        if kind == "oracle":
            for stage in ("theorem.stderr", "theorem.stdout"):
                q = os.path.join(d, "run", stage)
                if os.path.exists(q):
                    out += "\n" + open(q, encoding="utf-8", errors="replace").read()
        with open(os.path.join(d, "check_output.txt"), "w", encoding="utf-8") as h:
            h.write(out)
        rc = p.returncode
        if rc == 75:
            verdict = "GATE-TIMEOUT"
        else:
            verdict = "REJECTED" if rc != 0 else "ACCEPTED"
        rec = {"id": mid, "kind": kind, "file": f, "description": desc, "original": old, "mutated": new,
               "folder": d, "command": " ".join(cmd), "exit_code": rc, "verdict": verdict,
               "first_error_line": first_error(out, kind), "seconds": round(time.time() - t0, 1),
               "mutated_file_sha256": hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest()}
        results.append(rec)
        print(json.dumps({k: rec[k] for k in ("id", "kind", "exit_code", "verdict", "first_error_line")}), flush=True)
    summary = {"schema": "cc-gpu-machine-model.mutants.v1", "module": "M1 grid (gpu_mm_grid)",
               "total": len(results), "rejected": sum(r["verdict"] == "REJECTED" for r in results),
               "accepted": sum(r["verdict"] == "ACCEPTED" for r in results),
               "original_sha256": {g: hashlib.sha256(src[g].encode()).hexdigest() for g in FILES},
               "mutants": results}
    os.makedirs(os.path.join(HERE, "receipts"), exist_ok=True)
    with open(os.path.join(HERE, "receipts", "mutants.json"), "w") as h:
        json.dump(summary, h, indent=2)
        h.write("\n")
    print(json.dumps({"total": summary["total"], "rejected": summary["rejected"], "accepted": summary["accepted"]}))
    return 0 if summary["rejected"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
