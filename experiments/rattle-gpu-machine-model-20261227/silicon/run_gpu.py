#!/usr/bin/env python3
"""run_gpu.py -- M7 silicon conformance harness: run T1..T7 on one sm_75 GPU.

One command (stdlib only, Python >= 3.8, no installs):
    python3 -I -B run_gpu.py                      # all tests, profile 'full', CUDA driver API
    python3 -I -B run_gpu.py --tests T1,T5        # a subset
Every run creates a NEW folder <root>/<run_id>/ (os.mkdir: an existing folder is never reused or
overwritten) holding receipt.json, run_meta.json, kernels/*.ptx (exact PTX loaded), tests/*.json
(per-test records: JIT logs, launch configurations, timings, CUDA errors), raw/*.bin.z (raw device
outputs, zlib) and transfer.tar.xz (compact pack for copying back to review host; checked there by
check_results.py).

Safety: every test runs in its own worker process with a hard timeout (the process is killed,
which destroys its CUDA context); every launch is waited for by polling an event with a deadline;
no kernel contains an unbounded loop or a divergent barrier (see kernels.py); total device
memory stays far below 1 GB; the whole run is budgeted to < 10 minutes.
Backends: 'cuda' (libcuda.so.1 via ctypes; the only one that produces conformance evidence) and
'interp' (ptx_interp.py, for testing the harness on a machine without a GPU).
"""
import argparse
import array
import collections
import ctypes
import io
import json
import lzma
import os
import platform
import socket
import struct
import subprocess
import sys
import tarfile
import time
import traceback
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402
import kernels as K  # noqa: E402

VERSION = 'm7-silicon-1.0'
DEFAULT_ROOT = '/tmp/cc-gpu-mm-silicon/results'
TEST_TIMEOUT_S = {'INFO': 90, 'T1': 120, 'T2': 60, 'T3': 60, 'T4': 90, 'T5': 240, 'T6': 60, 'T7': 60}
GLOBAL_BUDGET_S = 540     # hard cap of the GPU phase (9 min): per-test timeouts are clipped to what is left
LAUNCH_TIMEOUT_S = 30.0
M32 = R.M32
SCRIPT_FILES = ['run_gpu.py', 'silicon_ref.py', 'kernels.py', 'ptx_interp.py', 'check_results.py',
                'selftest.py', 'litmus_catalogue.json']


def utcnow():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def file_sha(path):
    try:
        with open(path, 'rb') as f:
            return R.sha256(f.read())
    except OSError:
        return None


def write_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


# =========================================================================== CUDA driver API backend
class CudaError(Exception):
    pass


class KernelTimeout(Exception):
    pass


CU_DEVICE_ATTRS = {
    'max_threads_per_block': 1, 'max_shared_per_block': 8, 'warp_size': 10, 'regs_per_block': 12,
    'clock_rate_khz': 13, 'sm_count': 16, 'kernel_exec_timeout': 17, 'integrated': 18, 'compute_mode': 20,
    'concurrent_kernels': 31, 'ecc_enabled': 32, 'pci_bus_id': 33, 'pci_device_id': 34,
    'memory_clock_rate_khz': 36, 'global_memory_bus_width': 37, 'l2_cache_size': 38,
    'max_threads_per_sm': 39, 'pci_domain_id': 50, 'cc_major': 75, 'cc_minor': 76,
    'max_shared_per_sm': 81, 'max_regs_per_sm': 82, 'max_blocks_per_sm': 106}
CU_FUNC_ATTRS = {'max_threads': 0, 'shared_bytes': 1, 'const_bytes': 2, 'local_bytes': 3, 'num_regs': 4,
                 'ptx_version': 5, 'binary_version': 6}


