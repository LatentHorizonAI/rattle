#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mutation receipts for extras/tilemap (module M1, review follow-up of 2026-12-27).

usage: python3 -I run_mutants.py [--suffix S] [--out FILE] [--inside-gate]

Each mutant is one textual edit of extras/tilemap/src/TileMap.antt (the original text must occur exactly
once). The whole project -- antt-project.json, src/Lib.antt, src/GpuGrid.antt (a byte copy of the frozen
theory ../../GpuGrid.antt) and src/TileMap.antt with the edit -- is written to its own new folder
mNN[S]/ and checked there with the same checker command as the real project:
    cd mNN[S] && ANTT_CACHE_DIR=cache-shared[S] tools/gate.sh antt ANTT check -j 1 src
With --inside-gate the whole script is itself run inside one gate slot
(tools/gate.sh antt python3 -I run_mutants.py --inside-gate), and each check runs the same ANTT command
directly, one after another, so one gate wait covers the batch.
First an unmutated copy (control[S]/) is checked the same way and must be accepted, so a rejection is due
to the edit and not to the setup. All checks share one new cache folder, cache-shared[S]: a shared cache
can only make a check pass more easily, never fail, so a rejection stands.
A mutant counts as REJECTED iff the check exits non-zero (75 means the gate never opened, and counts as
GATE-TIMEOUT) and src/TileMap.antt reports at least one rejected declaration; the first error line is
recorded. Every mutant states something false: a counterexample is evaluated below with the theory's
definition tile_coord nb cb x = nb * cb + x, before any check runs, so no proof of the mutated statement
can exist. Nothing is deleted (folders are new for each suffix).

