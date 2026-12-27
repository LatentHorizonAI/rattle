#!/usr/bin/env python3
"""Reads receipts/v2/w01_extras_check.txt (the verifier's w01 theory checked with the unchanged extras modules)
and writes receipts/v2/w01_extras.json. usage: python3 -I parse_w01.py"""
import json, re
R = "/mnt/geth-vol1/cc-gpu-machine-model-20261227/m6-memmodel/receipts/v2"
log = open(R + "/w01_extras_check.txt", encoding="utf-8", errors="replace").read()
lines = log.splitlines()
mods = {}
for l in lines:
    mm = re.match(r"^src/(\w+)\.antt: (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes", l)
    if mm:
        mods[mm.group(1)] = dict(admitted=int(mm.group(2)), rejected=int(mm.group(3)), holes=int(mm.group(4)))
errs = [l for l in lines if re.match(r"^src/\w+\.antt:\d+:\d+: ", l)]
direct = []
for l in errs:
    mm = re.match(r"^src/(\w+)\.antt:\d+:\d+: (\w+): in `([^`]+)`", l)
    if mm and mm.group(2) != "DependsOnUnadmitted":
        direct.append(dict(module=mm.group(1), kind=mm.group(2), theorem=mm.group(3), line=l[:400]))
rc = [l for l in lines if l.startswith("ANTT_CHECK_RC=")]
shas = dict(re.findall(r"^(src/\S+|verify/mutants/w01/GpuMemoryModel\.antt): ([0-9a-f]{64})", log, re.M))
res = dict(agent="cc-opus55-gpu-mm-f6",
           what="verify/mutants/w01 (Coherence replaced by a duplicate of Causality-fr in AxiomsM and the checker) with the unchanged extras modules",
           theory_is_w01=shas.get("src/GpuMemoryModel.antt") == shas.get("verify/mutants/w01/GpuMemoryModel.antt"),
           sha256=shas, modules=mods, rc=rc[-1] if rc else None,
           status="REJECTED" if (rc and rc[-1] != "ANTT_CHECK_RC=0" and direct) else "NOT REJECTED",
           rejected_directly=direct, dependents_not_checked=[l[:300] for l in errs if "DependsOnUnadmitted" in l])
json.dump(res, open(R + "/w01_extras.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(res["status"], res["rc"], mods, [d["theorem"] for d in direct])
