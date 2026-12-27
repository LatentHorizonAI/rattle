#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build one crate of the cc-gpu-machine-model suite with the pinned Rattle toolchain.

usage: build_crate.py CRATE_DIR OUTPUT_DIR [--upto theorem|typing|verdict] [--stage-timeout S]

OUTPUT_DIR must be new (use runs/r01, runs/r02, ...): SG forbids raw recursive rm outside /tmp.

CRATE_DIR/crate.json (paths relative to CRATE_DIR):
  {"crate": "gpu_grid", "source": "lib.rt",
   "specs":  {"Lib.antt": "SpecLib.antt", "GpuGrid.antt": "GpuGrid.antt"},
   "proofs": {"Lib.antt": "Lib.antt"}}
SpecLib.antt holds `pub mod GpuGrid` lines; the .rt imports with
  ghost { from Rattle.gpu_grid.specs.GpuGrid use f, g };

Every compiler stage runs through tools/gate.sh compile (2 slots, memory floor, nice 19).
--upto theorem is the fast proof loop (theorem stage only). The default runs every stage and
produces OUTPUT_DIR/<crate>_proved.so from `verdict -O3 --no-fallback`. --unproved is never passed.
A receipt (build_receipt.json) records exits, hashes and tails; stage stdout/stderr are kept beside it.
The receipt states what it checks: the source contracts and AnTT proofs as checked by this
compiler build, not the compiler itself, the CUDA driver or any GPU hardware.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

W = Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227")
GATE = W / "tools" / "gate.sh"
COMPILER = Path(os.environ.get("RATTLE_GPU_COMPILER", "/var/tmp/rattle-cdylib-verdict-20261225/rattle-cdylib"))
CORE = Path(os.environ.get("RATTLE_GPU_CORE", "/var/tmp/rattle-gpu-full-isa-20261225/core_fma"))
PROFILE = Path(os.environ.get("RATTLE_GPU_PROFILE", "/mnt/geth-vol1/dot-rattle-standalone-verdict.cXc1kP/profile.json"))
HOST_LOGIC = Path(os.environ.get("RATTLE_GPU_HOST_LOGIC", "/var/tmp/rattle-cdylib-verdict-20261225/repo/rattle/logic/linux/host/src"))
CHECKED = Path(os.environ.get("RATTLE_GPU_CHECKED_LOGIC", "/var/tmp/rattle-gpu-native-v1-20261225/native_sass_fp32/out/vchk_fresh"))
HASHES = Path(os.environ.get("RATTLE_GPU_LOGIC_HASHES", "/var/tmp/rattle-gpu-native-v1-20261225/native_sass_fp32/out/verdict.hashes"))
FORBIDDEN = [(re.compile(r"^\s*axiom\b", re.M), "axiom declaration"),
             (re.compile(r"\bpostulate\b"), "postulate"),
             (re.compile(r"\bunproved\b"), "unproved marker"),
             (re.compile(r"proved\s*=\s*False"), "proved = False"),
             (re.compile(r"(^|[\s(])\?[A-Za-z_][\w-]*"), "named hole")]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("crate_dir", type=Path)
    ap.add_argument("output_dir", type=Path)
    ap.add_argument("--upto", choices=["theorem", "typing", "verdict"], default="verdict")
    ap.add_argument("--stage-timeout", type=int, default=1500)
    a = ap.parse_args()
    cdir = a.crate_dir.resolve()
    out = a.output_dir.resolve()
    if not str(out).startswith(str(W) + "/"):
        ap.error(f"output dir must be inside {W}")
    if out.exists():
        ap.error(f"refusing to reuse {out}: pick a new run directory name")
    meta = json.loads((cdir / "crate.json").read_text())
    crate = meta["crate"]
    src = cdir / meta["source"]
    specs = {k: cdir / v for k, v in meta.get("specs", {}).items()}
    proofs = {k: cdir / v for k, v in meta.get("proofs", {}).items()}
    required = [COMPILER, PROFILE, HASHES, src, *specs.values(), *proofs.values()]
    required += [CORE / n for n in ("core.rti", "core.rtc", "core.rto", "core.contracts", "core.theorem")]
    for p in required:
        if not p.is_file():
            ap.error(f"missing input: {p}")
    if not CHECKED.is_dir() or not HOST_LOGIC.is_dir():
        ap.error("checked logic / host logic directories missing")
    scan = []
    for p in [src, *specs.values(), *proofs.values()]:
        text = p.read_text()
        for rx, what in FORBIDDEN:
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                scan.append({"file": str(p), "line": line, "what": what})
    out.mkdir(parents=True)
    profile = json.loads(PROFILE.read_text())
    logic = ["--checked-logic", str(CHECKED), "--logic-hashes", str(HASHES)]
    for name, folder in profile["logic"]:
        logic += ["--logic", f"{name}={folder}"]
    logic += ["--logic", f"RattleLinuxHost={HOST_LOGIC}"]
    common = ["--crate-name", crate, "--library-crates", "core"]
    interface = ["--interface", str(CORE / "core.rti"), "--contracts", str(CORE / "core.contracts")]
    spec_args = [x for k, v in specs.items() for x in ("--spec", f"{k}={v}")]
    proof_args = [x for k, v in proofs.items() for x in ("--antt", f"{k}={v}")]
    r, g = str(COMPILER), [str(GATE), "compile"]
    body, obj, thm = out / f"{crate}.rtb", out / f"{crate}.rto", out / f"{crate}.theorem"
    result_so = out / f"{crate}_proved.so"
    theorem = ("theorem", g + [r, "theorem", "--threads", "1", *common, *interface, *logic, *spec_args, *proof_args, "--output", str(thm), str(src)])
    typing = ("typing", g + [r, "typing", "--threads", "1", *common, *interface, *logic, "--output", str(out / f"{crate}.typing"), str(thm)])
    if a.upto == "theorem":
        stages = [theorem]
    elif a.upto == "typing":
        stages = [theorem, typing]
    else:
        stages = [
            ("bodies", g + [r, "bodies", *common, "--interface", str(CORE / "core.rti"), "--codegen-interface", str(CORE / "core.rtc"), "--output", str(body), str(src)]),
            ("object", g + [r, "object", "-O3", "--no-fallback", "--threads", "1", *common, "--output", str(obj), str(body)]),
            ("imports", g + [r, "imports", "--library", "--crate-name", crate, "--output", str(out / "imports.o"), str(CORE / "core.rto"), str(obj)]),
            ("shared-image", ["cc", "-shared", "-Wl,-z,nodelete", str(out / "imports.o"), "-pthread", "-o", str(out / "base.so")]),
            theorem, typing,
            ("verdict", g + [r, "verdict", "-O3", "--no-fallback", "--threads", "1", *common, *logic, "--image", str(out / "base.so"), "--output", str(result_so), str(CORE / "core.theorem"), str(thm)]),
        ]
    rec = {"schema": "cc-gpu-machine-model.build.v1", "crate": crate, "upto": a.upto, "status": "running",
           "started_at_unix": time.time(), "compiler_sha256": sha256(COMPILER),
           "source": {str(src): sha256(src)}, "specs": {k: sha256(v) for k, v in specs.items()},
           "proofs": {k: sha256(v) for k, v in proofs.items()},
           "core_inputs": {n: sha256(CORE / n) for n in ("core.rti", "core.rtc", "core.rto", "core.contracts", "core.theorem")},
           "profile_sha256": sha256(PROFILE), "logic_hashes_sha256": sha256(HASHES),
           "forbidden_token_scan": scan, "steps": [],
           "scope": "Checks the crate's AnTT specs/proofs and Rattle contracts with this compiler build. "
                    "Does not prove the compiler, the CUDA driver, ptxas, or GPU hardware."}
    rp = out / "build_receipt.json"
    save = lambda: rp.write_text(json.dumps(rec, indent=2) + "\n")
    save()
    env = dict(os.environ, TMPDIR=str(W / "tmp"))
    for label, cmd in stages:
        t0 = time.monotonic()
        step = {"stage": label, "returncode": None}
        try:
            res = subprocess.run(cmd, cwd=cdir, capture_output=True, text=True, timeout=a.stage_timeout + 2700, env=env)
            so, se, step["returncode"] = res.stdout, res.stderr, res.returncode
        except subprocess.TimeoutExpired as e:
            so = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            se = (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
            step["timed_out"] = True
        step["elapsed_s"] = round(time.monotonic() - t0, 3)
        (out / f"{label}.stdout").write_text(so)
        (out / f"{label}.stderr").write_text(se)
        step["stdout_tail"], step["stderr_tail"] = so[-600:], se[-2500:]
        rec["steps"].append(step)
        print(f"[{label}] rc={step['returncode']} elapsed={step['elapsed_s']}s", flush=True)
        if step["returncode"] != 0:
            rec["status"], rec["failed_stage"] = "failed", label
            rec["finished_at_unix"] = time.time()
            save()
            print((so + "\n" + se)[-6000:], flush=True)
            return 1
        save()
    rec["status"] = "passed"
    rec["finished_at_unix"] = time.time()
    rec["unproved_option_used"] = any("--unproved" in c for _, c in stages)
    if a.upto == "verdict":
        if not result_so.is_file():
            rec["status"] = "failed"; rec["failure"] = "verdict exited 0 without a library"; save(); return 1
        rec["library"] = str(result_so)
        rec["library_sha256"] = sha256(result_so)
        rec["library_bytes"] = result_so.stat().st_size
        ax = result_so.with_name(result_so.name + ".axioms")
        rec["axioms_file_present"] = ax.exists()
        if ax.exists():
            rec["axioms_file_text"] = ax.read_text()[:4000]
    save()
    print(json.dumps({"status": rec["status"], "crate": crate, "upto": a.upto,
                      "library_sha256": rec.get("library_sha256"), "forbidden_hits": len(scan)}), flush=True)
    return 0 if rec["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
