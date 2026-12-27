#!/usr/bin/env python3
"""run_t5v2.py -- T5v2: the stronger litmus variant of M7 T5, on one sm_75 GPU (stdlib only).

    python3 -I -B run_t5v2.py --root /tmp/cc-gpu-mm-t5v2/results          # all 15 tests, profile full
    python3 -I -B run_t5v2.py --tests 1,5,12 ...                            # a subset (catalogue ids)
    python3 -I -B run_t5v2.py --backend interp --profile mini ...           # harness test, no GPU

Every run creates a NEW folder <root>/<run_id>/ (os.mkdir, never reused): run_meta.json, receipt.json,
kernels/T5V2.ptx (the exact PTX loaded), tests/T5V2.json (per test and launch: configuration, assignment
sha256, outcome histograms per delay class, device counters, timing summaries, kernel times), raw/*.bin.z
(raw keys and timing records) and transfer.tar.xz (copied back to review host, checked by check_t5v2.py).
Safety: the GPU work runs in ONE worker process with a hard timeout (killing it destroys its CUDA context);
each launch is waited for with a deadline (CudaDevice.launch of M7 run_gpu.py, unchanged); the worker stops
starting launches when its budget is spent; kernels have no CTA barriers and only bounded loops; device
memory is at most about 250 MB (x-y distance 256 words).  Budget: launches stop at 120 s, the worker is killed at 140 s; wrap the command in
`timeout 175`.
"""
import argparse
import array
import collections
import json
import lzma
import os
import platform
import socket
import subprocess
import sys
import tarfile
import time
import traceback
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402
import t5v2_ref as V  # noqa: E402
import t5v2_kernels as KV  # noqa: E402

DEFAULT_ROOT = '/tmp/cc-gpu-mm-t5v2/results'
M32 = 0xFFFFFFFF
SCRIPT_FILES = ['run_t5v2.py', 't5v2_ref.py', 't5v2_kernels.py', 'check_t5v2.py', 'silicon_ref.py', 'kernels.py',
                'run_gpu.py', 'check_results.py', 'ptx_interp_v2.py', 'litmus_catalogue.json']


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


def smi():
    out = {}
    q = ('name,driver_version,compute_cap,clocks.sm,clocks.mem,clocks.max.sm,temperature.gpu,power.draw,pstate,'
         'clocks_throttle_reasons.active,memory.used,memory.total,utilization.gpu,compute_mode')
    for key, args in (('gpu', ['--query-gpu=' + q, '--format=csv']),
                      ('apps', ['--query-compute-apps=pid,process_name,used_memory', '--format=csv'])):
        try:
            p = subprocess.run(['nvidia-smi'] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)
            out[key] = p.stdout.decode(errors='replace').strip().splitlines()
        except Exception as e:
            out[key] = 'unavailable: %r' % (e,)
    return out


def make_device(meta):
    if meta['backend'] == 'cuda':
        import run_gpu
        return run_gpu.CudaDevice(meta.get('ordinal', 0), meta.get('libcuda') or 'libcuda.so.1')
    import ptx_interp_v2 as PI
    return PI.InterpDevice(nsm=meta['interp_nsm'], seed=meta['seed'] & M32)


def q_array(b):
    a = array.array('Q')
    a.frombytes(b)
    if sys.byteorder != 'little':
        a.byteswap()
    return a


def hist_hex(counter):
    return {(k & 0xFFFFFFFFFFFF).to_bytes(6, 'little').hex(): v for k, v in sorted(counter.items())}