Version 2. Run 1 (run_mutants_v1.py, run_01.log, receipts/v2/extras_mutants_run1.json) rejected all six, but
m01 and m04 only through a Scope error: their edit uses ≤, which TileMap.antt does not import. Version 2 also
adds ◌≤◌ to the use line in those two mutants, and a rejection now counts only when the first error in
src/TileMap.antt is a proof failure (TypeMismatch or TacticRefused); any other error is recorded as
REJECTED-OTHER-ERROR and fails the run.
"""
import hashlib, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(os.path.dirname(HERE), "tilemap")
W = "/mnt/geth-vol1/cc-gpu-machine-model-20261227"
M1 = os.path.join(W, "m1-grid")
GATE = os.path.join(W, "tools", "gate.sh")
ANTT = "/mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt"
FROZEN_THEORY = os.path.join(M1, "GpuGrid.antt")
OUT = os.path.join(M1, "receipts", "v2", "extras_mutants.json")
FILES = ["antt-project.json", "src/Lib.antt", "src/GpuGrid.antt", "src/TileMap.antt"]
TM = "src/TileMap.antt"


def tc(nb, cb, x):
    """tile_coord nb cb x = nb * cb + x (GpuGrid.antt, section 7)."""
    return nb * cb + x


INTO_SIG = "pub tile_map_into : (ntx nty ncx ncy cx cy tx ty : ℕ) → cx < ncx → cy < ncy → tx < ntx → ty < nty →\n"
INTO_CONCL = "    (tile_coord nty cy ty < ncy * nty) × (tile_coord ntx cx tx < ncx * ntx)\n"
INTO_DEF = "tile_map_into ntx nty ncx ncy cx cy tx ty hcx hcy htx hty =\n"
DE_SIG = "pub tile_map_decode_encode : (ntx nty cx cy tx ty : ℕ) → tx < ntx → ty < nty →\n"
DE_ROW = "    (tile_coord nty cy ty / nty ≡ cy) × (tile_coord nty cy ty % nty ≡ ty)\n"
IMPORT = "from Prim.Native.Nat use ℕ, ◌*◌, ◌%◌, ◌/◌, ◌<◌\n"
IMPORT_LE = "from Prim.Native.Nat use ℕ, ◌*◌, ◌%◌, ◌/◌, ◌<◌, ◌≤◌\n"
MEANINGFUL = ("TypeMismatch", "TacticRefused")


def into_holds(v, row_bound_ext="nty"):
    rb = v["ncy"] * v[row_bound_ext]
    return tc(v["nty"], v["cy"], v["ty"]) < rb and tc(v["ntx"], v["cx"], v["tx"]) < v["ncx"] * v["ntx"]


def de_holds(v, row_div="nty", swap=False):
    row, col = tc(v["nty"], v["cy"], v["ty"]), tc(v["ntx"], v["cx"], v["tx"])
    q, r = row // v[row_div], row % v["nty"]
    want_q, want_r = (v["ty"], v["cy"]) if swap else (v["cy"], v["ty"])
    return q == want_q and r == want_r and col // v["ntx"] == v["cx"] and col % v["ntx"] == v["tx"]


# (id, theorem, description, old text, new text, counterexample, hypotheses at it, conclusion at it)
MUTANTS = [
    ("m01", "tile_map_into", "off-by-one in a bound: cy ≤ ncy instead of cy < ncy",
     (IMPORT, INTO_SIG), (IMPORT_LE, INTO_SIG.replace("cy < ncy", "cy ≤ ncy")),
     dict(ntx=1, nty=1, ncx=1, ncy=1, cx=0, cy=1, tx=0, ty=0),
     lambda v: [v["cx"] < v["ncx"], v["cy"] <= v["ncy"], v["tx"] < v["ntx"], v["ty"] < v["nty"]],
     lambda v: into_holds(v)),
    ("m02", "tile_map_into", "wrong extent: the row bound uses ncy * ntx instead of ncy * nty",
     INTO_CONCL, INTO_CONCL.replace("< ncy * nty)", "< ncy * ntx)"),
     dict(ntx=1, nty=2, ncx=1, ncy=1, cx=0, cy=0, tx=0, ty=1),
     lambda v: [v["cx"] < v["ncx"], v["cy"] < v["ncy"], v["tx"] < v["ntx"], v["ty"] < v["nty"]],
     lambda v: into_holds(v, row_bound_ext="ntx")),
    ("m03", "tile_map_into", "dropped hypothesis: no tx < ntx (the proof must now derive it)",
     INTO_SIG + INTO_CONCL + INTO_DEF,
     INTO_SIG.replace(" tx < ntx →", "") + INTO_CONCL
     + "tile_map_into ntx nty ncx ncy cx cy tx ty hcx hcy hty = let htx : tx < ntx = omega in\n",
     dict(ntx=1, nty=1, ncx=1, ncy=1, cx=0, cy=0, tx=1, ty=0),
     lambda v: [v["cx"] < v["ncx"], v["cy"] < v["ncy"], v["ty"] < v["nty"]],
     lambda v: into_holds(v)),
    ("m04", "tile_map_decode_encode", "off-by-one in a bound: ty ≤ nty instead of ty < nty",
     (IMPORT, DE_SIG), (IMPORT_LE, DE_SIG.replace("ty < nty", "ty ≤ nty")),
     dict(ntx=1, nty=1, cx=0, cy=0, tx=0, ty=1),
     lambda v: [v["tx"] < v["ntx"], v["ty"] <= v["nty"]],
     lambda v: de_holds(v)),
    ("m05", "tile_map_decode_encode", "wrong extent: the row is divided by ntx instead of nty",
     DE_ROW, DE_ROW.replace("ty / nty ≡ cy", "ty / ntx ≡ cy"),
     dict(ntx=1, nty=2, cx=0, cy=0, tx=0, ty=1),
     lambda v: [v["tx"] < v["ntx"], v["ty"] < v["nty"]],
     lambda v: de_holds(v, row_div="ntx")),
    ("m06", "tile_map_decode_encode", "swapped components: row / nty ≡ ty and row % nty ≡ cy",
     DE_ROW, "    (tile_coord nty cy ty / nty ≡ ty) × (tile_coord nty cy ty % nty ≡ cy)\n",
     dict(ntx=1, nty=2, cx=0, cy=0, tx=0, ty=1),
     lambda v: [v["tx"] < v["ntx"], v["ty"] < v["nty"]],
     lambda v: de_holds(v, swap=True)),
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def first_error(text):
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^src/TileMap\.antt:\d+:\d+: ", s) and ": warning:" not in s:
            return s[:500]
    for line in text.splitlines():
        if re.search(r"(?i)error|refus|reject|mismatch|could not", line):
            return line.strip()[:500]
    return ""


def as_parts(x):
    return list(x) if isinstance(x, tuple) else [x]


def error_kind(text):
    m = re.match(r"^src/TileMap\.antt:\d+:\d+: (\w+):", first_error(text))
    return m.group(1) if m else ""


def tilemap_counts(text):
    m = re.search(r"src/TileMap\.antt: (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes", text)
    return tuple(int(x) for x in m.groups()) if m else None


def check(folder, cache, inside_gate):
    cmd = ([ANTT, "check", "-j", "1", "src"] if inside_gate else [GATE, "antt", ANTT, "check", "-j", "1", "src"])
    env = dict(os.environ, ANTT_CACHE_DIR=cache)
    t0 = time.time()
    p = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, text=True, timeout=1500)
    out = p.stdout + ("\n" if p.stdout and not p.stdout.endswith("\n") else "") + p.stderr
    with open(os.path.join(folder, "check_output.txt"), "w", encoding="utf-8") as h:
        h.write("cd " + folder + " && ANTT_CACHE_DIR=" + cache + " " + " ".join(cmd) + "\n")
        h.write(out)
        h.write("\nRC=%d\n" % p.returncode)
    return cmd, p.returncode, out, round(time.time() - t0, 1)


def write_project(folder, texts):
    os.makedirs(os.path.join(folder, "src"))
    for f in FILES:
        with open(os.path.join(folder, f), "wb") as h:
            h.write(texts[f])


def main():
    suffix = sys.argv[sys.argv.index("--suffix") + 1] if "--suffix" in sys.argv else ""
    inside_gate = "--inside-gate" in sys.argv
    src = {f: open(os.path.join(PROJ, f), "rb").read() for f in FILES}
    frozen = open(FROZEN_THEORY, "rb").read()
    if src["src/GpuGrid.antt"] != frozen:
        raise SystemExit("extras/tilemap/src/GpuGrid.antt is not a byte copy of the frozen GpuGrid.antt")
    tm = src[TM].decode("utf-8")
    ce_records = {}
    for mid, thm, desc, old, new, ce, hyps, concl in MUTANTS:   # validate everything before touching disk
        olds, news = as_parts(old), as_parts(new)
        if len(olds) != len(news):
            raise SystemExit(f"{mid}: edit parts do not pair up")
        for o, nw in zip(olds, news):
            n = tm.count(o)
            if n != 1:
                raise SystemExit(f"{mid}: original text occurs {n} times in {TM}")
            if nw == o:
                raise SystemExit(f"{mid}: an edit part changes nothing")
        hv, cv = hyps(ce), concl(ce)
        if not all(hv) or cv:
            raise SystemExit(f"{mid}: counterexample {ce} does not refute the mutated statement ({hv}, {cv})")
        ce_records[mid] = {"values": ce, "hypotheses_hold": hv, "conclusion_holds": cv}
    cache = os.path.join(HERE, "cache-shared" + suffix)
    if os.path.exists(cache):
        raise SystemExit(f"{cache} exists: pick another --suffix")
    os.makedirs(cache)
    folders = [os.path.join(HERE, "control" + suffix)] + [os.path.join(HERE, m[0] + suffix) for m in MUTANTS]
    for d in folders:
        if os.path.exists(d):
            raise SystemExit(f"{d} exists: pick another --suffix")
    # control: the unmutated project must be accepted under the same command and cache
    ctl = folders[0]
    write_project(ctl, src)
    cmd, rc, out, secs = check(ctl, cache, inside_gate)
    cc = tilemap_counts(out)
    control = {"folder": ctl, "command": " ".join(cmd), "exit_code": rc, "tilemap_counts": cc, "seconds": secs,
               "verdict": "ACCEPTED" if rc == 0 and cc is not None and cc[1] == 0 and cc[2] == 0 else "NOT-ACCEPTED"}
    print(json.dumps({"control": control["verdict"], "exit_code": rc, "tilemap_counts": cc}), flush=True)
    results = []
    if control["verdict"] == "ACCEPTED":
        for (mid, thm, desc, old, new, ce, hyps, concl), d in zip(MUTANTS, folders[1:]):
            texts = dict(src)
            t2 = tm
            for o, nw in zip(as_parts(old), as_parts(new)):
                t2 = t2.replace(o, nw, 1)
            texts[TM] = t2.encode("utf-8")
            write_project(d, texts)
            cmd, rc, out, secs = check(d, cache, inside_gate)
            cnt = tilemap_counts(out)
            if rc == 75:
                verdict = "GATE-TIMEOUT"
            elif rc == 0:
                verdict = "ACCEPTED"
            elif cnt is not None and cnt[1] >= 1 and error_kind(out) in MEANINGFUL:
                verdict = "REJECTED"
            elif cnt is not None and cnt[1] >= 1:
                verdict = "REJECTED-OTHER-ERROR"
            else:
                verdict = "FAILED-OTHERWISE"
            rec = {"id": mid, "theorem": thm, "description": desc, "original": old, "mutated": new,
                   "counterexample": ce_records[mid], "folder": d, "command": " ".join(cmd),
                   "exit_code": rc, "verdict": verdict, "tilemap_counts_admitted_rejected_holes": cnt,
                   "first_error_line": first_error(out), "error_kind": error_kind(out), "seconds": secs,
                   "mutated_file_sha256": sha(texts[TM]),
                   "theory_copy_sha256": sha(texts["src/GpuGrid.antt"])}
            results.append(rec)
            print(json.dumps({k: rec[k] for k in ("id", "theorem", "exit_code", "verdict", "first_error_line")},
                             ensure_ascii=False), flush=True)
    summary = {"schema": "cc-gpu-machine-model.extras-mutants.v2", "module": "M1 grid (gpu_mm_grid)",
               "runner": os.path.abspath(__file__), "runner_sha256": sha(open(os.path.abspath(__file__), "rb").read()),
               "counted_as_rejected": "exit code non-zero (not 75), at least one rejected declaration in src/TileMap.antt, and a first error of kind TypeMismatch or TacticRefused",
               "project": PROJ, "batch": ("one gate slot for the whole batch: tools/gate.sh antt python3 -I "
                                          "run_mutants.py --inside-gate" if inside_gate else "one gate call per check"),
               "cache": cache, "control": control,
               "total": len(results), "rejected": sum(r["verdict"] == "REJECTED" for r in results),
               "accepted": sum(r["verdict"] == "ACCEPTED" for r in results),
               "rejected_other_error": sum(r["verdict"] == "REJECTED-OTHER-ERROR" for r in results),
               "per_theorem": {t: {"total": sum(r["theorem"] == t for r in results),
                                   "rejected": sum(r["theorem"] == t and r["verdict"] == "REJECTED" for r in results)}
                               for t in ("tile_map_into", "tile_map_decode_encode")},
               "original_sha256": {f: sha(src[f]) for f in FILES},
               "frozen_theory_sha256": sha(frozen), "mutants": results}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out_path = OUT if not suffix else OUT.replace(".json", suffix + ".json")
    if "--out" in sys.argv:
        out_path = sys.argv[sys.argv.index("--out") + 1]
    if os.path.exists(out_path) and out_path != OUT:
        raise SystemExit(f"{out_path} exists")
    with open(out_path, "w", encoding="utf-8") as h:
        json.dump(summary, h, indent=2, ensure_ascii=False)
        h.write("\n")
    print(json.dumps({"total": summary["total"], "rejected": summary["rejected"], "accepted": summary["accepted"],
                      "out": out_path}), flush=True)
    ok = control["verdict"] == "ACCEPTED" and summary["rejected"] == summary["total"] == len(MUTANTS)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
