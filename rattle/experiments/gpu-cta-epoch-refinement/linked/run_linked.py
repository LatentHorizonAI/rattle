"""Link PTX, hash the resulting cubin, load that image and run one exchange."""
import argparse
import ctypes as C
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib
import base64

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "silicon"))
from check_device import PTX, Buffer, BLOCKS, THREADS, EPOCHS, GUARD, SENTINEL, N, sha, oracle, compare


def text_section(image):
    if image[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", image, 18)[0] != 190:
        raise ValueError("not a little-endian 64-bit CUDA ELF")
    offset, = struct.unpack_from("<Q", image, 40)
    size, count, index = struct.unpack_from("<HHH", image, 58)
    if size != 64 or index >= count or offset + count * size > len(image):
        raise ValueError("section table")
    secs = [struct.unpack_from("<IIQQQQIIQQ", image, offset + i * size) for i in range(count)]
    def body(section):
        start, length = section[4:6]
        if start + length > len(image):
            raise ValueError("section overflow")
        return image[start:start+length]
    strings = body(secs[index])
    selected = [s for s in secs if strings[s[0]:].split(b"\x00", 1)[0] == b".text.exchange"]
    if len(selected) != 1 or selected[0][1] != 1 or not selected[0][2] & 4:
        raise ValueError("missing unique executable section")
    return body(selected[0])


def execute(export):
    ref = oracle()
    run = dict(mode="cuda-linked", ptx_sha256=sha(PTX),
               utc=datetime.now(timezone.utc).isoformat(), ctas=BLOCKS,
               threads_per_cta=THREADS, epochs=EPOCHS, words=N,
               guard_words=GUARD * 2, expected_sha256=compare(ref, ref)["payload_sha256"])
    drv = C.WinDLL("nvcuda.dll") if sys.platform == "win32" else C.CDLL("libcuda.so.1")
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
    run.update(gpu=name.value.decode(), cuda_driver_api=version.value)
    result = Buffer()
    ctx, mod, func = C.c_void_p(), C.c_void_p(), C.c_void_p()
    ptr = C.c_uint64()
    link, cubin, length = C.c_void_p(), C.c_void_p(), C.c_size_t()
    call("DevicePrimaryCtxRetain", C.byref(ctx), dev)
    try:
        call("CtxSetCurrent", ctx)
        call("LinkCreate_v2", 0, None, None, C.byref(link))
        src = C.create_string_buffer(PTX)
        call("LinkAddData_v2", link, 1, src, C.c_size_t(C.sizeof(src)), b"exchange.ptx", 0, None, None)
        call("LinkComplete", link, C.byref(cubin), C.byref(length))
        image = C.string_at(cubin, length.value)
        code = text_section(image)
        run.update(cubin_sha256=sha(image), cubin_bytes=len(image),
                   text_exchange_sha256=sha(code), text_exchange_bytes=len(code))
        call("ModuleLoadData", C.byref(mod), cubin)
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
        if link.value:
            call("LinkDestroy", link)
        call("CtxSetCurrent", None)
        call("DevicePrimaryCtxRelease_v2", dev)
    run.update(compare(result, ref))
    run["pass"] = (run["mismatches"] == run["guard_mismatches"] == 0
                   and run["payload_sha256"] == run["expected_sha256"])
    print(json.dumps(run, sort_keys=True))
    if not run["pass"]:
        raise SystemExit(1)
    if export:
        print("ELF-ZLIB " + base64.b64encode(zlib.compress(image)).decode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="also print compressed cubin")
    execute(parser.parse_args().export)