# =========================================================================== worker
def worker_main(run_dir):
    with open(os.path.join(run_dir, 'run_meta.json')) as f:
        meta = json.load(f)
    prof = V.profile(meta['profile'])
    rec = {'test': 'T5V2', 'status': 'running', 'started_utc': utcnow(), 'backend': meta['backend'],
           'profile': meta['profile'], 'seed': meta['seed'], 'errors': [], 'raw': {}, 'tests': {}, 'notes': []}
    path = os.path.join(run_dir, 'tests', 'T5V2.json')

    def flush():
        write_json(path, rec)
    flush()
    t0 = time.time()
    dev = None
    rc = 0
    try:
        dev = make_device(meta)
        rec['device'] = dev.info
        text = KV.module_text(os.path.join(HERE, 'litmus_catalogue.json'))
        sha = R.sha256(text.encode())
        if sha != meta['module_sha256']:
            raise RuntimeError('regenerated PTX sha256 %s != %s recorded by the driver' % (sha, meta['module_sha256']))
        mod, jit = dev.load_module('T5V2', text)
        rec['module'] = {'sha256': sha, 'bytes': len(text), 'jit': jit}
        nsm = dev.info['sm_count']
        lay = V.layout(prof, nsm)
        G, T, K = lay['G'], lay['T'], lay['K']
        tests = [t for t in R.litmus_load(os.path.join(HERE, 'litmus_catalogue.json'))[0] if t['id'] in meta['test_ids']]
        maxN, maxNR = V.max_dims(prof, nsm, tests)
        sizes = {'loc': K * maxN * 8 * max(prof['xy_words']), 'regs': K * maxN * 4, 'tim': K * maxNR * 16, 'keys': K * maxN * 8,
                 'sync': (K + 2) * 256, 'stat': 64, 'scratch': prof['scratch_words'] * 4, 'assign': G * T * 4}
        rec['layout'] = lay
        rec['buffer_bytes'] = sizes
        buf = {k: dev.alloc(v) for k, v in sorted(sizes.items())}
        dev.memset32(buf['scratch'], 0, prof['scratch_words'])
        fg, gattrs = dev.function(mod, 't5v2_gather')
        rec['kernels'] = {'t5v2_gather': gattrs}
        # smoke: the gather kernel on 64 synthetic instances (pipeline check only)
        n0 = 64
        dev.memset32(buf['loc'], 0, n0 * 64)
        for i in range(n0):
            dev.h2d(buf['loc'] + i * 256, R.u32_bytes([i % 3]))
            dev.h2d(buf['loc'] + i * 256 + 128, R.u32_bytes([300 if i == 5 else i % 2]))
        dev.memset8(buf['regs'], 0xFF, n0 * 4)
        dev.h2d(buf['regs'], bytes(range(4)))
        dev.launch(fg, (1, 1, 1), (n0, 1, 1), [('u64', buf['loc']), ('u64', buf['regs']), ('u64', buf['keys']),
                                                 ('u32', n0), ('u32', 256), ('u32', 128)], label='smoke_gather', timeout_s=20)
        kq = q_array(dev.d2h(buf['keys'], n0 * 8))
        exp = [((0x03020100 if i == 0 else 0xFFFFFFFF) | ((i % 3) << 32) | ((255 if i == 5 else i % 2) << 40)) for i in range(n0)]
        rec['smoke'] = {'ok': list(kq) == exp}
        flush()
        if not rec['smoke']['ok']:
            raise RuntimeError('smoke: gather kernel produced wrong keys')
        budget = prof['budget_s']
        for test in tests:
            tid = test['id']
            nr = len(test['threads'])
            fk, attrs = dev.function(mod, 't5v2_lit%02d' % tid)
            rec['kernels']['t5v2_lit%02d' % tid] = attrs
            trec = {'id': tid, 'name': test['name'], 'roles': nr, 'launches': [], 'skipped_budget': 0,
                    'timing_by_combo': {}}
            total = collections.Counter()
            tt0 = time.time()
            for L in range(prof['launches']):
                if time.time() - t0 > budget:
                    trec['skipped_budget'] = prof['launches'] - L
                    rec['notes'].append('budget spent: test %s stopped after %d launches' % (test['name'], L))
                    break
                cfg = V.launch_cfg(prof, meta['seed'], tid, L)
                a, groups = V.assign(prof, nsm, nr, cfg)
                N = len(groups) * 32
                ntw = len(groups) * nr
                ab = V.assign_bytes(a)
                dev.h2d(buf['assign'], ab)
                dev.memset32(buf['loc'], 0, K * N * cfg['bsz'] // 4)
                dev.memset8(buf['regs'], 0xFF, K * N * 4)
                dev.memset32(buf['tim'], M32, K * N * nr * 4)
                dev.memset32(buf['sync'], 0, (K + 2) * 64)
                dev.memset32(buf['stat'], 0, 16)
                dm = prof['delay_masks']
                args = [('u64', buf['loc']), ('u64', buf['assign']), ('u64', buf['regs']), ('u64', buf['tim']),
                        ('u64', buf['sync']), ('u64', buf['stat']), ('u64', buf['scratch']),
                        ('u32', nr), ('u32', K), ('u32', N), ('u32', ntw), ('u32', prof['spin_max']),
                        ('u32', prof['tspin_max']), ('u32', prof['margin_ns']), ('u32', cfg['seed']),
                        ('u32', dm[0]), ('u32', dm[1]), ('u32', dm[2]), ('u32', dm[3]),
                        ('u32', V.STRESS.index(cfg['stress'])), ('u32', cfg['pattern']), ('u32', cfg['target_n']),
                        ('u32', cfg['target_stride_words']), ('u32', prof['scratch_words'] - 1),
                        ('u32', prof['stress_iters_max']), ('u32', cfg['pre_iters']), ('u32', cfg['bsz']), ('u32', cfg['yoff'])]
                if [ty for ty, _ in args] != [ty for ty, _ in KV.PARAMS]:
                    raise RuntimeError('launch argument types do not match the PTX parameters')
                info = dev.launch(fk, (G, 1, 1), (T, 1, 1), args, label='t5v2_%02d_L%d' % (tid, L),
                                  timeout_s=prof['launch_timeout_s'])
                ginfo = dev.launch(fg, ((K * N + 255) // 256, 1, 1), (256, 1, 1),
                                   [('u64', buf['loc']), ('u64', buf['regs']), ('u64', buf['keys']), ('u32', K * N),
                                    ('u32', cfg['bsz']), ('u32', cfg['yoff'])],
                                   label='t5v2_gather_%02d_L%d' % (tid, L), timeout_s=prof['launch_timeout_s'])
                kb = dev.d2h(buf['keys'], K * N * 8)
                st = list(R.bytes_u32(dev.d2h(buf['stat'], 32)))
                Kt = min(prof['timing_rounds'], K)
                tb = dev.d2h(buf['tim'], Kt * N * nr * 16)
                kq = q_array(kb)
                pad = sum(1 for v in kq if v >> 48)
                per_class = [collections.Counter() for _ in range(4)]
                for k in range(K):
                    per_class[k & 3].update(kq[k * N:(k + 1) * N])
                lh = collections.Counter()
                for c in per_class:
                    lh.update(c)
                total.update(lh)
                tsum = V.timing_summary(R.bytes_u32(tb), kq, N, nr, Kt)
                combo = '%s/%s' % (cfg['placement'], cfg['stress'])
                V.merge_summary(trec['timing_by_combo'].setdefault(combo, {}), tsum)
                lrec = {'launch': L, 'cfg': cfg, 'N': N, 'ntw': ntw, 'assign_sha256': R.sha256(ab),
                        'hist': hist_hex(lh), 'hist_by_delay_class': [hist_hex(c) for c in per_class],
                        'keys_pad_nonzero': pad, 'stat': st[:6], 'gpu_ms': info.get('gpu_ms'),
                        'host_ms': info.get('host_ms'), 'gather_gpu_ms': ginfo.get('gpu_ms'),
                        'timing_compact': {k: tsum[k] for k in ('instances', 'aligned', 'same_sm', 'overlap_aligned',
                                                               'flags', 'dur_sum_by_role', 'start_sum_aligned')}}
                if L < prof['transfer_timing_launches']:
                    lrec['timing'] = tsum
                    save_raw(run_dir, rec, 't5v2_%02d_tim_L%d' % (tid, L), tb, True)
                if L < prof['raw_key_launches']:
                    save_raw(run_dir, rec, 't5v2_%02d_keys_L%d' % (tid, L), kb, L < prof['transfer_key_launches'])
                trec['launches'].append(lrec)
            trec['hist'] = hist_hex(total)
            trec['seconds'] = round(time.time() - tt0, 3)
            rec['tests'][str(tid)] = trec
            flush()
        rec['status'] = 'completed'
        if any(t['skipped_budget'] for t in rec['tests'].values()):
            rec['status'] = 'completed_partial_budget'
    except Exception as e:
        tn = type(e).__name__
        rec['status'] = {'KernelTimeout': 'timeout', 'CudaError': 'cuda_error'}.get(tn, 'error')
        rec['errors'].append('%s: %s' % (tn, e))
        rec['traceback'] = traceback.format_exc()[-4000:]
        rc = 3 if tn == 'KernelTimeout' else 6
        if tn == 'KernelTimeout':
            rec['finished_utc'] = utcnow()
            rec['worker_seconds'] = round(time.time() - t0, 2)
            flush()
            os._exit(3)
    rec['finished_utc'] = utcnow()
    rec['worker_seconds'] = round(time.time() - t0, 2)
    flush()
    try:
        if dev is not None:
            dev.close()
    except Exception:
        pass
    return rc


def save_raw(run_dir, rec, name, data, transfer):
    data = bytes(data)
    rel = os.path.join('raw', name + '.bin.z')
    with open(os.path.join(run_dir, rel), 'wb') as f:
        f.write(zlib.compress(data, 6))
    rec['raw'][name] = {'bytes': len(data), 'sha256': R.sha256(data), 'file': rel, 'transfer': transfer}


# =========================================================================== pack
def pack(run_dir, out_name='transfer.tar.xz'):
    tpath = os.path.join(run_dir, out_name)
    if os.path.exists(tpath):
        raise RuntimeError('%s exists; refusing to overwrite' % tpath)
    with open(os.path.join(run_dir, 'run_meta.json')) as f:
        meta = json.load(f)
    pdir = os.path.join(run_dir, 'pack')
    os.mkdir(pdir)
    index = {}
    tp = os.path.join(run_dir, 'tests', 'T5V2.json')
    rec = json.load(open(tp)) if os.path.exists(tp) else {'raw': {}}
    for name, ent in sorted(rec.get('raw', {}).items()):
        if not ent.get('transfer'):
            index[name] = {'local_only': True, 'sha256': ent['sha256'], 'bytes': ent['bytes'], 'file': None,
                           'raw_file_on_gpu_host': ent['file']}
            continue
        with open(os.path.join(run_dir, ent['file']), 'rb') as f:
            data = zlib.decompress(f.read())
        if R.sha256(data) != ent['sha256'] or len(data) != ent['bytes']:
            raise RuntimeError('raw file %s does not match its recorded sha256' % ent['file'])
        xz = lzma.compress(data, format=lzma.FORMAT_XZ, preset=3)
        fn = name + '.xz'
        with open(os.path.join(pdir, fn), 'wb') as f:
            f.write(xz)
        index[name] = {'codec': 'raw', 'sha256': ent['sha256'], 'bytes': len(data), 'xz_bytes': len(xz),
                       'file': 'pack/' + fn}
    write_json(os.path.join(pdir, 'index.json'), {'schema': V.SCHEMA + '.pack', 'run_id': meta['run_id'],
                                                  'entries': index})
    members = ['receipt.json', 'run_meta.json', 'tests/T5V2.json', 'kernels/T5V2.ptx', 'pack/index.json'] + \
        sorted(e['file'] for e in index.values() if e.get('file'))
    with tarfile.open(tpath, 'w:xz') as tf:
        for m in members:
            p = os.path.join(run_dir, m)
            if os.path.exists(p):
                tf.add(p, arcname=meta['run_id'] + '/' + m, recursive=False)
    with open(tpath, 'rb') as f:
        tb = f.read()
    sha = R.sha256(tb)
    with open(tpath + '.sha256', 'w') as f:
        f.write('%s  %s\n' % (sha, out_name))
    return {'transfer': tpath, 'bytes': len(tb), 'sha256': sha, 'arrays': sum(1 for e in index.values() if e.get('file'))}


# =========================================================================== driver
def driver_main(a):
    t_start = time.time()
    prof = V.profile(a.profile)
    cat_tests, cat_sha = R.litmus_load(os.path.join(HERE, 'litmus_catalogue.json'))
    ids = [t['id'] for t in cat_tests]
    if a.tests:
        want = [int(x) for x in a.tests.split(',') if x.strip()]
        bad = [x for x in want if x not in ids]
        if bad:
            raise SystemExit('unknown catalogue ids %r' % bad)
        ids = [i for i in ids if i in want]
    os.makedirs(a.root, exist_ok=True)
    host = socket.gethostname().split('.')[0][:24]
    run_id = '%s_t5v2_%s_%s_%s' % (time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()), a.backend, host, os.urandom(3).hex())
    run_dir = os.path.join(a.root, run_id)
    os.mkdir(run_dir)
    for sub in ('tests', 'raw', 'kernels'):
        os.mkdir(os.path.join(run_dir, sub))
    text = KV.module_text(os.path.join(HERE, 'litmus_catalogue.json'))
    with open(os.path.join(run_dir, 'kernels', 'T5V2.ptx'), 'w') as f:
        f.write(text)
    meta = {'schema': V.SCHEMA + '.run_meta', 'version': V.VERSION, 'run_id': run_id, 'backend': a.backend,
            'profile': a.profile, 'profile_values': prof, 'seed': a.seed, 'test_ids': ids, 'catalogue_sha256': cat_sha,
            'ordinal': a.device, 'libcuda': a.libcuda, 'interp_nsm': a.interp_nsm, 'started_utc': utcnow(),
            'module_sha256': R.sha256(text.encode()), 'module_bytes': len(text),
            'host': {'hostname': socket.gethostname(), 'platform': platform.platform(),
                     'python': sys.version.split()[0], 'executable': sys.executable},
            'scripts': {n: file_sha(os.path.join(HERE, n)) for n in SCRIPT_FILES}, 'argv': sys.argv[1:]}
    write_json(os.path.join(run_dir, 'run_meta.json'), meta)
    print('[t5v2] run %s -> %s' % (run_id, run_dir), flush=True)
    receipt = {'schema': V.SCHEMA + '.receipt', 'run_id': run_id, 'backend': a.backend, 'started_utc': meta['started_utc'],
               'scope': ('Sampled executions on ONE device with ONE driver: conformance evidence for the model, never a proof.'
                         if a.backend == 'cuda' else 'Backend %s: harness self-test only, NOT conformance evidence.' % a.backend)}
    if a.backend == 'cuda':
        receipt['nvidia_smi_before'] = smi()
    write_json(os.path.join(run_dir, 'receipt.json'), receipt)
    env = dict(os.environ)
    env['CUDA_CACHE_DISABLE'] = '1'
    cmd = [sys.executable, '-I', '-B', os.path.join(HERE, 'run_t5v2.py'), '--worker', '--run-dir', run_dir]
    t1 = time.time()
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=prof['worker_timeout_s'])
        receipt['worker_rc'] = p.returncode
        receipt['worker_stderr_tail'] = p.stderr.decode(errors='replace')[-2000:]
    except subprocess.TimeoutExpired as e:
        receipt['worker_rc'] = 'killed_after_timeout'
        receipt['worker_stderr_tail'] = (e.stderr or b'').decode(errors='replace')[-2000:]
    receipt['gpu_phase_elapsed_s'] = round(time.time() - t1, 2)
    try:
        trec = json.load(open(os.path.join(run_dir, 'tests', 'T5V2.json')))
        receipt['worker_status'] = trec.get('status') if receipt['worker_rc'] != 'killed_after_timeout' else 'killed_after_timeout'
        receipt['worker_errors'] = trec.get('errors')
        receipt['device'] = trec.get('device')
    except Exception as e:
        receipt['worker_status'] = 'no_record'
        receipt['worker_errors'] = [repr(e)]
    if a.backend == 'cuda':
        receipt['nvidia_smi_after'] = smi()
    receipt['finished_utc'] = utcnow()
    receipt['total_elapsed_s'] = round(time.time() - t_start, 2)
    write_json(os.path.join(run_dir, 'receipt.json'), receipt)
    print('[t5v2] worker %s (rc %s) in %.1f s %s' % (receipt['worker_status'], receipt['worker_rc'],
                                                     receipt['gpu_phase_elapsed_s'], '; '.join(receipt['worker_errors'] or [])[:300]),
          flush=True)
    info = pack(run_dir)
    print('[t5v2] transfer %s  %d bytes  sha256 %s  (%d arrays)' % (info['transfer'], info['bytes'], info['sha256'],
                                                                   info['arrays']), flush=True)
    ok = receipt['worker_status'] == 'completed'
    print('[t5v2] done: %s' % ('all launches completed' if ok else 'INCOMPLETE (%s)' % receipt['worker_status']), flush=True)
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--tests', default='', help='comma list of catalogue ids (default all 15)')
    ap.add_argument('--profile', default='full', choices=sorted(V.PROFILES))
    ap.add_argument('--seed', type=lambda s: int(s, 0), default=V.DEFAULT_SEED)
    ap.add_argument('--backend', default='cuda', choices=['cuda', 'interp'])
    ap.add_argument('--device', type=int, default=0)
    ap.add_argument('--libcuda', default=None)
    ap.add_argument('--interp-nsm', type=int, default=4)
    ap.add_argument('--root', default=DEFAULT_ROOT)
    ap.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    ap.add_argument('--run-dir', help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.worker:
        return worker_main(a.run_dir)
    return driver_main(a)


if __name__ == '__main__':
    sys.exit(main())
