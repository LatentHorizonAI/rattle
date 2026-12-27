"""Separate diagnostic PTX variant. Run only on an idle CUDA device."""
from collections import Counter
import ctypes
import datetime as dt
import json
import sys


def instrument(base):
    # Store one %smid sample in a second array, separated by a full red zone.
    store = b"    st.global.u32 [%p2], %a9;"
    if base.PTX.count(store) != 1:
        raise ValueError("unexpected baseline PTX")
    displacement = (base.N + base.GUARD) * 4
    extra = (b"\n    mov.u32 %a10, %smid;\n"
             + f"    st.global.u32 [%p2+{displacement}], %a10;".encode())
    return base.PTX.replace(store, store + extra)


def probe(base):
    if sys.byteorder != "little" or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError("requires little-endian 64-bit host")
    n, guard = base.N, base.GUARD
    ref = base.oracle()
    ptx = instrument(base)
    run = dict(mode="cuda-smid", ptx_sha256=base.sha(ptx),
               utc=dt.datetime.now(dt.timezone.utc).isoformat(),
               words=n, guard_words=3*guard, ctas=base.BLOCKS,
               threads_per_cta=base.THREADS, epochs=base.EPOCHS)
    # Reuse the single-parameter launcher in a standalone process.
    old = base.PTX, base.Buffer
    try:
        base.PTX = ptx
        base.Buffer = ctypes.c_uint32 * (2*n + 3*guard)
        raw = base.device(run)
    finally:
        base.PTX, base.Buffer = old
    payload = base.Buffer.from_buffer_copy(raw)
    run.update(base.compare(payload, ref))
    run["guard_mismatches"] += sum(v != base.SENTINEL for v in raw[-guard:])
    counts = Counter(raw[n+2*guard:-guard])
    run.update(distinct_smid=len(counts), samples_by_smid=dict(counts))
    run["pass"] = (run["mismatches"] == run["guard_mismatches"] == 0
                   and base.SENTINEL not in counts and sum(counts.values()) == n
                   and 0 < len(counts) <= run["sm_count"])
    print(json.dumps(run, sort_keys=True))
    if not run["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    import check_device
    probe(check_device)
