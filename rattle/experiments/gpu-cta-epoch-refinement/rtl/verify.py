"""Prove the RTL, rerun on generic gates, and demand concrete mutant witnesses."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
YOSYS = shutil.which("yosys") or shutil.which("yowasp-yosys")
if not YOSYS:
    raise SystemExit("Install Yosys or yowasp-yosys first.")
src = (ROOT / "cta_barrier.sv").read_text()
mutants = {
    "ignore_warp_7": ("(&merged)", "(&merged[6:0])"),
    "never_release": ("(&merged)", "1'b0"),
    "allow_stale_tag": ("tag == generation", "tag <= generation"),
    "accept_duplicate": ("(arrivals & ~seen)", "arrivals"),
    "drop_old_arrivals": ("seen | accepted", "accepted"),
    "carry_across_generations": ("seen <= 8'd0;\n        end else begin",
                                "seen <= merged;\n        end else begin"),
    "skip_a_generation": ("generation + 5'd1", "generation + 5'd2"),
    "reopen_terminal": ("generation < 5'd16", "generation <= 5'd16"),
    "bad_reset": ("generation <= 5'd0", "generation <= 5'd1"),
}
prove = "sat -seq 2 -prove ok 1 -prove-skip 1 -show-ports"
prep = "prep -top contract -flatten"
synth = "synth -top contract -flatten -noabc"

def run(label, body, build=prep, sat=prove, want="no model found: SUCCESS!"):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "dut.sv").write_text(body)
        shutil.copyfile(ROOT / "contract.sv", Path(d, "contract.sv"))
        cmd = f"read_verilog -sv dut.sv contract.sv; {build}; {sat}"
        result = subprocess.run([YOSYS, "-p", cmd], cwd=d, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=180)
    log = result.stdout
    if result.returncode or want not in log:
        raise RuntimeError(label + "\n" + log[-3000:])
    n, m = re.findall(r"Solving problem with (\d+) variables and (\d+) clauses", log)[-1]
    record = dict(variables=int(n), clauses=int(m), result=want)
    if "FAIL!" in want or "SAT solving" in want:
        states = {}
        for step, name, val in re.findall(r"(?m)^\s*(\d+)\s+\\(\w+)\s+(\d+)\s+",log):
            states.setdefault(int(step), {})[name] = int(val)
        if "FAIL!" in want:
            if states[2]["ok"] != 0:
                raise RuntimeError("No failed edge in mutant trace")
            record.update(before={k:v for k,v in states[1].items() if k not in ("clk","ok")},
                          after={k:states[2][k] for k in ("generation","seen")})
        else:
            if not (states[1]["reset"] == 1 and states[18]["generation"] == 16
                    and all(states[i]["fire"] == 1 and states[i]["generation"] == i-2
                            and states[i]["ok"] == 1 for i in range(2,18))
                    and states[18]["ok"] == 1 and states[18]["fire"] == 0):
                raise RuntimeError("Missing complete reset-to-terminal trace")
            record["releases"] = 16
    return record

def main():
    report = dict(yosys=subprocess.check_output([YOSYS, "-V"],text=True).strip().split(" (")[0],
                  sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                          for p in ("cta_barrier.sv","contract.sv","verify.py")})
    report["rtl"] = run("rtl", src)
    report["generic_gates"] = run("generic_gates", src, synth)
    # 17 edges is the minimum (one reset plus 16 releases).
    report["reachable"] = run("reachable", src,
        sat="sat -seq 18 -set-at 1 reset 1 -set-at 18 generation 16 -show-ports",
        want="SAT solving finished - model found")
    report["negative_controls"] = {}
    for name, (old, new) in mutants.items():
        if src.count(old) != 1:
            raise ValueError(name)
        report["negative_controls"][name] = run(name, src.replace(old,new),
                                               want="model found: FAIL!")
    print(json.dumps(report, sort_keys=True, indent=2))

if __name__ == "__main__":
    main()
