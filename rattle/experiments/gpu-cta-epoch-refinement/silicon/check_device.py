"""Python 3 standard library. Run once on an idle GPU with --device, or use --cpu."""
import argparse
import ctypes as C
from datetime import datetime, timezone
import hashlib
import json
import sys

PTX = b""".version 7.0
.target sm_75
.address_size 64

.visible .entry exchange(.param .u64 output_ptr)
.reqntid 256, 1, 1
{
    .reg .pred %keep;
    .reg .u32 %a<11>;
    .reg .u64 %p<3>;
    .shared .align 4 .b32 words[256];

    ld.param.u64 %p0, [output_ptr];
    mov.u32 %a0, %tid.x;
    mov.u32 %a1, %ctaid.x;
    mov.u32 %a2, words;
    mad.lo.u32 %a3, %a0, 4, %a2;
    add.u32 %a4, %a0, 33;
    and.b32 %a4, %a4, 255;
    mad.lo.u32 %a5, %a4, 4, %a2;
    mov.u32 %a6, 0;
epoch:
    mad.lo.u32 %a7, %a6, 64, %a1;
    mad.lo.u32 %a8, %a7, 256, %a0;
    st.volatile.shared.u32 [%a3], %a8;
    bar.sync 0;
    ld.volatile.shared.u32 %a9, [%a5];
    mul.wide.u32 %p1, %a8, 4;
    add.u64 %p2, %p0, %p1;
    st.global.u32 [%p2], %a9;
    bar.sync 0;
    add.u32 %a6, %a6, 1;
    setp.lt.u32 %keep, %a6, 8;
    @%keep bra epoch;
    ret;
}
"""
BLOCKS, THREADS, EPOCHS = 64, 256, 8
N = BLOCKS * THREADS * EPOCHS
GUARD = 64
SENTINEL = 0xdeadbeef
Buffer = C.c_uint32 * (N + 2 * GUARD)
sha = lambda x: hashlib.sha256(x).hexdigest()


def oracle():
    # Independent producer-to-consumer map. A producer p feeds consumer p - 33.
    ref = Buffer()
    for j in range(len(ref)):
        ref[j] = SENTINEL
    for producer in range(N):
        row, p = divmod(producer, 256)
        out = GUARD + row * 256 + (p - 33) % 256
        if ref[out] != SENTINEL:
            raise ValueError("two producers feeding one output")
        ref[out] = producer
    if SENTINEL in ref[GUARD:-GUARD]:
        raise ValueError("incomplete reference")
    return ref


def replay():
    result = Buffer(*([SENTINEL] * (N + 2 * GUARD)))
    for block in reversed(range(BLOCKS)):
        smem = [0] * THREADS
        for epoch in range(EPOCHS):
            base = ((epoch << 6) + block) << 8
            for t in reversed(range(THREADS)):
                smem[t] = base + t
            for t in range(THREADS):
                result[GUARD + base + t] = smem[(t + 33) & 255]
    return result


def device(run):
    drv = (C.WinDLL("nvcuda.dll") if sys.platform == "win32"
           else C.CDLL("libcuda.so.1"))

    def call(name, *args):
        rc = getattr(drv, "cu" + name)(*args)
        if rc:
            raise RuntimeError(f"cu{name} returned CUDA error {rc}")

    call("Init", 0)
    dev, version = C.c_int(), C.c_int()
    call("DeviceGet", C.byref(dev), 0)
    name = C.create_string_buffer(256)
    call("DeviceGetName", name, len(name), dev)
    call("DriverGetVersion", C.byref(version))
    for key, attr in [("warp_size", 10), ("sm_count", 16), ("cc_major", 75), ("cc_minor", 76)]:
        value = C.c_int()
        call("DeviceGetAttribute", C.byref(value), attr, dev)
        run[key] = value.value
    run.update(gpu=name.value.decode(), cuda_driver_api=version.value)
    if run["warp_size"] != 32 or (run["cc_major"], run["cc_minor"]) < (7, 5):
        raise RuntimeError("requires sm_75 or newer and 32-thread warps")
    result = Buffer()
    ctx, mod, func = C.c_void_p(), C.c_void_p(), C.c_void_p()
    ptr = C.c_uint64()
    call("DevicePrimaryCtxRetain", C.byref(ctx), dev)
    try:
        call("CtxSetCurrent", ctx)
        call("ModuleLoadData", C.byref(mod), C.c_char_p(PTX))
        call("ModuleGetFunction", C.byref(func), mod, b"exchange")
        call("MemAlloc_v2", C.byref(ptr), C.c_size_t(C.sizeof(result)))
        call("MemsetD32_v2", ptr, C.c_uint32(SENTINEL), C.c_size_t(len(result)))
        output = C.c_uint64(ptr.value + GUARD * 4)
        argv = (C.c_void_p * 1)(C.addressof(output))
        call("LaunchKernel", func, BLOCKS, 1, 1, THREADS, 1, 1, 0, None, argv, None)
        call("CtxSynchronize")
        call("MemcpyDtoH_v2", result, ptr, C.c_size_t(C.sizeof(result)))
    finally:
        if ptr.value:
            call("MemFree_v2", ptr)
        if mod.value:
            call("ModuleUnload", mod)
        call("CtxSetCurrent", None)
        call("DevicePrimaryCtxRelease_v2", dev)
    return result


def compare(buf, ref):
    data = bytes(buf)[4 * GUARD:-4 * GUARD]
    return dict(payload_sha256=sha(data),
                mismatches=sum(buf[j] != ref[j] for j in range(GUARD, GUARD + N)),
                guard_mismatches=sum(v != SENTINEL for v in buf[:GUARD] + buf[-GUARD:]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_mutually_exclusive_group(required=True)
    opts.add_argument("--device", action="store_true")
    opts.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    if sys.byteorder != "little" or C.sizeof(C.c_void_p) != 8:
        raise RuntimeError("requires little-endian 64-bit host")
    ref = oracle()
    run = dict(mode="cuda" if args.device else "cpu-replay", ptx_sha256=sha(PTX),
               utc=datetime.now(timezone.utc).isoformat(), ctas=BLOCKS,
               threads_per_cta=THREADS, epochs=EPOCHS, words=N,
               guard_words=GUARD * 2, expected_sha256=compare(ref, ref)["payload_sha256"])
    result = device(run) if args.device else replay()
    run.update(compare(result, ref))
    # Check observable failure modes on a private, modified host copy.
    changed = Buffer.from_buffer_copy(result)
    changed[GUARD + 10] = SENTINEL
    changed[GUARD + 256] ^= 1
    changed[GUARD + N - 1] ^= 1 << 14
    changed[0] = changed[-1] = 0
    negatives = compare(changed, ref)
    run.update(mutated_payload_errors=negatives["mismatches"],
               mutated_guard_errors=negatives["guard_mismatches"])
    run["pass"] = (run["mismatches"] == run["guard_mismatches"] == 0
                   and run["payload_sha256"] == run["expected_sha256"]
                   and run["mutated_payload_errors"] == 3 and run["mutated_guard_errors"] == 2)
    print(json.dumps(run, sort_keys=True))
    if not run["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