class CudaDevice(object):
    backend = 'cuda'

    def __init__(self, ordinal=0, libname='libcuda.so.1'):
        c = ctypes
        self.lib = c.CDLL(libname)
        L = self.lib
        vp, ci, cu, sz, ull = c.c_void_p, c.c_int, c.c_uint, c.c_size_t, c.c_ulonglong

        def P(name, args):
            f = getattr(L, name)
            f.restype = ci
            f.argtypes = args
            return f
        self.cuInit = P('cuInit', [cu])
        self.cuDriverGetVersion = P('cuDriverGetVersion', [c.POINTER(ci)])
        self.cuDeviceGetCount = P('cuDeviceGetCount', [c.POINTER(ci)])
        self.cuDeviceGet = P('cuDeviceGet', [c.POINTER(ci), ci])
        self.cuDeviceGetName = P('cuDeviceGetName', [c.c_char_p, ci, ci])
        self.cuDeviceGetAttribute = P('cuDeviceGetAttribute', [c.POINTER(ci), ci, ci])
        self.cuDeviceTotalMem = P('cuDeviceTotalMem_v2', [c.POINTER(sz), ci])
        self.cuDeviceGetUuid = P('cuDeviceGetUuid', [c.c_char_p, ci])
        self.cuCtxCreate = P('cuCtxCreate_v2', [c.POINTER(vp), cu, ci])
        self.cuCtxDestroy = P('cuCtxDestroy_v2', [vp])
        self.cuCtxSynchronize = P('cuCtxSynchronize', [])
        self.cuMemAlloc = P('cuMemAlloc_v2', [c.POINTER(ull), sz])
        self.cuMemFree = P('cuMemFree_v2', [ull])
        self.cuMemcpyHtoD = P('cuMemcpyHtoD_v2', [ull, vp, sz])
        self.cuMemcpyDtoH = P('cuMemcpyDtoH_v2', [vp, ull, sz])
        self.cuMemsetD32 = P('cuMemsetD32_v2', [ull, cu, sz])
        self.cuMemsetD8 = P('cuMemsetD8_v2', [ull, c.c_ubyte, sz])
        self.cuMemGetInfo = P('cuMemGetInfo_v2', [c.POINTER(sz), c.POINTER(sz)])
        self.cuModuleLoadDataEx = P('cuModuleLoadDataEx', [c.POINTER(vp), vp, cu, c.POINTER(ci), c.POINTER(vp)])
        self.cuModuleGetFunction = P('cuModuleGetFunction', [c.POINTER(vp), vp, c.c_char_p])
        self.cuModuleUnload = P('cuModuleUnload', [vp])
        self.cuFuncGetAttribute = P('cuFuncGetAttribute', [c.POINTER(ci), ci, vp])
        self.cuLaunchKernel = P('cuLaunchKernel', [vp, cu, cu, cu, cu, cu, cu, cu, vp, c.POINTER(vp), c.POINTER(vp)])
        self.cuEventCreate = P('cuEventCreate', [c.POINTER(vp), cu])
        self.cuEventRecord = P('cuEventRecord', [vp, vp])
        self.cuEventQuery = P('cuEventQuery', [vp])
        self.cuEventElapsedTime = P('cuEventElapsedTime', [c.POINTER(c.c_float), vp, vp])
        self.cuEventDestroy = P('cuEventDestroy_v2', [vp])
        self.cuGetErrorName = P('cuGetErrorName', [ci, c.POINTER(c.c_char_p)])
        self.cuGetErrorString = P('cuGetErrorString', [ci, c.POINTER(c.c_char_p)])
        self.ctx = None
        self.check(self.cuInit(0), 'cuInit')
        n = ci()
        self.check(self.cuDeviceGetCount(c.byref(n)), 'cuDeviceGetCount')
        if ordinal >= n.value:
            raise CudaError('device ordinal %d not present (%d devices)' % (ordinal, n.value))
        d = ci()
        self.check(self.cuDeviceGet(c.byref(d), ordinal), 'cuDeviceGet')
        self.dev = d.value
        ctx = vp()
        self.check(self.cuCtxCreate(c.byref(ctx), 0, self.dev), 'cuCtxCreate_v2')
        self.ctx = ctx
        self.ev0, self.ev1 = vp(), vp()
        self.check(self.cuEventCreate(c.byref(self.ev0), 0), 'cuEventCreate')
        self.check(self.cuEventCreate(c.byref(self.ev1), 0), 'cuEventCreate')
        self.info = self._info(ordinal, n.value)

    def errname(self, res):
        p = ctypes.c_char_p()
        nm = 'CUresult_%d' % res
        st = ''
        try:
            if self.cuGetErrorName(res, ctypes.byref(p)) == 0 and p.value:
                nm = p.value.decode(errors='replace')
            if self.cuGetErrorString(res, ctypes.byref(p)) == 0 and p.value:
                st = p.value.decode(errors='replace')
        except Exception:
            pass
        return nm, st

    def check(self, res, what):
        if res != 0:
            nm, st = self.errname(res)
            raise CudaError('%s failed: %s (%d) %s' % (what, nm, res, st))

    def _info(self, ordinal, count):
        c = ctypes
        buf = c.create_string_buffer(256)
        self.check(self.cuDeviceGetName(buf, 256, self.dev), 'cuDeviceGetName')
        info = {'backend': 'cuda', 'ordinal': ordinal, 'device_count': count,
                'name': buf.value.decode(errors='replace')}
        v = c.c_int()
        self.check(self.cuDriverGetVersion(c.byref(v)), 'cuDriverGetVersion')
        info['cuda_driver_api_version'] = v.value
        tm = c.c_size_t()
        if self.cuDeviceTotalMem(c.byref(tm), self.dev) == 0:
            info['total_mem_bytes'] = tm.value
        ub = c.create_string_buffer(16)
        if self.cuDeviceGetUuid(ub, self.dev) == 0:
            info['uuid'] = ub.raw[:16].hex()
        attrs = {}
        for k, a in sorted(CU_DEVICE_ATTRS.items()):
            r = self.cuDeviceGetAttribute(c.byref(v), a, self.dev)
            attrs[k] = v.value if r == 0 else 'error %d' % r
        info['attributes'] = attrs
        info['compute_capability'] = [attrs.get('cc_major'), attrs.get('cc_minor')]
        info['sm_count'] = attrs.get('sm_count')
        fr, to = c.c_size_t(), c.c_size_t()
        if self.cuMemGetInfo(c.byref(fr), c.byref(to)) == 0:
            info['mem_free_bytes_at_start'] = fr.value
        return info

    def alloc(self, n):
        p = ctypes.c_ulonglong()
        self.check(self.cuMemAlloc(ctypes.byref(p), max(int(n), 4)), 'cuMemAlloc(%d)' % n)
        return p.value

    def free(self, ptr):
        self.check(self.cuMemFree(ptr), 'cuMemFree')

    def h2d(self, ptr, data):
        data = bytes(data)
        self.check(self.cuMemcpyHtoD(ptr, ctypes.c_char_p(data), len(data)), 'cuMemcpyHtoD')

    def d2h(self, ptr, n):
        buf = ctypes.create_string_buffer(n)
        self.check(self.cuMemcpyDtoH(buf, ptr, n), 'cuMemcpyDtoH')
        return buf.raw[:n]

    def memset32(self, ptr, value, count):
        self.check(self.cuMemsetD32(ptr, value & M32, count), 'cuMemsetD32')

    def memset8(self, ptr, value, count):
        self.check(self.cuMemsetD8(ptr, value & 0xFF, count), 'cuMemsetD8')

    def load_module(self, name, text):
        c = ctypes
        data = c.create_string_buffer(text.encode('ascii'))
        nlog = 1 << 16
        info, err = c.create_string_buffer(nlog), c.create_string_buffer(nlog)
        opts = (c.c_int * 6)(2, 3, 4, 5, 6, 12)   # WALL_TIME, INFO_LOG, INFO_SIZE, ERROR_LOG, ERROR_SIZE, VERBOSE
        vals = (c.c_void_p * 6)()
        vals[0] = None
        vals[1] = c.cast(info, c.c_void_p)
        vals[2] = nlog
        vals[3] = c.cast(err, c.c_void_p)
        vals[4] = nlog
        vals[5] = 1
        mod = c.c_void_p()
        t0 = time.time()
        res = self.cuModuleLoadDataEx(c.byref(mod), c.cast(data, c.c_void_p), 6, opts, vals)
        host_ms = (time.time() - t0) * 1000.0
        wall = struct.unpack('<f', c.string_at(c.addressof(vals), 4))[0]
        jit = {'info_log': info.value.decode(errors='replace'), 'error_log': err.value.decode(errors='replace'),
               'wall_ms': wall, 'host_ms': host_ms}
        if res != 0:
            nm, st = self.errname(res)
            raise CudaError('cuModuleLoadDataEx(%s) failed: %s (%d) %s\nJIT error log:\n%s'
                            % (name, nm, res, st, jit['error_log']))
        return mod, jit

    def function(self, mod, name):
        c = ctypes
        f = c.c_void_p()
        self.check(self.cuModuleGetFunction(c.byref(f), mod, name.encode()), 'cuModuleGetFunction(%s)' % name)
        attrs = {}
        v = c.c_int()
        for k, a in sorted(CU_FUNC_ATTRS.items()):
            r = self.cuFuncGetAttribute(c.byref(v), a, f)
            attrs[k] = v.value if r == 0 else 'error %d' % r
        return f, attrs

    def launch(self, fn, grid, block, args, label='', timeout_s=LAUNCH_TIMEOUT_S):
        c = ctypes
        holders = []
        ptrs = (c.c_void_p * max(1, len(args)))()
        for i, (ty, val) in enumerate(args):
            h = c.c_ulonglong(val) if ty == 'u64' else c.c_uint(val & M32)
            holders.append(h)
            ptrs[i] = c.cast(c.pointer(h), c.c_void_p)
        self.check(self.cuEventRecord(self.ev0, None), 'cuEventRecord')
        t0 = time.time()
        res = self.cuLaunchKernel(fn, grid[0], grid[1], grid[2], block[0], block[1], block[2], 0, None, ptrs, None)
        self.check(res, 'cuLaunchKernel(%s)' % label)
        self.check(self.cuEventRecord(self.ev1, None), 'cuEventRecord')
        deadline = t0 + timeout_s
        spins = 0
        while True:
            r = self.cuEventQuery(self.ev1)
            if r == 0:
                break
            if r != 600:    # CUDA_ERROR_NOT_READY
                self.check(r, 'kernel %s (cuEventQuery)' % label)
            if time.time() > deadline:
                raise KernelTimeout('kernel %s did not finish within %.1f s' % (label, timeout_s))
            spins += 1
            time.sleep(0 if spins < 200 else 0.0005)
        host_ms = (time.time() - t0) * 1000.0
        ms = c.c_float()
        gpu_ms = ms.value if self.cuEventElapsedTime(c.byref(ms), self.ev0, self.ev1) == 0 else None
        del holders
        return {'host_ms': round(host_ms, 3), 'gpu_ms': None if gpu_ms is None else round(gpu_ms, 4)}

    def close(self):
        if self.ctx is not None:
            try:
                self.cuCtxSynchronize()
                self.cuCtxDestroy(self.ctx)
            except Exception:
                pass
            self.ctx = None


