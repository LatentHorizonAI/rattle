# Split the native-test case count of receipts/native_test.json into checks that call the compiled .so and
# checks that only run test_native.py's own Python simulators (review item: report them separately).
# Reads the frozen receipt and the frozen test_native.py; writes only the JSON given as argv[1].
# The classification is derived from the source: the block of code ending at each record("NAME", ...) call is
# scanned for calls of the ctypes bindings c_arrive, c_released, c_valid_count, c_valid_id, c_blocks, c_pair_race.
import sys, re, json, hashlib, pathlib
M = pathlib.Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier")
rec = json.loads((M / "receipts/native_test.json").read_text())
src = (M / "test_native.py").read_text()
calls = re.compile(r"\bc_(arrive|released|valid_count|valid_id|blocks|pair_race)\(")
blocks, last = {}, 0
for m in re.finditer(r'record\("([a-z_0-9]+)"', src):
    if m.start() < src.find("def record"):           # skip the definition itself
        continue
    if "def record" in src[last:m.start()]:
        last = src.find("\n", src.find("def record")) + 1
    blocks[m.group(1)] = sorted(set(calls.findall(src[last:m.start()])))
    last = m.end()
split = {"calls_so": {}, "simulator_only": {}}
for name, c in rec["checks"].items():
    if "cases" not in c:
        continue
    used = blocks.get(name)
    kind = "calls_so" if used else "simulator_only"
    split[kind][name] = {"cases": c["cases"], "mismatches": c["mismatches"], "exports_called": used or []}
tot = {k: sum(v["cases"] for v in d.values()) for k, d in split.items()}
out = {"schema": "m4-barrier.native_case_split.v1",
       "receipt": "receipts/native_test.json", "receipt_sha256": hashlib.sha256((M / "receipts/native_test.json").read_bytes()).hexdigest(),
       "script": "test_native.py", "script_sha256": hashlib.sha256((M / "test_native.py").read_bytes()).hexdigest(),
       "library_sha256": rec["library_sha256"], "split": split,
       "cases_calling_so": tot["calls_so"], "cases_simulator_only": tot["simulator_only"],
       "total_cases": rec["total_cases"], "sums_match": tot["calls_so"] + tot["simulator_only"] == rec["total_cases"],
       "mismatches_total": rec["total_mismatches"],
       "notes": ["named_barriers keeps the 16 barrier states in the Python harness and calls the single-barrier "
                 "gpu_mm_barrier_arrive export for each arrival; the oracle has no barrier-id input.",
                 "pair_race_dynamic calls gpu_mm_barrier_pair_race to pick the phases, then compares two schedules "
                 "with the Python phase simulator.",
                 "racy_phases_informational has no case count and is not part of total_cases."]}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(json.dumps({k: out[k] for k in ("cases_calling_so", "cases_simulator_only", "total_cases", "sums_match")}),
      {k: sorted(v) for k, v in split.items()})
