"""Check recorded run consistency offline. This does not authenticate GPU activity."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import check_device
import probe_smid

HERE = Path(__file__).resolve().parent
N = 8 * 64 * 256


def validate(baseline, profile):
    values = ((i & ~255) + ((i + 33) % 256) for i in range(N))
    digest = hashlib.sha256(struct.pack(f"<{N}I", *values)).hexdigest()
    for run, mode, kernel, guard_words in [
        (baseline, "cuda", check_device.PTX, 128),
        (profile, "cuda-smid", probe_smid.instrument(check_device), 192),
    ]:
        required = dict(gpu="NVIDIA GeForce RTX 2060", cc_major=7, cc_minor=5,
                        warp_size=32, sm_count=30, driver="610.88", cuda_driver_api=13030,
                        mode=mode, epochs=8, ctas=64, threads_per_cta=256, words=N,
                        guard_words=guard_words, guard_mismatches=0, mismatches=0,
                        payload_sha256=digest, ptx_sha256=hashlib.sha256(kernel).hexdigest(),
                        exit_code=0)
        if run.get("pass") is not True:
            raise ValueError("failed execution")
        for key, value in required.items():
            if run.get(key) != value or type(run[key]) is not type(value):
                raise ValueError("unexpected " + key)
    if (baseline["expected_sha256"] != digest or baseline["mutated_payload_errors"] != 3
            or baseline["mutated_guard_errors"] != 2):
        raise ValueError("baseline reference or controls")
    counts = profile["samples_by_smid"]
    if (set(counts) != {str(i) for i in range(30)} or profile["distinct_smid"] != 30
            or any(type(v) is not int or v <= 0 for v in counts.values())
            or sum(counts.values()) != N):
        raise ValueError("inconsistent SM histogram")
    return digest


if __name__ == "__main__":
    pair = [json.loads((HERE / name).read_text(encoding="utf8"))
            for name in ("rtx2060.json", "rtx2060_smid.json")]
    result = validate(*pair)
    mutations = [(0, "mode", "cpu-replay"), (0, "ptx_sha256", "0" * 64),
                 (0, "guard_mismatches", 1), (0, "mutated_payload_errors", 2),
                 (1, "ptx_sha256", pair[0]["ptx_sha256"]),
                 (1, "payload_sha256", "0" * 64), (1, "distinct_smid", 29),
                 (1, "samples_by_smid", dict(pair[1]["samples_by_smid"], **{"0": 0}))]
    for which, key, bad in mutations:
        modified = deepcopy(pair)
        modified[which][key] = bad
        try:
            validate(*modified)
        except ValueError:
            continue
        raise ValueError("accepted false receipt field " + key)
    print(f"2 consistent receipts, {len(mutations)} false variants rejected, payload {result}")