def nvidia_smi_snapshot():
    out = {}
    q = ('name,driver_version,compute_cap,pci.bus_id,clocks.sm,clocks.mem,clocks.max.sm,clocks.max.mem,'
         'temperature.gpu,power.draw,pstate,clocks_throttle_reasons.active,memory.used,memory.total,'
         'utilization.gpu,persistence_mode,compute_mode')
    for key, args in (('gpu', ['--query-gpu=' + q, '--format=csv']),
                      ('apps', ['--query-compute-apps=pid,process_name,used_memory', '--format=csv'])):
        try:
            p = subprocess.run(['nvidia-smi'] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
            out[key] = p.stdout.decode(errors='replace').strip().splitlines()
            if p.returncode:
                out[key + '_rc'] = p.returncode
        except Exception as e:
            out[key] = 'unavailable: %r' % (e,)
    return out


def make_device(meta):
    if meta['backend'] == 'cuda':
        return CudaDevice(meta.get('ordinal', 0), meta.get('libcuda') or 'libcuda.so.1')
    if meta['backend'] == 'interp':
        import ptx_interp
        return ptx_interp.InterpDevice(nsm=meta.get('interp_nsm', 4), seed=meta['seed'] & 0xFFFFFFFF)
    raise ValueError('unknown backend %r' % meta['backend'])


# =========================================================================== per-test worker context
def split_entries(text):
    out = {}
    for part in text.split('.visible .entry ')[1:]:
        out[part.split('(', 1)[0]] = '.visible .entry ' + part
    return out


def entry_params(entry_text):
    import re
    head = entry_text.split(')', 1)[0]
    return re.findall(r'\.param \.(\w+) (\w+)', head)


class SmokeFailure(Exception):
    pass


class TestCtx(object):
    def __init__(self, dev, meta, run_dir, test):
        self.dev = dev
        self.meta = meta
        self.prof = R.profile(meta['profile'])
        self.seed = meta['seed']
        self.run_dir = run_dir
        self.test = test
        self.scale = float(meta.get('timeout_scale', 1.0))
        self.rec = {'test': test, 'status': 'running', 'started_utc': utcnow(), 'backend': meta['backend'],
                    'profile': meta['profile'], 'seed': self.seed, 'modules': {}, 'kernels': {},
                    'launches': [], 'launch_stats': {}, 'raw': {}, 'params': {}, 'errors': [], 'notes': []}
        self.kparams = {}
        self.allocs = []
        self._mods = None

    def path(self):
        return os.path.join(self.run_dir, 'tests', self.test + '.json')

    def flush(self):
        write_json(self.path(), self.rec)

    def module(self, key):
        if self._mods is None:
            self._mods = K.all_modules(self.prof, self.seed)
        text = self._mods[key]
        sha = R.sha256(text.encode())
        exp = self.meta['modules'][key]['sha256']
        if sha != exp:
            raise RuntimeError('PTX of module %s regenerated with sha256 %s != %s written by the driver' % (key, sha, exp))
        mod, jit = self.dev.load_module(key, text)
        ents = split_entries(text)
        self.rec['modules'][key] = {'sha256': sha, 'bytes': len(text), 'jit': jit,
                                    'entries': {n: R.sha256(t.encode()) for n, t in ents.items()}}
        for n, t in ents.items():
            self.kparams[n] = [ty for ty, _ in entry_params(t)]
        self.flush()
        return mod

    def function(self, mod, name):
        f, attrs = self.dev.function(mod, name)
        self.rec['kernels'][name] = attrs
        return (f, name)

    def launch(self, fk, grid, block, args, label, timeout_s=LAUNCH_TIMEOUT_S, record=True):
        f, name = fk
        types = [t for t, _ in args]
        if types != self.kparams.get(name):
            raise RuntimeError('launch %s: argument types %r do not match the PTX params %r of %s'
                               % (label, types, self.kparams.get(name), name))
        nthreads = block[0] * block[1] * block[2]
        if nthreads < 1 or nthreads > 1024 or grid[0] < 1 or grid[1] < 1 or grid[2] < 1:
            raise RuntimeError('launch %s: bad configuration %r %r' % (label, grid, block))
        info = self.dev.launch(f, tuple(grid), tuple(block), args, label=label, timeout_s=timeout_s * self.scale)
        st = self.rec['launch_stats'].setdefault(name, {'launches': 0, 'host_ms_sum': 0.0, 'gpu_ms_sum': 0.0,
                                                        'gpu_ms_max': 0.0})
        st['launches'] += 1
        st['host_ms_sum'] = round(st['host_ms_sum'] + (info.get('host_ms') or 0.0), 3)
        g = info.get('gpu_ms') or 0.0
        st['gpu_ms_sum'] = round(st['gpu_ms_sum'] + g, 4)
        st['gpu_ms_max'] = max(st['gpu_ms_max'], g)
        if record:
            ent = {'label': label, 'kernel': name, 'grid': list(grid), 'block': list(block),
                   'u32_args': [v & M32 for t, v in args if t == 'u32']}
            ent.update(info)
            self.rec['launches'].append(ent)
        return info

    def alloc(self, n):
        p = self.dev.alloc(n)
        self.allocs.append(p)
        return p

    def free(self, *ptrs):
        for p in ptrs:
            self.dev.free(p)
            self.allocs.remove(p)

    def free_all(self):
        for p in list(self.allocs):
            try:
                self.dev.free(p)
            except Exception:
                pass
        self.allocs = []

    def save_raw(self, name, data, pred=None, hint=None, transfer=True):
        data = bytes(data)
        rel = os.path.join('raw', name + '.bin.z')
        with open(os.path.join(self.run_dir, rel), 'wb') as f:
            f.write(zlib.compress(data, 6))
        self.rec['raw'][name] = {'bytes': len(data), 'sha256': R.sha256(data), 'file': rel, 'pred': pred,
                                 'hint': hint, 'transfer': transfer}

    def upload(self, data):
        data = bytes(data)
        p = self.alloc(len(data))
        self.dev.h2d(p, data)
        return p

    def sentinel(self, nwords, value=R.SENT):
        p = self.alloc(nwords * 4)
        self.dev.memset32(p, value, nwords)
        return p


# =========================================================================== the tests
def run_info(c):
    c.rec['device'] = c.dev.info
    mod = c.module('T7')
    fk = c.function(mod, 't7_sreg')
    cfg = ((2, 1, 1), (33, 1, 1))
    total = R.t7_total(cfg)
    out = c.sentinel(total * R.T7_WORDS)
    ctr = c.sentinel(4, 0)
    c.launch(fk, cfg[0], cfg[1], [('u64', out), ('u64', ctr), ('u32', total)], 'smoke_t7', timeout_s=20)
    got = R.bytes_u32(c.dev.d2h(out, total * 64))
    gctr = list(R.bytes_u32(c.dev.d2h(ctr, 16)))
    exp, ectr = R.t7_predict(cfg)
    exp = R.bytes_u32(exp)
    # pipeline smoke only: tid/ntid/ctaid/nctaid words (laneid etc. are T7's job, so a semantic deviation
    # there cannot abort the whole run)
    bad = sum(1 for i in range(len(exp)) if (i % 16) < 12 and got[i] != exp[i])
    ok = bad == 0 and gctr[:2] == list(R.bytes_u32(ectr))[:2]
    c.rec['smoke'] = {'ok': ok, 'config': cfg, 'mismatched_words': bad, 'ctr': gctr}
    c.free_all()
    if not ok:
        raise SmokeFailure('smoke kernel produced wrong special-register records (%d words, ctr %r)' % (bad, gctr))


def run_t1(c):
    mod = c.module('T1')
    B = c.prof['t1_block']
    for m in range(4):
        fk = c.function(mod, 't1_shfl_' + R.SHFL_MODES[m])
        warps = R.t1_warps(c.prof, m, c.seed)
        nw = len(warps)
        nl = nw * 32
        params = R.t1_params_bytes(warps)
        c.rec['params']['t1_bc_m%d_sha256' % m] = R.sha256(params)
        c.rec['params']['t1_nwarps_m%d' % m] = nw
        dbc = c.upload(params)
        dd = c.sentinel(nl, 0xDEADBEEF)
        dp = c.alloc(nl)
        c.dev.memset8(dp, 0xEE, nl)
        c.launch(fk, ((nl + B - 1) // B, 1, 1), (B, 1, 1),
                 [('u64', dbc), ('u64', dd), ('u64', dp), ('u32', R.t1_salt(m)), ('u32', nw)], 't1_%s' % R.SHFL_MODES[m])
        c.save_raw('t1_d_m%d' % m, c.dev.d2h(dd, nl * 4), pred={'kind': 't1_d', 'mode': m})
        c.save_raw('t1_p_m%d' % m, c.dev.d2h(dp, nl), pred={'kind': 't1_p', 'mode': m})
        c.free(dbc, dd, dp)
        c.flush()


def run_t2(c):
    cfgs, vals = R.t2_warps(c.prof, c.seed)
    na = c.prof['t2_warps_a']
    mod = c.module('T2')
    fk = c.function(mod, 't2_vote')
    B = c.prof['t2_block']
    for part, lo, hi in (('a', 0, na), ('b', na, len(cfgs))):
        cb = R.t2_cfg_bytes(cfgs[lo:hi])
        vb = R.t2_val_bytes(vals[lo:hi])
        nw = hi - lo
        nl = nw * 32
        c.rec['params']['t2_cfg_%s_sha256' % part] = R.sha256(cb)
        c.rec['params']['t2_val_%s_sha256' % part] = R.sha256(vb)
        dcfg, dval = c.upload(cb), c.upload(vb)
        dout = c.sentinel(nl * 8)
        c.launch(fk, ((nl + B - 1) // B, 1, 1), (B, 1, 1), [('u64', dcfg), ('u64', dval), ('u64', dout), ('u32', nw)],
                 't2_part_' + part)
        c.save_raw('t2_out_' + part, c.dev.d2h(dout, nl * 32), pred={'kind': 't2', 'part': part})
        c.free(dcfg, dval, dout)
        c.flush()


def run_t3(c):
    p = R.t3_plan(c.prof, c.seed)
    mod = c.module('T3')
    kpc, knm, klp, ksc = [c.function(mod, n) for n in ('t3_prodcons', 't3_named', 't3_loop', 't3_scan')]
    n = p['ctas']
    big = p['loop_ctas_big']
    din = c.upload(R.u32_bytes(R.t3_scan_inputs(p)))
    c.rec['params']['t3_plan'] = {k: v for k, v in p.items()}
    for L in range(p['launches']):
        out = c.sentinel(n * 256 * 4)
        c.launch(kpc, (n, 1, 1), (256, 1, 1), [('u64', out), ('u32', p['rounds']), ('u32', p['nchk']),
                                               ('u32', p['seed_pc'])], 't3_prodcons_L%d' % L)
        c.save_raw('t3_pc_L%d' % L, c.dev.d2h(out, n * 256 * 16), pred={'kind': 't3_pc'})
        c.dev.memset32(out, R.SENT, n * 256 * 4)
        c.launch(knm, (n, 1, 1), (256, 1, 1), [('u64', out), ('u32', p['named_iters']), ('u32', p['seed_nm'])],
                 't3_named_L%d' % L)
        c.save_raw('t3_nm_L%d' % L, c.dev.d2h(out, n * 256 * 16), pred={'kind': 't3_nm'})
        c.dev.memset32(out, R.SENT, n * 256 * 4)
        c.launch(klp, (n, 1, 1), (256, 1, 1), [('u64', out), ('u32', p['loop_iters']), ('u32', p['seed_lp'])],
                 't3_loop256_L%d' % L)
        c.save_raw('t3_lp256_L%d' % L, c.dev.d2h(out, n * 256 * 16), pred={'kind': 't3_lp', 'ntid': 256, 'ctas': n})
        c.free(out)
        out = c.sentinel(big * 1024 * 4)
        c.launch(klp, (big, 1, 1), (1024, 1, 1), [('u64', out), ('u32', p['loop_iters']), ('u32', p['seed_lp'])],
                 't3_loop1024_L%d' % L)
        c.save_raw('t3_lp1024_L%d' % L, c.dev.d2h(out, big * 1024 * 16),
                   pred={'kind': 't3_lp', 'ntid': 1024, 'ctas': big})
        c.free(out)
        dscan, dtot = c.sentinel(n * 256), c.sentinel(n)
        c.launch(ksc, (n, 1, 1), (256, 1, 1), [('u64', din), ('u64', dscan), ('u64', dtot)], 't3_scan_L%d' % L)
        c.save_raw('t3_scan_L%d' % L, c.dev.d2h(dscan, n * 256 * 4), pred={'kind': 't3_scan'})
        c.save_raw('t3_tot_L%d' % L, c.dev.d2h(dtot, n * 4), pred={'kind': 't3_tot'})
        c.free(dscan, dtot)
        c.flush()


def run_t4(c):
    p = R.t4_plan(c.prof, c.seed)
    mod = c.module('T4')
    kadd, kmm, kcas, klk = [c.function(mod, n) for n in ('t4_add', 't4_minmax', 't4_cas', 't4_lock')]
    B = p['block']
    c.rec['params']['t4_plan'] = {k: v for k, v in p.items() if not isinstance(v, list)}
    c.rec['params']['t4_chain_v_sha256'] = R.sha256(R.u32_bytes(p['chain_v']))
    c.rec['params']['t4_mm_v_sha256'] = R.sha256(R.u32_bytes(p['mm_v']))
    for L in range(p['launches']):
        ctr = c.upload(R.u32_bytes([0, 0, R.T4_CHAIN_INIT, 0]))
        tick = c.sentinel(p['add_n'])
        vin = c.upload(R.u32_bytes(p['chain_v']))
        old = c.sentinel(p['chain_n'])
        c.launch(kadd, (p['add_n'] // B, 1, 1), (B, 1, 1), [('u64', ctr), ('u64', tick), ('u64', vin), ('u64', old),
                                                            ('u32', p['add_n']), ('u32', p['chain_n'])], 't4_add_L%d' % L)
        c.save_raw('t4_tick_L%d' % L, c.dev.d2h(tick, p['add_n'] * 4), hint='delta4')
        c.save_raw('t4_old_L%d' % L, c.dev.d2h(old, p['chain_n'] * 4))
        c.save_raw('t4_ctr_L%d' % L, c.dev.d2h(ctr, 16))
        c.free(ctr, tick, vin, old)
        mm = c.upload(R.u32_bytes(R.T4_MM_INIT))
        vin = c.upload(R.u32_bytes(p['mm_v']))
        olds = c.sentinel(p['minmax_n'] * 4)
        c.launch(kmm, (p['minmax_n'] // B, 1, 1), (B, 1, 1), [('u64', mm), ('u64', vin), ('u64', olds),
                                                              ('u32', p['minmax_n'])], 't4_minmax_L%d' % L)
        c.save_raw('t4_mmold_L%d' % L, c.dev.d2h(olds, p['minmax_n'] * 16))
        c.save_raw('t4_mmfin_L%d' % L, c.dev.d2h(mm, 16))
        c.free(mm, vin, olds)
        words = c.sentinel(p['cas_words'] * 32, 0)
        olds = c.sentinel(p['cas_n'])
        c.launch(kcas, (p['cas_n'] // B, 1, 1), (B, 1, 1), [('u64', words), ('u64', olds), ('u32', p['cas_n']),
                                                            ('u32', p['cas_words'] - 1)], 't4_cas_L%d' % L)
        c.save_raw('t4_casold_L%d' % L, c.dev.d2h(olds, p['cas_n'] * 4))
        wv = R.bytes_u32(c.dev.d2h(words, p['cas_words'] * 128))
        c.save_raw('t4_casfin_L%d' % L, R.u32_bytes([wv[k * 32] for k in range(p['cas_words'])]))
        c.free(words, olds)
        for tag, ctas, blk, iters, maxtry, allf in (('lk', p['lock_ctas'], B, p['lock_iters'], p['lock_maxtry'], 0),
                                                    ('la', p['lockall_ctas'], p['lockall_block'], p['lockall_iters'],
                                                     p['lockall_maxtry'], 1)):
            nparts = ctas * blk if allf else ctas * blk // 32
            base = c.sentinel(128, 0)
            out = c.sentinel(nparts * 4)
            c.launch(klk, (ctas, 1, 1), (blk, 1, 1), [('u64', base), ('u64', out), ('u32', iters), ('u32', maxtry),
                                                      ('u32', allf)], 't4_lock_%s_L%d' % (tag, L), timeout_s=60)
            c.save_raw('t4_%s_out_L%d' % (tag, L), c.dev.d2h(out, nparts * 16))
            bv = R.bytes_u32(c.dev.d2h(base, 512))
            c.save_raw('t4_%s_fin_L%d' % (tag, L), R.u32_bytes([bv[0], bv[32], bv[64]]))
            c.free(base, out)
        c.flush()


def run_t5(c):
    tests, cat_sha = R.litmus_load()
    c.rec['params']['catalogue_sha256'] = cat_sha
    prof = c.prof
    nsm = c.dev.info['sm_count']
    mod = c.module('T5')
    sw = prof['t5_scratch_words']
    scratch = c.sentinel(sw, 0)
    stat = c.sentinel(4, 0)
    res = {}
    for test in tests:
        tid = test['id']
        nr = len(test['threads'])
        lay = R.t5_layout(prof, nsm, nr)
        G, T, N = lay['G'], lay['T'], lay['N']
        fk = c.function(mod, 't5_lit%02d' % tid)
        loc, regs, start, asg = c.alloc(N * 256), c.alloc(N * 4), c.alloc(N * 128), c.alloc(G * T * 4)
        total = collections.Counter()
        per_launch, stats = [], []
        t0 = time.time()
        for L in range(prof['t5_launches']):
            s = R.t5_launch_seed(c.seed, tid, L)
            a = R.t5_assign(lay, s)
            c.dev.h2d(asg, a.tobytes())
            c.dev.memset32(loc, 0, N * 64)
            c.dev.memset8(regs, 0xFF, N * 4)
            c.dev.memset32(start, 0, N * 32)
            c.dev.memset32(stat, 0, 4)
            c.launch(fk, (G, 1, 1), (T, 1, 1),
                     [('u64', loc), ('u64', asg), ('u64', regs), ('u64', start), ('u64', stat), ('u64', scratch),
                      ('u32', sw - 1), ('u32', prof['t5_stress_iters']), ('u32', prof['t5_spin_max']), ('u32', nr),
                      ('u32', s & M32)], 't5_%02d_L%d' % (tid, L), timeout_s=10, record=(L < 2))
            rb = c.dev.d2h(regs, N * 4)
            words = R.bytes_u32(c.dev.d2h(loc, N * 256))
            sv = list(R.bytes_u32(c.dev.d2h(stat, 16)))
            fx = bytes(v if v < 255 else 255 for v in words[0::64])
            fy = bytes(v if v < 255 else 255 for v in words[32::64])
            keys = list(zip(rb[0::4], rb[1::4], rb[2::4], rb[3::4], fx, fy))
            cnt = collections.Counter(keys)
            total.update(cnt)
            per_launch.append({'%02x%02x%02x%02x%02x%02x' % k: v for k, v in sorted(cnt.items())})
            stats.append(sv[:3])
            if L < prof['t5_raw_launches']:
                c.save_raw('t5_%02d_L%d' % (tid, L), bytes(b for k in keys for b in k), hint='lzma',
                           transfer=L < prof['t5_transfer_raw_launches'])
        res[str(tid)] = {'name': test['name'], 'roles': nr, 'layout': lay, 'launches': prof['t5_launches'],
                         'stress_iters': prof['t5_stress_iters'], 'spin_max': prof['t5_spin_max'],
                         'hist': {'%02x%02x%02x%02x%02x%02x' % k: v for k, v in sorted(total.items())},
                         'per_launch': per_launch, 'stats': stats, 'seconds': round(time.time() - t0, 3)}
        c.rec['t5'] = res
        c.free(loc, regs, start, asg)
        c.flush()


def run_t6(c):
    progs = R.t6_programs(c.prof, c.seed)
    mod = c.module('T6')
    B = c.prof['t6_block']
    nctas = c.prof['t6_ctas']
    n = B * nctas
    for i, (name, prog) in enumerate(progs):
        fk = c.function(mod, 't6_' + name)
        xs = R.t6_inputs(c.prof, c.seed, i)
        c.rec['params']['t6_in_%02d_sha256' % i] = R.sha256(R.u32_bytes(xs))
        din = c.upload(R.u32_bytes(xs))
        dout = c.sentinel(n * 8)
        c.launch(fk, (nctas, 1, 1), (B, 1, 1), [('u64', din), ('u64', dout), ('u32', n)], 't6_' + name)
        c.save_raw('t6_%02d' % i, c.dev.d2h(dout, n * 32), pred={'kind': 't6', 'prog': i})
        c.free(din, dout)
    c.flush()


def run_t7(c):
    mod = c.module('T7')
    fk = c.function(mod, 't7_sreg')
    for k, cfg in enumerate(R.t7_configs(c.prof)):
        total = R.t7_total(cfg)
        out = c.sentinel(total * R.T7_WORDS)
        ctr = c.sentinel(4, 0)
        c.launch(fk, cfg[0], cfg[1], [('u64', out), ('u64', ctr), ('u32', total)], 't7_c%d' % k)
        c.save_raw('t7_c%d' % k, c.dev.d2h(out, total * 64), pred={'kind': 't7', 'cfg': k})
        c.save_raw('t7_ctr_c%d' % k, c.dev.d2h(ctr, 16), pred={'kind': 't7_ctr', 'cfg': k})
        c.free(out, ctr)
    c.flush()


RUNNERS = {'INFO': run_info, 'T1': run_t1, 'T2': run_t2, 'T3': run_t3, 'T4': run_t4, 'T5': run_t5,
           'T6': run_t6, 'T7': run_t7}


def worker_main(test, run_dir):
    with open(os.path.join(run_dir, 'run_meta.json')) as f:
        meta = json.load(f)
    c = TestCtx(None, meta, run_dir, test)
    c.flush()
    rc = 0
    try:
        c.dev = make_device(meta)
        if test != 'INFO':
            c.rec['device_name'] = c.dev.info.get('name')
        RUNNERS[test](c)
        c.rec['status'] = 'completed'
    except KernelTimeout as e:
        c.rec['status'] = 'timeout'
        c.rec['errors'].append(str(e))
        c.rec['finished_utc'] = utcnow()
        c.flush()
        os._exit(3)
    except CudaError as e:
        c.rec['status'] = 'cuda_error'
        c.rec['errors'].append(str(e))
        rc = 4
    except SmokeFailure as e:
        c.rec['status'] = 'smoke_failed'
        c.rec['errors'].append(str(e))
        rc = 5
    except Exception as e:
        c.rec['status'] = 'error'
        c.rec['errors'].append('%s: %s' % (type(e).__name__, e))
        c.rec['traceback'] = traceback.format_exc()[-4000:]
        rc = 6
    c.rec['finished_utc'] = utcnow()
    c.flush()
    try:
        if c.dev is not None:
            c.free_all()
            c.dev.close()
    except Exception:
        pass
    return rc


# =========================================================================== pack (CPU only)
def pack(run_dir, out_name='transfer.tar.xz'):
    """Build the compact transfer archive. Raw arrays with a codec predictor are stored as
    raw XOR prediction (all-zero when the device behaved as predicted), others as plain xz.
    The sha256 of every decoded raw array is recorded so review host can verify the transfer."""
    tpath = os.path.join(run_dir, out_name)
    if os.path.exists(tpath):
        raise RuntimeError('%s exists; refusing to overwrite' % tpath)
    with open(os.path.join(run_dir, 'run_meta.json')) as f:
        meta = json.load(f)
    pdir = os.path.join(run_dir, 'pack')
    os.mkdir(pdir)
    index = {}
    t0 = time.time()
    tests = sorted(x[:-5] for x in os.listdir(os.path.join(run_dir, 'tests')) if x.endswith('.json'))
    for t in tests:
        with open(os.path.join(run_dir, 'tests', t + '.json')) as f:
            rec = json.load(f)
        for name, ent in sorted(rec.get('raw', {}).items()):
            if ent.get('transfer') is False:
                index[name] = {'test': t, 'local_only': True, 'sha256': ent['sha256'], 'bytes': ent['bytes'],
                               'file': None, 'raw_file_on_gpu_host': ent['file']}
                continue
            with open(os.path.join(run_dir, ent['file']), 'rb') as f:
                data = zlib.decompress(f.read())
            if R.sha256(data) != ent['sha256'] or len(data) != ent['bytes']:
                raise RuntimeError('raw file %s does not match its recorded sha256' % ent['file'])
            resid = None
            codec = 'raw'
            body = data
            if ent.get('pred'):
                pred = R.predict(ent['pred'], meta['profile'], meta['seed'])
                if len(pred) == len(data):
                    body = R.xor_bytes(data, pred)
                    codec = 'xor'
                    resid = len(body) - body.count(0)
            filters = [{'id': lzma.FILTER_LZMA2, 'preset': 6}]
            if ent.get('hint') == 'delta4':
                filters = [{'id': lzma.FILTER_DELTA, 'dist': 4}] + filters
            xz = lzma.compress(body, format=lzma.FORMAT_XZ, filters=filters)
            fn = name + '.xz'
            with open(os.path.join(pdir, fn), 'wb') as f:
                f.write(xz)
            index[name] = {'test': t, 'codec': codec, 'pred': ent.get('pred'), 'sha256': ent['sha256'],
                           'bytes': len(data), 'xz_bytes': len(xz), 'file': 'pack/' + fn,
                           'residual_nonzero_bytes': resid}
    write_json(os.path.join(pdir, 'index.json'), {'schema': R.SCHEMA + '.pack', 'run_id': meta['run_id'],
                                                  'entries': index, 'pack_seconds': round(time.time() - t0, 2)})
    members = ['receipt.json', 'run_meta.json'] + ['tests/%s.json' % t for t in tests] + ['pack/index.json'] + \
        sorted(e['file'] for e in index.values() if e.get('file'))
    prefix = meta['run_id']
    with tarfile.open(tpath, 'w:xz') as tf:
        for m in members:
            p = os.path.join(run_dir, m)
            if os.path.exists(p):
                tf.add(p, arcname=prefix + '/' + m, recursive=False)
    with open(tpath, 'rb') as f:
        tb = f.read()
    sha = R.sha256(tb)
    with open(tpath + '.sha256', 'w') as f:
        f.write('%s  %s\n' % (sha, out_name))
    resid_total = sum(e.get('residual_nonzero_bytes') or 0 for e in index.values())
    return {'transfer': tpath, 'bytes': len(tb), 'sha256': sha, 'entries': sum(1 for e in index.values() if e.get('file')),
            'codec_residual_nonzero_bytes': resid_total, 'seconds': round(time.time() - t0, 2)}


# =========================================================================== offline SASS record (CPU only)
def offline_sass(run_dir, modules):
    """Optional, CPU only, after the GPU phase: assemble the exact PTX with the GPU host's own CUDA toolkit
    ptxas (if installed) and keep the SASS for review.  This is the closest offline approximation of the
    driver JIT, NOT its actual output."""
    import re
    cands = [os.environ.get('M7_PTXAS'), '/usr/local/cuda/bin/ptxas']
    ptxas = next((p for p in cands if p and os.path.exists(p)), None)
    if not ptxas:
        return {'available': False}
    cuobj = os.path.join(os.path.dirname(ptxas), 'cuobjdump')
    out = {'available': True, 'ptxas': ptxas, 'modules': {},
           'note': 'offline ptxas of the host toolkit; the driver JIT may generate different SASS'}
    try:
        p = subprocess.run([ptxas, '--version'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        out['version'] = p.stdout.decode(errors='replace').strip().splitlines()[-2:]
    except Exception as e:
        out['version'] = repr(e)
    for key in sorted(modules):
        ptx = os.path.join(run_dir, 'kernels', key + '.ptx')
        cub = os.path.join(run_dir, 'kernels', key + '.sm75.cubin')
        ent = {}
        try:
            p = subprocess.run([ptxas, '-arch=sm_75', '-O3', '-v', ptx, '-o', cub], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=180)
            ent['rc'] = p.returncode
            ent['log_tail'] = p.stdout.decode(errors='replace')[-2500:]
            if p.returncode == 0 and os.path.exists(cuobj):
                q = subprocess.run([cuobj, '-sass', cub], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
                sass = q.stdout.decode(errors='replace')
                with open(os.path.join(run_dir, 'kernels', key + '.sm75.sass.txt'), 'w') as f:
                    f.write(sass)
                if key in ('T5', 'T4', 'T3'):
                    ops, cur = {}, None
                    for line in sass.splitlines():
                        m = re.match(r'\s+Function : (\S+)', line)
                        if m:
                            cur = m.group(1)
                            ops[cur] = []
                            continue
                        m = re.search(r'/\*[0-9a-f]{4}\*/\s+(.*?)\s*;', line)
                        if cur and m and re.search(r'\b(LDG|STG|ATOMG|ATOM|RED|MEMBAR|CCTL|ERRBAR|BAR)\b', m.group(1)):
                            ops[cur].append(re.sub(r'\s+', ' ', m.group(1)))
                    ent['memory_and_barrier_ops'] = ops
        except Exception as e:
            ent['error'] = repr(e)
        out['modules'][key] = ent
    return out


# =========================================================================== driver
def emit_modules(prof, seed, outdir):
    mods = K.all_modules(prof, seed)
    info = {}
    for k, text in sorted(mods.items()):
        with open(os.path.join(outdir, k + '.ptx'), 'w') as f:
            f.write(text)
        info[k] = {'sha256': R.sha256(text.encode()), 'bytes': len(text),
                   'entries': {n: R.sha256(t.encode()) for n, t in split_entries(text).items()}}
    return info


def driver_main(a):
    t_start = time.time()
    tests = [t.strip().upper() for t in a.tests.split(',') if t.strip()] if a.tests else list(R.TESTS)
    for t in tests:
        if t not in R.TESTS:
            raise SystemExit('unknown test %s (choose from %s)' % (t, ','.join(R.TESTS)))
    root = a.root
    os.makedirs(root, exist_ok=True)
    host = socket.gethostname().split('.')[0][:24]
    run_id = '%s_%s_%s_%s' % (time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()), a.backend, host, os.urandom(3).hex())
    run_dir = os.path.join(root, run_id)
    os.mkdir(run_dir)          # never reuses an existing folder
    for sub in ('tests', 'raw', 'kernels'):
        os.mkdir(os.path.join(run_dir, sub))
    prof = R.profile(a.profile)
    meta = {'schema': R.SCHEMA + '.run_meta', 'version': VERSION, 'run_id': run_id, 'backend': a.backend,
            'profile': a.profile, 'seed': a.seed, 'tests': tests, 'ordinal': a.device, 'libcuda': a.libcuda,
            'timeout_scale': a.timeout_scale, 'interp_nsm': 4, 'started_utc': utcnow(),
            'host': {'hostname': socket.gethostname(), 'platform': platform.platform(),
                     'python': sys.version.split()[0], 'executable': sys.executable},
            'scripts': {n: file_sha(os.path.join(HERE, n)) for n in SCRIPT_FILES},
            'argv': sys.argv[1:]}
    meta['modules'] = emit_modules(prof, a.seed, os.path.join(run_dir, 'kernels'))
    write_json(os.path.join(run_dir, 'run_meta.json'), meta)
    print('[m7] run %s -> %s' % (run_id, run_dir), flush=True)
    receipt = {'schema': R.SCHEMA + '.receipt', 'version': VERSION, 'run_id': run_id, 'backend': a.backend,
               'profile': a.profile, 'seed': a.seed, 'tests_requested': tests, 'started_utc': meta['started_utc'],
               'host': meta['host'], 'scripts': meta['scripts'], 'modules': meta['modules'], 'tests': {},
               'scope': ('Sampled executions on ONE device with ONE driver: conformance evidence for the model, '
                         'never a proof.' if a.backend == 'cuda' else
                         'Backend %s: harness self-test only, NOT conformance evidence.' % a.backend)}
    if a.backend == 'cuda':
        receipt['nvidia_smi_before'] = nvidia_smi_snapshot()
    write_json(os.path.join(run_dir, 'receipt.json'), receipt)
    env = dict(os.environ)
    env['CUDA_CACHE_DISABLE'] = '1'
    order = ['INFO'] + [t for t in ['T7', 'T1', 'T2', 'T6', 'T3', 'T4', 'T5'] if t in tests]
    gpu_t0 = time.time()
    abort = None
    for t in order:
        left = GLOBAL_BUDGET_S * a.timeout_scale - (time.time() - gpu_t0)
        tr = {'timeout_s': round(min(TEST_TIMEOUT_S[t] * a.timeout_scale, left), 1)}
        if abort:
            tr['status'] = 'not_run'
            tr['reason'] = abort
            receipt['tests'][t] = tr
            continue
        if left < 20:
            tr['status'] = 'skipped_budget'
            receipt['tests'][t] = tr
            continue
        t1 = time.time()
        cmd = [sys.executable, '-I', '-B', os.path.join(HERE, 'run_gpu.py'), '--worker', t, '--run-dir', run_dir]
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=tr['timeout_s'])
            tr['rc'] = p.returncode
            tr['stderr_tail'] = p.stderr.decode(errors='replace')[-2000:]
        except subprocess.TimeoutExpired as e:
            tr['rc'] = 'killed_after_timeout'
            tr['stderr_tail'] = (e.stderr or b'').decode(errors='replace')[-2000:]
        tr['elapsed_s'] = round(time.time() - t1, 2)
        rp = os.path.join(run_dir, 'tests', t + '.json')
        try:
            with open(rp) as f:
                trec = json.load(f)
            st = trec.get('status')
            if tr['rc'] == 'killed_after_timeout':
                st = 'killed_after_timeout'
            tr['status'] = st
            tr['errors'] = trec.get('errors', [])
        except Exception as e:
            tr['status'] = 'no_record'
            tr['errors'] = ['%r' % (e,)]
        receipt['tests'][t] = tr
        print('[m7] %-4s %-20s %7.1fs %s' % (t, tr['status'], tr['elapsed_s'], '; '.join(tr['errors'])[:300]),
              flush=True)
        if t == 'INFO':
            try:
                with open(rp) as f:
                    irec = json.load(f)
                receipt['device'] = irec.get('device')
                receipt['smoke'] = irec.get('smoke')
            except Exception:
                pass
            if tr['status'] != 'completed' and not a.force:
                abort = 'INFO/smoke stage failed (%s); remaining tests not run (use --force to override)' % tr['status']
        write_json(os.path.join(run_dir, 'receipt.json'), receipt)
    receipt['gpu_phase_elapsed_s'] = round(time.time() - gpu_t0, 2)
    if a.backend == 'cuda':
        receipt['nvidia_smi_after'] = nvidia_smi_snapshot()
    if not a.no_offline_sass:
        try:
            receipt['offline_sass'] = offline_sass(run_dir, meta['modules'])
        except Exception as e:
            receipt['offline_sass'] = {'error': repr(e)}
    receipt['finished_utc'] = utcnow()
    receipt['total_elapsed_s'] = round(time.time() - t_start, 2)
    write_json(os.path.join(run_dir, 'receipt.json'), receipt)
    print('[m7] GPU phase finished in %.1f s; results in %s' % (receipt['gpu_phase_elapsed_s'], run_dir), flush=True)
    if not a.no_pack:
        info = pack(run_dir)
        print('[m7] transfer %s  %d bytes  sha256 %s  (%d arrays, codec residual %d nonzero bytes, %.1f s)'
              % (info['transfer'], info['bytes'], info['sha256'], info['entries'],
                 info['codec_residual_nonzero_bytes'], info['seconds']), flush=True)
    ok = all(receipt['tests'].get(t, {}).get('status') == 'completed' for t in ['INFO'] + tests)
    print('[m7] all requested tests completed: %s' % ok, flush=True)
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--tests', default='', help='comma list of T1..T7 (default all)')
    ap.add_argument('--profile', default='full', choices=sorted(R.PROFILES))
    ap.add_argument('--seed', type=lambda s: int(s, 0), default=R.DEFAULT_SEED)
    ap.add_argument('--backend', default='cuda', choices=['cuda', 'interp'])
    ap.add_argument('--device', type=int, default=0)
    ap.add_argument('--libcuda', default=None, help='path of libcuda (default libcuda.so.1)')
    ap.add_argument('--root', default=DEFAULT_ROOT, help='parent of the new results folder')
    ap.add_argument('--timeout-scale', type=float, default=1.0)
    ap.add_argument('--force', action='store_true', help='run the tests even if the INFO/smoke stage fails')
    ap.add_argument('--no-pack', action='store_true')
    ap.add_argument('--no-offline-sass', action='store_true', help='skip the CPU-only ptxas/cuobjdump record')
    ap.add_argument('--pack-only', metavar='RUN_DIR')
    ap.add_argument('--emit-ptx', metavar='DIR')
    ap.add_argument('--worker', help=argparse.SUPPRESS)
    ap.add_argument('--run-dir', help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.worker:
        return worker_main(a.worker, a.run_dir)
    if a.emit_ptx:
        os.makedirs(a.emit_ptx, exist_ok=True)
        print(json.dumps(emit_modules(R.profile(a.profile), a.seed, a.emit_ptx), indent=1, sort_keys=True))
        return 0
    if a.pack_only:
        print(json.dumps(pack(a.pack_only), indent=1))
        return 0
    return driver_main(a)


if __name__ == '__main__':
    sys.exit(main())
