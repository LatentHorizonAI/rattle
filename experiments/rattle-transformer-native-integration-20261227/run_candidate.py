#!/usr/bin/env python3
"""Read-only integrity and explicit physical-launch gate for one exact candidate."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def need(x,msg):
 if not x:raise ValueError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check_assets(root=ROOT):
 # Manifest is supplied by trusted release; pin its hash outside this script.
 manifest=json.loads((root/"physical-inputs.json").read_text())
 need(manifest["model"]=="B2-T8-W16-H2-I32-V32-L2-SGD","profile")
 for e in manifest["files"]:
  p=root/e["path"];need(p.is_file() and p.stat().st_size==e["bytes"] and sha(p)==e["sha256"],"missing/changed asset "+e["path"])
 return manifest
def verify(root=ROOT):
 m=check_assets(root)
 # Import only after source identities are checked. No CUDA calls on import.
 from gpu_backend import PINNED
 from pinned_softmax_adapter import verify_inputs
 from oracle import DATA_SHA,data
 from gemm_bridge import PROVENANCE
 for n,h in PINNED.items():need(sha(root/"inputs/elt"/n)==h,"mode hash")
 soft,prov=verify_inputs(root/"inputs/softmax")
 need(len(soft)==12 and sha(root/"data_rebuild/data.npz")==DATA_SHA,"frozen data")
 data(root/"data_rebuild/data.npz")
 return {"ready_for_physical_admission":True,"gpu_executed":False,"input_images":len(PINNED)+len(soft),"physical_manifest_sha256":sha(root/"physical-inputs.json"),"gemm":PROVENANCE,"softmax":prov}
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--run-physical-gpu",action="store_true")
 p.add_argument("--out",type=Path);p.add_argument("--full",action="store_true");p.add_argument("--preflight-report",type=Path)
 a=p.parse_args();r=verify();print(json.dumps(r,indent=2))
 if not a.run_physical_gpu:return
 need(a.out is not None and not a.out.exists(),"fresh output directory required")
 # This flag does not itself grant a GPU lease, authorization, budget, or device.
 # Caller must independently verify idle sm75, training dependencies, headroom.
 if a.full:
  need(a.preflight_report is not None,"full pilot requires previously passing exact first-step report")
  s=json.loads(a.preflight_report.read_text())
  need(s["data_sha256"]=="48fec69d454170857a3e3af4f5fe2af84ad5b636f8e4da1f5888695e4684d432" and s["gemm_provider_sha256"]==sha(ROOT/"gemm_bridge.py") and s["seeds"]==[97021,97022,97023],"preflight provenance mismatch")
  need(len(s["initial_gates"])==3 and all(v["passed"] for v in s["initial_gates"]) and not s.get("error") and not s.get("cleanup_error"),"preflight failed")
  # Full pilot also reruns same-state gate before updates.
 cmd=[sys.executable,str(ROOT/"train_gpu.py"),"--data",str(ROOT/"data_rebuild/data.npz"),"--elt-dir",str(ROOT/"inputs/elt"),"--softmax-dir",str(ROOT/"inputs/softmax"),"--gemm-provider",str(ROOT/"gemm_bridge.py"),"--gemm-sha256",sha(ROOT/"gemm_bridge.py"),"--out",str(a.out),"--steps","16","--seeds","97021","97022","97023","--run-physical-gpu"]
 if not a.full:cmd.append("--preflight-only")
 subprocess.run(cmd,check=True,cwd=ROOT)
if __name__=="__main__":main()
