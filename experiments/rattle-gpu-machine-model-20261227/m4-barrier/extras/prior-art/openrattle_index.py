# Index (names only, no file text) of the OpenRattle Lean PTX model files that overlap M4, for the README's prior-art
# section. Read-only git access to the shared checkout; writes only the JSON given as argv[1].
import sys, re, json, subprocess
REPO = "/var/tmp/rattle-cdylib-verdict-20261225/repo"
REF = "remotes/private/experiments/native-windows/open-rattle"
FILES = ["ptx-model/README.md", "ptx-model/PTXModel/Barrier.lean", "ptx-model/PTXModel/BarrierTests.lean",
         "ptx-model/PTXModel/RaceCheck.lean"]
def git(*a):
    return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, check=True).stdout
out = {"schema": "m4-barrier.prior_art_openrattle.v1", "repo": REPO, "ref": REF, "ref_commit": git("rev-parse", REF).strip(),
       "last_commit_touching_ptx_model": git("log", "-1", "--format=%H %cs %s", REF, "--", "ptx-model").strip(), "files": []}
for f in FILES:
    blob = git("rev-parse", f"{REF}:{f}").strip()
    txt = git("show", f"{REF}:{f}")
    ent = {"path": f, "blob": blob, "lines": txt.count("\n")}
    if f.endswith(".lean"):
        ent["theorems"] = re.findall(r"(?m)^theorem\s+(\S+)", txt)
        ent["defs"] = re.findall(r"(?m)^(?:partial\s+|private\s+)?def\s+(\S+)", txt)
        ent["guards"] = len(re.findall(r"(?m)^#guard\b", txt))
    out["files"].append(ent)
json.dump(out, open(sys.argv[1], "w"), indent=1)
for e in out["files"]:
    print(e["path"], e["blob"][:12], e["lines"], e.get("theorems"), e.get("guards"))
