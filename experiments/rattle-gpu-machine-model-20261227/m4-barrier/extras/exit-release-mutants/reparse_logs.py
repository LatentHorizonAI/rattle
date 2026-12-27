# Re-derive the error fields of receipts/v2/extras_mutants.json from the saved per-mutant logs (mNN/check.txt).
# The run (make_and_run.py run) took the first log line containing "error", which is the library summary line;
# this script records instead the first diagnostic line of src/ExitRelease.antt, the declaration it names, and
# whether that is the mutated theorem. The raw run receipt is kept as receipts/v2/extras_mutants_raw.json.
import re, json, pathlib
M = pathlib.Path("/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier")
raw = json.loads((M / "receipts/v2/extras_mutants_raw.json").read_text())
diag = re.compile(r"^src/ExitRelease\.antt:(\d+):(\d+): ([A-Za-z]+): (.*)$")
for r in raw["mutants"]:
    log = pathlib.Path(r["log"]).read_text().splitlines()
    first = next((l for l in log if diag.match(l) and "DependsOnUnadmitted" not in l), None)
    m = diag.match(first) if first else None
    named = re.search(r"in `([A-Za-z0-9_']+)`", first or "")
    summ = next((l for l in log if l.startswith("src/ExitRelease.antt:") and "declaration(s) admitted" in l), "")
    r["first_error_line"] = (first or "")[:400]
    r["error_kind"] = m.group(3) if m else None
    r["error_at"] = f"src/ExitRelease.antt:{m.group(1)}:{m.group(2)}" if m else None
    r["failing_declaration"] = named.group(1) if named else None
    r["fails_in_mutated_theorem"] = (named.group(1) == r["theorem"]) if named else False
    r["module_summary"] = summ.split(";")[0]
raw["first_error_line_source"] = "re-derived from each mutant's check.txt by extras/exit-release-mutants/reparse_logs.py"
raw["all_fail_in_mutated_theorem"] = all(r["fails_in_mutated_theorem"] for r in raw["mutants"])
(M / "receipts/v2/extras_mutants.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False))
for r in raw["mutants"]:
    print(r["id"], r["exit_code"], r["theorem"], r["failing_declaration"], r["error_kind"], r["error_at"], r["module_summary"][-45:])
print("all_rejected", raw["all_rejected"], "all_fail_in_mutated_theorem", raw["all_fail_in_mutated_theorem"])
