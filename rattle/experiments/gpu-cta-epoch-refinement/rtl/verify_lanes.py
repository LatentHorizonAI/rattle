"""SAT induction and diagnostic witnesses for the composed 256-thread circuit."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
YOSYS = shutil.which("yosys") or shutil.which("yowasp-yosys")
if not YOSYS:
    raise SystemExit("Install Yosys or yowasp-yosys first.")
RTL = (ROOT/"lane_barrier.sv").read_text()
PROVE = "sat -seq 2 -prove ok 1 -prove-skip 1 -show-ports"
PASS = "SAT proof finished - no model found: SUCCESS!"
FAIL = "SAT proof finished - model found: FAIL!"
WITNESS = "SAT solving finished - model found"
MUTANTS = {
    "ignore_last_lane": ("32*w +: 32", "32*w +: 31"),
    "lose_partial": ("pending <= merged", "pending <= accepted"),
    "accept_stale": ("tag == generation", "tag <= generation"),
    "accept_duplicates": ("arrivals & ~pending", "arrivals"),
    "fail_to_clear": ("reset || fire", "reset"),
    "ignore_reset": ("reset || fire", "fire"),
}

def run(body=RTL, command=PROVE, want=PASS, gates=False):
    stage = "synth -noabc" if gates else "prep"
    stage += " -top lane_contract -flatten"
    script = ("read_verilog -sv cta_barrier.sv lane_barrier.sv lane_contract.sv; "
              f"{stage}; {command}")
    with tempfile.TemporaryDirectory() as work:
        for name in ("cta_barrier.sv", "lane_contract.sv"):
            shutil.copyfile(ROOT/name, Path(work,name))
        Path(work,"lane_barrier.sv").write_text(body)
        result = subprocess.run([YOSYS, "-p", script], cwd=work, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=180)
    log = result.stdout
    if result.returncode or want not in log:
        raise RuntimeError(log[-3500:])
    states = {}
    for t,name,bits in re.findall(r"(?m)^ *(\d+) +\\(\w+) +\S+ +\S+ +([01]+)$", log):
        states.setdefault(int(t),{})[name] = int(bits,2)
    if want == FAIL:
        if states[2]["ok"] != 0:
            raise RuntimeError("Missing mutant counterexample")
        x = states[1]
        return {**{k:x[k] for k in ("generation","seen","reset","tag","fire")},
                "arrivals":hex(x["arrivals"]), "pending":hex(x["pending"])}
    if want == WITNESS:
        return states
    n,m = re.findall(r"Solving problem with (\d+) variables and (\d+) clauses",log)[-1]
    return dict(result="UNSAT", variables=int(n), clauses=int(m))

def partial_trace():
    # Two releases. Split one thread away, duplicate, try a future tag, then a stale tag.
    full = (1<<256)-1
    top = 1<<255
    patterns = [(0,full-top),(0,full-top),(1,top),(0,top),(0,full),(1,full)]
    command = "sat -seq 8 -set-at 1 reset 1 -show-ports"
    for t,(tag,mask) in enumerate(patterns,2):
        command += f" -set-at {t} reset 0 -set-at {t} tag {tag} -set-at {t} arrivals 256'h{mask:x}"
    rows = run(command=command, want=WITNESS)
    observed = [(rows[t]["generation"],rows[t]["accepted"].bit_count(),rows[t]["fire"])
                for t in range(2,8)]
    if (observed != [(0,255,0),(0,0,0),(0,0,0),(0,1,1),(1,0,0),(1,256,1)]
            or rows[8]["generation"] != 2 or rows[8]["pending"] != 0
            or any(rows[t]["ok"] != 1 for t in range(2,9))):
        raise RuntimeError("Bad split-arrival witness")
    return observed

if __name__ == "__main__":
    files = ("cta_barrier.sv","lane_barrier.sv","lane_contract.sv","verify_lanes.py")
    report = dict(yosys=subprocess.check_output([YOSYS,"-V"],text=True).split(" (")[0],
                  sha256={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
                  rtl=run(), generic_gates=run(gates=True),
                  generation_fresh_count_fire=partial_trace(), counterexamples={})
    for name,(old,new) in MUTANTS.items():
        if RTL.count(old) != 1:
            raise ValueError(name)
        report["counterexamples"][name] = run(RTL.replace(old,new),want=FAIL)
    print(json.dumps(report,indent=2,sort_keys=True))
