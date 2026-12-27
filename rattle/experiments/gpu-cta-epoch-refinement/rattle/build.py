"""Build a Rattle checked host library. Use the fork's cdylib verdict driver."""
import os, json, hashlib, subprocess, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
env = os.environ
driver = env["RATTLE_GPU_COMPILER"]
core = Path(env["RATTLE_GPU_CORE"])
logic = ["--checked-logic", env["RATTLE_GPU_CHECKED_LOGIC"], "--logic-hashes", env["RATTLE_GPU_LOGIC_HASHES"]]
for key, path in json.loads(Path(env["RATTLE_GPU_PROFILE"]).read_text())["logic"]:
    logic += ["--logic", key + "=" + path]
logic += ["--logic", "RattleLinuxHost=" + env["RATTLE_GPU_HOST_LOGIC"]]
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
src = ["exchange.rt","Exchange.antt","Lib.antt","SpecLib.antt","build.py"]
out = Path(sys.argv[1])
out.mkdir()
def obj(name):
    return str(out / name)
common = ["--crate-name","cta_exchange","--library-crates","core"]
iface = ["--interface",str(core/"core.rti")]
goal = ["--threads","1",*common,*iface,"--contracts",str(core/"core.contracts"),*logic]
proof = ["--spec","Lib.antt=SpecLib.antt","--spec","Exchange.antt=Exchange.antt","--antt","Lib.antt=Lib.antt"]
opt = ["-O3","--no-fallback","--threads","1",*common]
report = {"source":{p:sha(p) for p in src},"compiler":sha(driver),"logic_hashes":sha(env["RATTLE_GPU_LOGIC_HASHES"]),
          "core":{n:sha(core/("core."+n)) for n in ("rtc","rti","rto","theorem","contracts")},"steps":[]}
def stage(name, args, target, srcs):
    command = [driver,name,*args,"--output",obj(target),*srcs]
    print(name,flush=True)
    subprocess.run(command, check=True, timeout=150)
    report["steps"].append([name,sha(obj(target))])
stage("theorem",goal+proof,"main.theorem",["exchange.rt"])
stage("typing",goal,"main.typing",[obj("main.theorem")])
stage("bodies",common+iface+["--codegen-interface",str(core/"core.rtc")],"main.rtb",["exchange.rt"])
stage("object",opt,"main.rto",[obj("main.rtb")])
stage("imports",["--library","--crate-name","cta_exchange"],"imports.o",[str(core/"core.rto"),obj("main.rto")])
subprocess.run(["cc","-shared","-Wl,-z,nodelete",obj("imports.o"),"-pthread","-o",obj("base.so")],check=True)
stage("verdict",opt+logic+["--image",obj("base.so")],"exchange.so",[str(core/"core.theorem"),obj("main.theorem")])
(out/"build.json").write_text(json.dumps(report,indent=2)+"\n")
