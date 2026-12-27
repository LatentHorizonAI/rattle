"""Yosys SAT induction for one arbitrary projected exchange, with concrete controls."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parent
yosys = shutil.which("yosys") or shutil.which("yowasp-yosys")
if not yosys:
    raise SystemExit("Install Yosys or yowasp-yosys")
files = ["cta_barrier.sv","lane_barrier.sv","exchange.sv","exchange_contract.sv"]
source = (root/"exchange.sv").read_text()
prove = "sat -seq 2 -prove ok 1 -prove-skip 1 -show-ports"
mutants = {
    "wrong_producer": ("8'd33", "8'd32"),
    "drop_block": ("b, producer", "6'd0, producer"),
    "wrong_output_index": ("b, t};", "b, producer};"),
    "repeat_commit": ("gen[0] && fresh[t]", "gen[0] && arrivals[t]"),
    "wrong_count": ("retired + 4'd1", "retired + 4'd2"),
    "bad_reset": ("retired <= 0", "retired <= 1"),
}

def check(body, gates=False, mutant=False):
    step = "synth -noabc" if gates else "prep"
    script = f"read_verilog -sv {' '.join(files)}; {step} -top exchange_contract -flatten; {prove}"
    with tempfile.TemporaryDirectory() as temp:
        for f in files:
            shutil.copyfile(root/f, Path(temp,f))
        Path(temp,"exchange.sv").write_text(body)
        p = subprocess.run([yosys,"-p",script],cwd=temp,text=True,stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT,timeout=180)
    wanted = "model found: FAIL!" if mutant else "no model found: SUCCESS!"
    if p.returncode or ("SAT proof finished - " + wanted) not in p.stdout:
        raise RuntimeError(p.stdout[-3500:])
    if mutant:
        witness = {k:int(value,2) for k,value in re.findall(
            r"(?m)^ *1 +\\(\w+) +\S+ +\S+ +([01]+)$", p.stdout)}
        if not re.search(r"(?m)^ *2 +\\ok +0 ",p.stdout):
            raise RuntimeError("No failing edge")
        return {k:witness[k] for k in ("b","t","gen","tag","reset","commit","retired")}
    n,m = re.findall(r"Solving problem with (\d+) variables and (\d+) clauses",p.stdout)[-1]
    return dict(result="UNSAT",variables=int(n),clauses=int(m))

if __name__ == "__main__":
    report = dict(yosys=subprocess.check_output([yosys,"-V"],text=True).split(" (")[0],
                  sha256={f:hashlib.sha256((root/f).read_bytes()).hexdigest()
                          for f in files + ["verify_exchange.py"]},
                  rtl=check(source), generic_gates=check(source,gates=True),
                  counterexamples={})
    for name,(old,new) in mutants.items():
        if source.count(old)!=1:
            raise ValueError(name)
        report["counterexamples"][name]=check(source.replace(old,new),mutant=True)
    print(json.dumps(report,indent=2,sort_keys=True))
