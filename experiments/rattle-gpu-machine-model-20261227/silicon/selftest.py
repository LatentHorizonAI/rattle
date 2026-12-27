#!/usr/bin/env python3
"""selftest.py -- shows on review host (no GPU) that check_results.py accepts correct data and rejects
every kind of corruption.  python3 -I selftest.py [--quick]

Stages (receipt: receipts/selftest_<UTC>.json + .txt):
  A  reference cross-checks over the full shfl domain (silicon_ref, check_results, ptx_interp and
     the m2 oracle), litmus SC enumeration vs catalogue, oracle spot checks (m1, m5, m6);
  B  end-to-end dry run: run_gpu.py --backend interp --profile mini executes the real PTX in the
     PTX-subset interpreter, packs, and check_results.py must say PASS;
  C  a synthetic, correct 'full'-profile result set (exactly the sizes of a GPU run) built through
     run_gpu.pack(); check_results.py must say PASS; then ~30 deliberate corruptions, each of which
     must be rejected with the expected verdict and the expected test flagged;
  D  the CUDA (ctypes) code path of run_gpu.py driven against a C stub libcuda (compiled here with
     gcc) that emulates only the T7 kernel: INFO/smoke and T7 must pass through the real ctypes
     marshalling, and the meaningless T1 output must be rejected.

Version 2 (2026-12-27; version 1 is kept as selftest_v1.py) adds stage-C cases for the checks added in
check_results.py v2: C36 (T5 aggregate histogram != sum of the per-launch histograms with the total kept,
which v1 accepted), C37 (soft-barrier timeouts -> WARN), C38 (a run made with an unknown checker -> WARN),
the new rows on correct data, a wrong m5 CAS oracle (FAIL), a required oracle symbol missing from a loaded
library (ERROR), .s32 max/min oracle exports (compared when present), oracle .so not bound to its build
receipt (ERROR), and a run made with the preserved check_results_v1.py (accepted as superseded).
Run it with --receipt-dir receipts/v2: the receipts of v1 in receipts/ are never touched.
"""
import argparse
import array
import collections
import copy
import json
import lzma
import os
import subprocess
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402
import check_results as C  # noqa: E402
import run_gpu as G  # noqa: E402
import ptx_interp as P  # noqa: E402

M32 = R.M32
ROOT = os.path.normpath(os.path.join(HERE, '..'))
CAT = os.path.join(ROOT, 'shared', 'litmus_catalogue.json')


def now():
    return time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())


class Log(object):
    def __init__(self):
        self.lines = []
        self.cases = []

    def say(self, s):
        print(s, flush=True)
        self.lines.append(s)

    def case(self, stage, name, ok, detail=None):
        self.cases.append({'stage': stage, 'name': name, 'ok': bool(ok), 'detail': detail})
        self.say('  [%s] %-4s %s %s' % (stage, 'OK' if ok else 'BAD', name, '' if detail is None else
                                        json.dumps(detail, default=str)[:240]))
        return ok


# ======================================================================= stage A
def stage_a(log, quick):
    orc = C.Oracles(ROOT)
    f = orc.get('gpu_mm_warp_shfl_src')
    n = dis_ref = dis_int = dis_or = 0
    for mode in range(4):
        for lane in range(32):
            for b in range(32):
                for c in range(1024):
                    cc = (c & 31) | ((c >> 5) << 8)
                    a = R.shfl_src(mode, lane, b, cc)
                    j, p = C.ref_shfl(mode, lane, b, cc)
                    ji, pi = P.shfl_rule(mode, lane, b, cc)
                    n += 1
                    dis_ref += a != (j | (int(p) << 5))
                    dis_int += a != (ji | (int(pi) << 5))
                    if f is not None:
                        dis_or += a != f(mode, lane, b, cc)
    log.case('A', 'shfl: silicon_ref == check_results.ref_shfl == ptx_interp.shfl_rule over the full domain (%d)' % n,
             dis_ref == 0 and dis_int == 0, {'ref': dis_ref, 'interp': dis_int})
    if f is None:
        log.case('A', 'shfl: m2 oracle NOT_CHECKED (missing)', True, orc.why('m2_warp', 'gpu_mm_warp_shfl_src'))
    else:
        log.case('A', 'shfl: m2 gpu_mm_warp_shfl_src == reference over the full domain (%d)' % n, dis_or == 0,
                 {'disagreements': dis_or, 'so_sha256': orc.status['m2_warp'].get('sha256')})
    known = [((1, 31, 1, 0x1f), 31), ((1, 30, 1, 0x1f), 31 | 32), ((0, 0, 1, 0), 0), ((0, 5, 1, 0), 4 | 32),
             ((2, 3, 16, 0x1f), 19 | 32), ((3, 13, 5, (24 << 8) | 0x1f), 13 | 32), ((3, 2, 9, (24 << 8) | 0x1f), 1 | 32),
             ((0, 17, 1, 16 << 8), 16 | 32), ((0, 16, 1, 16 << 8), 16)]
    bad = [(k, R.shfl_src(*k), v) for k, v in known if R.shfl_src(*k) != v]
    log.case('A', 'shfl: CUDA-documented cases (__shfl_down/up/xor/idx with width 32/16/8)', not bad, bad or None)
    b = orc.get('gpu_mm_warp_ballot')
    if b is not None:
        rng = R.Rng(77)
        nb = sum(1 for _ in range(20000) if (lambda a, p: b(a, p) != (a & p))(rng.u32(), rng.u32()))
        log.case('A', 'ballot: m2 gpu_mm_warp_ballot(active, pred) == active & pred (20000 random)', nb == 0, {'bad': nb})
    fa, fmx, fmn, fcs = [orc.get(s) for s in ('gpu_mm_atomics_add', 'gpu_mm_atomics_max', 'gpu_mm_atomics_min',
                                                 'gpu_mm_atomics_cas')]
    if fa is not None:
        rng = R.Rng(78)
        nb = 0
        for _ in range(20000):
            o, v = rng.u32(), rng.u32()
            nb += fa(o, v) != (o + v) % 2 ** 32 or fmx(o, v) != max(o, v) or fmn(o, v) != min(o, v)
            nb += fcs(o, o, v) != v or fcs(o, (o + 1) % 2 ** 32, v) != o
        log.case('A', 'atomics: m5 add/max/min/cas == mod-2^32 reference (20000 random)', nb == 0, {'bad': nb})
    fl = orc.get('gpu_mm_grid_thread_linear')
    if fl is not None:
        rng = R.Rng(79)
        nb = 0
        for _ in range(20000):
            nx, ny, nz = 1 + rng.below(1024), 1 + rng.below(64), 1 + rng.below(64)
            x, y, z = rng.below(nx), rng.below(ny), rng.below(nz)
            t = x + nx * (y + ny * z)
            nb += fl(x, y, z, nx, ny, nz) != t or orc.get('gpu_mm_grid_lane')(t) != t % 32 or orc.get('gpu_mm_grid_warp')(t) != t // 32
        log.case('A', 'grid: m1 thread_linear/lane/warp == reference (20000 random)', nb == 0, {'bad': nb})
    with open(CAT) as fh:
        cat = json.load(fh)
    fm = orc.get('gpu_mm_memmodel_allowed')
    rows = []
    okc = True
    for t in cat['tests']:
        th, ob = C.lit_parse(t)
        sc = C.lit_sc_codes(th, ob)
        row = {'test': t['name'], 'sc_codes': sorted(sc), 'weak': t['weak_code'], 'catalogue': t['expected_weak_verdict']}
        okc &= t['weak_code'] not in sc
        if fm is not None:
            ver = {c: fm(t['id'], c) for c in range(1 << len(ob))}
            row['m6'] = ver
            okc &= all(ver[c] == 1 for c in sc) and ver[t['weak_code']] == (1 if t['expected_weak_verdict'] == 'allowed' else 0)
        rows.append(row)
    log.case('A', 'litmus: weak codes not SC-reachable; m6 allows every SC outcome and matches the catalogue verdicts'
             if fm is not None else 'litmus: weak codes not SC-reachable (m6 NOT_CHECKED)', okc,
             {'tests': len(rows), 'm6_present': fm is not None})
    return orc


# ======================================================================= stage B
def stage_b(log, root):
    cmd = [sys.executable, '-I', '-B', os.path.join(HERE, 'run_gpu.py'), '--backend', 'interp', '--profile', 'mini',
           '--root', root, '--timeout-scale', '20']
    t0 = time.time()
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800)
    out = p.stdout.decode(errors='replace')
    run_dir = None
    for line in out.splitlines():
        if line.startswith('[m7] run '):
            run_dir = line.split(' -> ')[1].strip()
    log.case('B', 'run_gpu.py --backend interp --profile mini: all tests completed (%.0f s)' % (time.time() - t0),
             p.returncode == 0 and run_dir is not None, {'rc': p.returncode, 'tail': out.splitlines()[-4:]})
    if run_dir is None:
        return None
    tar = os.path.join(run_dir, 'transfer.tar.xz')
    rep_path = os.path.join(run_dir, 'check_report_selftest.json')
    rc = C.main([tar, '--out', rep_path, '--quiet'])
    with open(rep_path) as f:
        rep = json.load(f)
    log.case('B', 'check_results.py on the interpreter run: verdict PASS (interp data, NOT silicon)',
             rc == 0 and rep['verdict'] == 'PASS', {'verdict': rep['verdict'], 'warnings': rep['warnings'],
                                                   'tests': {t: rep['tests'][t]['status'] for t in R.TESTS}})
    return run_dir


# ======================================================================= stage C: synthetic correct data
def sc_keys(threads):
    out = set()

    def go(pcs, mem, regs):
        moved = False
        for i, th in enumerate(threads):
            if pcs[i] < len(th):
                moved = True
                op = th[pcs[i]]
                m2, r2 = dict(mem), dict(regs)
                if op[0] == 'W':
                    m2[op[1]] = op[2]
                elif op[0] == 'R':
                    r2[op[2]] = mem[op[1]]
                go(pcs[:i] + (pcs[i] + 1,) + pcs[i + 1:], m2, r2)
        if not moved:
            out.add(tuple(regs.get(k, 0xFF) for k in range(4)) + (mem['x'], mem['y']))
    go(tuple(0 for _ in threads), {'x': 0, 'y': 0}, {})
    return sorted(out)


def weak_key(threads, obs, weak, sc):
    key = list(sc[0])
    written = {'x': set(), 'y': set()}
    for th in threads:
        for op in th:
            if op[0] == 'W':
                written[op[1]].add(op[2])
    for i, o in enumerate(obs):
        hit = (weak >> i) & 1
        if o[0] == 'reg':
            key[o[1]] = o[2] if hit else 0
        else:
            idx = 4 if o[1] == 'x' else 5
            key[idx] = o[2] if hit else sorted(written[o[1]] - {o[2]})[0]
    return tuple(key)


class SynthRun(object):
    def __init__(self, root, prof_name='full', seed=R.DEFAULT_SEED, nsm=14):
        self.prof_name, self.prof, self.seed, self.nsm = prof_name, R.profile(prof_name), seed, nsm
        self.run_id = now() + '_synthetic_selftest'
        self.dir = os.path.join(root, self.run_id)
        os.mkdir(self.dir)
        for sub in ('tests', 'raw', 'kernels'):
            os.mkdir(os.path.join(self.dir, sub))
        self.meta = {'schema': R.SCHEMA + '.run_meta', 'version': G.VERSION, 'run_id': self.run_id,
                     'backend': 'synthetic', 'profile': prof_name, 'seed': seed, 'tests': list(R.TESTS),
                     'started_utc': now(), 'scripts': {n: G.file_sha(os.path.join(HERE, n)) for n in G.SCRIPT_FILES},
                     'modules': G.emit_modules(self.prof, seed, os.path.join(self.dir, 'kernels'))}
        G.write_json(os.path.join(self.dir, 'run_meta.json'), self.meta)
        self.device = {'name': 'synthetic selftest data (no GPU)', 'sm_count': nsm, 'compute_capability': [7, 5]}
        self.recs = {}

    def rec(self, t):
        if t not in self.recs:
            self.recs[t] = {'test': t, 'status': 'completed', 'raw': {}, 'params': {}, 'launches': [], 'errors': []}
        return self.recs[t]

    def save(self, t, name, data, pred=None, hint=None, transfer=True):
        data = bytes(data)
        rel = 'raw/%s.bin.z' % name
        with open(os.path.join(self.dir, rel), 'wb') as f:
            f.write(zlib.compress(data, 9))
        self.rec(t)['raw'][name] = {'bytes': len(data), 'sha256': R.sha256(data), 'file': rel, 'pred': pred, 'hint': hint,
                                    'transfer': transfer}

    def build(self):
        prof, seed, pn = self.prof, self.seed, self.prof_name
        self.rec('INFO').update({'device': self.device, 'smoke': {'ok': True}})
        r = self.rec('T1')
        for m in range(4):
            w = R.t1_warps(prof, m, seed)
            r['params']['t1_bc_m%d_sha256' % m] = R.sha256(R.t1_params_bytes(w))
            r['launches'].append({'label': 't1_' + R.SHFL_MODES[m], 'u32_args': [R.t1_salt(m), len(w)]})
            for k in ('t1_d', 't1_p'):
                sp = {'kind': k, 'mode': m}
                self.save('T1', '%s_m%d' % (k, m), R.predict(sp, pn, seed), sp)
        cfgs, vals = R.t2_warps(prof, seed)
        na = prof['t2_warps_a']
        for part, lo, hi in (('a', 0, na), ('b', na, len(cfgs))):
            self.rec('T2')['params']['t2_cfg_%s_sha256' % part] = R.sha256(R.t2_cfg_bytes(cfgs[lo:hi]))
            self.rec('T2')['params']['t2_val_%s_sha256' % part] = R.sha256(R.t2_val_bytes(vals[lo:hi]))
            sp = {'kind': 't2', 'part': part}
            self.save('T2', 't2_out_' + part, R.predict(sp, pn, seed), sp)
        plan = R.t3_plan(prof, seed)
        self.rec('T3')['params']['t3_plan'] = plan
        for L in range(plan['launches']):
            for nm, sp in (('t3_pc', {'kind': 't3_pc'}), ('t3_nm', {'kind': 't3_nm'}),
                           ('t3_lp256', {'kind': 't3_lp', 'ntid': 256, 'ctas': plan['ctas']}),
                           ('t3_lp1024', {'kind': 't3_lp', 'ntid': 1024, 'ctas': plan['loop_ctas_big']}),
                           ('t3_scan', {'kind': 't3_scan'}), ('t3_tot', {'kind': 't3_tot'})):
                self.save('T3', '%s_L%d' % (nm, L), R.predict(sp, pn, seed), sp)
        self.build_t4()
        self.build_t5()
        progs = R.t6_programs(prof, seed)
        for i in range(len(progs)):
            self.rec('T6')['params']['t6_in_%02d_sha256' % i] = R.sha256(R.u32_bytes(R.t6_inputs(prof, seed, i)))
            sp = {'kind': 't6', 'prog': i}
            self.save('T6', 't6_%02d' % i, R.predict(sp, pn, seed), sp)
        for k, cfg in enumerate(R.t7_configs(prof)):
            det = R.bytes_u32(R.predict({'kind': 't7', 'cfg': k}, pn, seed))
            (gx, gy, gz), (bx, by, bz) = cfg
            tpc = bx * by * bz
            for g in range(len(det) // 16):
                c, t = g // tpc, g % tpc
                det[16 * g + 13] = t // 32
                det[16 * g + 14] = c % self.nsm
                det[16 * g + 15] = (self.nsm << 16) | 48
            self.save('T7', 't7_c%d' % k, det.tobytes(), {'kind': 't7', 'cfg': k})
            self.save('T7', 't7_ctr_c%d' % k, R.predict({'kind': 't7_ctr', 'cfg': k}, pn, seed), {'kind': 't7_ctr', 'cfg': k})
        for t, rec in self.recs.items():
            G.write_json(os.path.join(self.dir, 'tests', t + '.json'), rec)
        G.write_json(os.path.join(self.dir, 'receipt.json'), {'run_id': self.run_id, 'device': self.device,
                                                              'backend': 'synthetic',
                                                              'tests': {t: {'status': 'completed'} for t in self.recs}})
        return G.pack(self.dir)

    def build_t4(self):
        p = R.t4_plan(self.prof, self.seed)
        r = self.rec('T4')
        r['params']['t4_chain_v_sha256'] = R.sha256(R.u32_bytes(p['chain_v']))
        r['params']['t4_mm_v_sha256'] = R.sha256(R.u32_bytes(p['mm_v']))
        B = p['block']
        for L in range(p['launches']):
            rng = R.Rng(4242 + L)
            n = p['add_n']
            tick = [0] * n
            base = 0
            for w in rng.shuffle(list(range(n // 32))):
                for l in range(32):
                    tick[32 * w + l] = base + l
                base += 32
            old = [0] * p['chain_n']
            cur = R.T4_CHAIN_INIT
            for t in rng.shuffle(list(range(p['chain_n']))):
                old[t] = cur
                cur = (cur + p['chain_v'][t]) & M32
            self.save('T4', 't4_tick_L%d' % L, R.u32_bytes(tick), hint='delta4')
            self.save('T4', 't4_old_L%d' % L, R.u32_bytes(old))
            self.save('T4', 't4_ctr_L%d' % L, R.u32_bytes([n, n, cur, 0]))
            cm = list(R.T4_MM_INIT)
            olds = [0] * (4 * p['minmax_n'])
            for t in rng.shuffle(list(range(p['minmax_n']))):
                v = p['mm_v'][t]
                olds[4 * t:4 * t + 4] = cm
                cm = [max(cm[0], v), min(cm[1], v), max(R.s32(cm[2]), R.s32(v)) & M32, min(R.s32(cm[3]), R.s32(v)) & M32]
            self.save('T4', 't4_mmold_L%d' % L, R.u32_bytes(olds))
            self.save('T4', 't4_mmfin_L%d' % L, R.u32_bytes(cm))
            W = p['cas_words']
            co = [0] * p['cas_n']
            cf = [0] * W
            for k in range(W):
                cont = [t for t in range(p['cas_n']) if t & (W - 1) == k]
                win = cont[rng.below(len(cont))]
                for t in cont:
                    co[t] = 0 if t == win else win + 1
                cf[k] = win + 1
            self.save('T4', 't4_casold_L%d' % L, R.u32_bytes(co))
            self.save('T4', 't4_casfin_L%d' % L, R.u32_bytes(cf))
            for tag, parts, iters in (('lk', p['lock_ctas'] * B // 32, p['lock_iters']),
                                      ('la', p['lockall_ctas'] * p['lockall_block'], p['lockall_iters'])):
                out = []
                for _ in range(parts):
                    out += [iters, 0, 0, iters + rng.below(40)]
                self.save('T4', 't4_%s_out_L%d' % (tag, L), R.u32_bytes(out))
                self.save('T4', 't4_%s_fin_L%d' % (tag, L), R.u32_bytes([0, parts * iters, 1 + rng.below(parts)]))

    def build_t5(self):
        with open(CAT, 'rb') as f:
            craw = f.read()
        cat = json.loads(craw.decode())
        r = self.rec('T5')
        r['params']['catalogue_sha256'] = R.sha256(craw)
        res = {}
        show_weak = {'MP', 'SB', 'LB', '2+2W', 'IRIW', 'WRC', 'SB+F.ar'}
        for t in cat['tests']:
            th, ob = C.lit_parse(t)
            sc = sc_keys(th)
            wk = weak_key(th, ob, t['weak_code'], sc)
            assert C.lit_key_ok(th, wk) and C.lit_code(ob, {i: wk[i] for i in range(4) if wk[i] != 0xFF}, wk[4], wk[5]) == t['weak_code']
            roles = len(t['threads'])
            lay = R.t5_layout(self.prof, self.nsm, roles)
            N = lay['N']
            rng = R.Rng(5000 + t['id'])
            total = collections.Counter()
            per, stats = [], []
            for L in range(self.prof['t5_launches']):
                keys = [sc[rng.below(len(sc))] for _ in range(N)]
                if t['name'] in show_weak and t['expected_weak_verdict'] == 'allowed' and L % 3 == 0:
                    for i in range(1 + rng.below(3)):
                        keys[rng.below(N)] = wk
                c = collections.Counter(keys)
                total.update(c)
                per.append({'%02x%02x%02x%02x%02x%02x' % k: v for k, v in sorted(c.items())})
                stats.append([0, 1000, N * roles])
                if L < self.prof['t5_raw_launches']:
                    self.save('T5', 't5_%02d_L%d' % (t['id'], L), bytes(b for k in keys for b in k), hint='lzma',
                              transfer=L < self.prof['t5_transfer_raw_launches'])
            res[str(t['id'])] = {'name': t['name'], 'roles': roles, 'layout': lay, 'launches': self.prof['t5_launches'],
                                 'hist': {'%02x%02x%02x%02x%02x%02x' % k: v for k, v in sorted(total.items())},
                                 'per_launch': per, 'stats': stats}
        r['t5'] = res


# ======================================================================= corruption framework
class Mut(object):
    """Edits a loaded transfer consistently: put() re-encodes an array AND updates both recorded sha256s
    (a 'hardware deviation' that the transfer check cannot see); raw edits of files model transit damage."""

    def __init__(self, files):
        self.files = dict(files)
        self.meta = json.loads(self.files['run_meta.json'].decode())
        self.index = json.loads(self.files['pack/index.json'].decode())
        self.tests = {}

    def t(self, name):
        if name not in self.tests:
            self.tests[name] = json.loads(self.files['tests/%s.json' % name].decode())
        return self.tests[name]

    def get(self, name):
        e = self.index['entries'][name]
        body = lzma.decompress(self.files[e['file']])
        if e['codec'] == 'xor':
            return R.xor_bytes(body, R.predict(e['pred'], self.meta['profile'], self.meta['seed']))
        return body

    def put(self, name, data, update_sha=True):
        e = self.index['entries'][name]
        data = bytes(data)
        body = R.xor_bytes(data, R.predict(e['pred'], self.meta['profile'], self.meta['seed'])) if e['codec'] == 'xor' else data
        self.files[e['file']] = lzma.compress(body, format=lzma.FORMAT_XZ)
        if update_sha:
            e['sha256'] = R.sha256(data)
            self.t(e['test'])['raw'][name]['sha256'] = R.sha256(data)

    def gu(self, name):
        return R.bytes_u32(self.get(name))

    def pu(self, name, arr, update_sha=True):
        self.put(name, arr.tobytes(), update_sha)

    def results(self):
        self.files['pack/index.json'] = json.dumps(self.index).encode()
        self.files['run_meta.json'] = json.dumps(self.meta).encode()
        for k, v in self.tests.items():
            self.files['tests/%s.json' % k] = json.dumps(v).encode()
        return C.Results.from_files(self.files, '<mutant>')


def _hk(k):
    return '%02x%02x%02x%02x%02x%02x' % tuple(k)


def t5_swap(m, tid, newkey, L=0, idx=0, touch_hist=True):
    name = 't5_%02d_L%d' % (tid, L)
    raw = bytearray(m.get(name))
    old = tuple(raw[6 * idx:6 * idx + 6])
    raw[6 * idx:6 * idx + 6] = bytes(newkey)
    m.put(name, raw)
    if touch_hist:
        r = m.t('T5')['t5'][str(tid)]
        for h in (r['per_launch'][L], r['hist']):
            h[_hk(old)] -= 1
            if h[_hk(old)] == 0:
                del h[_hk(old)]
            h[_hk(newkey)] = h.get(_hk(newkey), 0) + 1


def _t2_find(m, part, pred):
    cfgs, vals = R.t2_warps(R.profile(m.meta['profile']), m.meta['seed'])
    na = R.profile(m.meta['profile'])['t2_warps_a']
    lo = 0 if part == 'a' else na
    hi = na if part == 'a' else len(cfgs)
    for wi in range(hi - lo):
        c = cfgs[lo + wi]
        for lane in range(32):
            r = pred(c, lane)
            if r is not None:
                return wi * 32 + lane, c, r
    raise RuntimeError('no lane found')


def _part_lane(c, lane):
    bit = 1 << lane
    if c['ex'] & bit:
        return None
    if c['at'] & bit:
        return c['mt'] & ~c['ex'] & M32
    if c['ae'] & bit:
        return c['me'] & ~c['ex'] & M32
    return None


def corruption_cases():
    cs = []

    def add(cid, desc, test, fn, verdict, status, check):
        cs.append((cid, desc, test, fn, verdict, status, check))

    def c01(m):
        d = m.gu('t1_d_m3'); d[777 * 32 + 5] ^= 1; m.pu('t1_d_m3', d)
    add('C01', 'T1 idx: one lane received the value of the wrong source lane', 'T1', c01, 'FAIL', 'FAIL', 'SHFL_SPEC reference')

    def c02(m):
        p = bytearray(m.get('t1_p_m1')); p[12345] ^= 1; m.put('t1_p_m1', p)
    add('C02', 'T1 down: one predicate bit wrong', 'T1', c02, 'FAIL', 'FAIL', 'SHFL_SPEC reference')

    def c03(m):
        d = m.gu('t1_d_m0'); d[4000] ^= 1 << 7; m.pu('t1_d_m0', d)
    add('C03', 'T1 up: a lane received a value from another warp', 'T1', c03, 'FAIL', 'FAIL', 'SHFL_SPEC reference')

    def c04(m):
        m.t('T1')['params']['t1_bc_m2_sha256'] = '0' * 64
    add('C04', 'T1 bfly: launch configuration differs from the regenerated one', 'T1', c04, 'FAIL', 'FAIL', 'configuration')

    def c05(m):
        i, c, S = _t2_find(m, 'a', lambda c, l: _part_lane(c, l) if bin(_part_lane(c, l) or 0).count('1') > 3 else None)
        o = m.gu('t2_out_a'); o[8 * i] ^= 1 << (S & -S).bit_length() - 1; m.pu('t2_out_a', o)
    add('C05', 'T2 ballot: one bit flipped', 'T2', c05, 'FAIL', 'FAIL', 'ballot/any/all')

    def c06(m):
        o = m.gu('t2_out_a'); o[8 * 100 + 5] ^= 2; m.pu('t2_out_a', o)
    add('C06', 'T2 vote.all flag wrong for one lane', 'T2', c06, 'FAIL', 'FAIL', 'ballot/any/all')

    def c07(m):
        i, c, S = _t2_find(m, 'a', lambda c, l: _part_lane(c, l) if (_part_lane(c, l) or 0) > 1 else None)
        o = m.gu('t2_out_a'); o[8 * i + 3] ^= (S & -S); m.pu('t2_out_a', o)
    add('C07', 'T2 match.any mask wrong', 'T2', c07, 'FAIL', 'FAIL', 'ballot/any/all')

    def c08(m):
        i, c, S = _t2_find(m, 'a', lambda c, l: _part_lane(c, l) if _part_lane(c, l) not in (None, M32) else None)
        o = m.gu('t2_out_a'); missing = ~S & M32; o[8 * i + 2] = S | (missing & -missing); m.pu('t2_out_a', o)
    add('C08', 'T2 activemask contains a lane outside the participating set', 'T2', c08, 'FAIL', 'FAIL', 'activemask contains own lane')

    def c09(m):
        i, c, S = _t2_find(m, 'a', lambda c, l: _part_lane(c, l) if bin(_part_lane(c, l) or 0).count('1') > 4 else None)
        o = m.gu('t2_out_a'); o[8 * i + 2] = 1 << (i % 32); m.pu('t2_out_a', o)
    add('C09', 'T2 activemask a proper subset containing self (allowed by PTX): WARN only', 'T2', c09, 'PASS', 'WARN',
        'SIMT-stack expectation')

    def c10(m):
        i, c, S = _t2_find(m, 'b', lambda c, l: 1 if c['ex'] >> l & 1 else None)
        o = m.gu('t2_out_b'); o[8 * i + 7] = 0x100; o[8 * i] = 0; m.pu('t2_out_b', o)
    add('C10', 'T2 an exited lane wrote a vote record', 'T2', c10, 'FAIL', 'FAIL', 'ballot/any/all')

    def c11(m):
        o = m.gu('t3_pc_L0'); o[4 * 200] = 1; m.pu('t3_pc_L0', o)
    add('C11', 'T3 a consumer saw a value the producers had not written (device mismatch counter)', 'T3', c11, 'FAIL',
        'FAIL', 'prodcons')

    def c12(m):
        o = m.gu('t3_scan_L1'); o[5] = (o[5] + 1) & M32; m.pu('t3_scan_L1', o)
    add('C12', 'T3 race-free scan differs between launches', 'T3', c12, 'FAIL', 'FAIL', 'identical on every')

    def c13(m):
        o = m.gu('t3_nm_L2'); o[4 * 7 + 1] ^= 0x10; m.pu('t3_nm_L2', o)
    add('C13', 'T3 named barrier: a thread read a stale partner value (checksum)', 'T3', c13, 'FAIL', 'FAIL',
        'two named barriers')

    def c14(m):
        o = m.gu('t4_ctr_L0'); o[0] -= 1; m.pu('t4_ctr_L0', o)
    add('C14', 'T4 atom.add: final counter one short', 'T4', c14, 'FAIL', 'FAIL', 'final == total')

    def c15(m):
        o = m.gu('t4_tick_L1'); o[10] = o[11]; m.pu('t4_tick_L1', o)
    add('C15', 'T4 atom.add: two threads got the same ticket', 'T4', c15, 'FAIL', 'FAIL', 'permutation')

    def c16(m):
        o = m.gu('t4_old_L0'); o[3] ^= 1; m.pu('t4_old_L0', o)
    add('C16', 'T4 atom.add returned values do not form a chain', 'T4', c16, 'FAIL', 'FAIL', 'linearisation chain')

    def c17(m):
        o = m.gu('t4_casold_L2'); W = R.profile(m.meta['profile'])['t4_cas_words']
        nz = [t for t in range(len(o)) if o[t] != 0 and t & (W - 1) == 0]; o[nz[0]] = 0; m.pu('t4_casold_L2', o)
    add('C17', 'T4 atom.cas: two winners on one word', 'T4', c17, 'FAIL', 'FAIL', 'exactly one winner')

    def c18(m):
        o = m.gu('t4_lk_fin_L0'); o[1] -= 1; m.pu('t4_lk_fin_L0', o)
    add('C18', 'T4 spinlock: lost update of the non-atomic counter', 'T4', c18, 'FAIL', 'FAIL', 'CAS spinlock (one lane')

    def c19(m):
        o = m.gu('t4_la_out_L1'); o[4 * 3 + 2] = 1; m.pu('t4_la_out_L1', o)
    add('C19', 'T4 spinlock: mutual-exclusion violation recorded', 'T4', c19, 'FAIL', 'FAIL', 'CAS spinlock (all 32')

    def c20(m):
        o = m.gu('t4_mmfin_L0'); o[0] -= 1; m.pu('t4_mmfin_L0', o)
    add('C20', 'T4 atom.max final wrong', 'T4', c20, 'FAIL', 'FAIL', 'finals == reference')

    def c21(m):
        it = R.profile(m.meta['profile'])['t4_lock_iters']
        o = m.gu('t4_lk_out_L0'); o[0] = it - 1; o[1] = 1; m.pu('t4_lk_out_L0', o)
        f = m.gu('t4_lk_fin_L0'); f[1] -= 1; m.pu('t4_lk_fin_L0', f)
    add('C21', 'T4 spinlock: one bounded-retry timeout reported (consistent counter): WARN only', 'T4', c21, 'PASS', 'WARN',
        'no bounded-retry timeouts')

    def c22(m):
        t5_swap(m, 2, (1, 0, 0xFF, 0xFF, 1, 1))
    add('C22', 'T5 MP+rel+acq: forbidden weak outcome (r0=1, r1=0) observed once', 'T5', c22, 'FINDINGS', 'FINDING',
        'forbidden by the model')

    def c23(m):
        t5_swap(m, 10, (1, 0, 0xFF, 0xFF, 1, 0))
    add('C23', 'T5 CoRR: coherence violation (r0=1, r1=0) observed once', 'T5', c23, 'FINDINGS', 'FINDING',
        'forbidden by the model')

    def c24(m):
        r = m.t('T5')['t5']['5']
        k = sorted(r['hist'])[0]; r['hist'][k] -= 1
    add('C24', 'T5 SB: histogram lost an instance', 'T5', c24, 'FAIL', 'FAIL', 'covers launches x instances')

    def c25(m):
        t5_swap(m, 1, (7, 1, 0xFF, 0xFF, 1, 1))
    add('C25', 'T5 MP: impossible register value 7', 'T5', c25, 'FAIL', 'FAIL', 'well-formed')

    def c26(m):
        raw = bytearray(m.get('t5_01_L0'))
        cur = tuple(raw[0:6])
        new = (0, 0, 0xFF, 0xFF, 1, 1) if cur != (0, 0, 0xFF, 0xFF, 1, 1) else (1, 1, 0xFF, 0xFF, 1, 1)
        t5_swap(m, 1, new, touch_hist=False)
    add('C26', 'T5 MP: raw records disagree with the reported histogram', 'T5', c26, 'FAIL', 'FAIL', 'reproduce that launch')

    def c27(m):
        o = m.gu('t6_05'); o[8 * 77 + 2] ^= 1; m.pu('t6_05', o)
    add('C27', 'T6 one lane of a divergent program computed a wrong value', 'T6', c27, 'FAIL', 'FAIL', 'per-thread interpreter')

    def c28(m):
        o = m.gu('t6_01')
        for l in range(32):
            o[8 * (64 + l) + 4] ^= 1 << 3
        m.pu('t6_01', o)
    add('C28', 'T6 post-reconvergence ballot wrong for one warp', 'T6', c28, 'FAIL', 'FAIL', 'per-thread interpreter')

    def c29(m):
        o = m.gu('t7_c0'); o[16 * 5:16 * 6] = o[16 * 4:16 * 5]; m.pu('t7_c0', o)
    add('C29', 'T7 two threads wrote the same slot (duplicate record)', 'T7', c29, 'FAIL', 'FAIL', 'every slot filled')

    def c30(m):
        o = m.gu('t7_c3')
        for k in range(16):
            o[16 * 9 + k] = R.SENT
        m.pu('t7_c3', o)
    add('C30', 'T7 one slot never written (missing thread)', 'T7', c30, 'FAIL', 'FAIL', 'every slot filled')

    def c31(m):
        o = m.gu('t7_c5'); o[16 * 40 + 12] ^= 1; m.pu('t7_c5', o)
    add('C31', 'T7 laneid != linear tid % 32', 'T7', c31, 'FAIL', 'FAIL', 'every slot filled')

    def c32(m):
        o = m.gu('t7_c0'); o[16 * 3 + 14] ^= 1; m.pu('t7_c0', o)
    add('C32', 'T7 %smid not uniform inside one CTA', 'T7', c32, 'FAIL', 'FAIL', 'uniform within each CTA')

    def c33(m):
        o = m.gu('t2_out_a'); o[17] ^= 4; m.pu('t2_out_a', o, update_sha=False)
    add('C33', 'transfer damaged in transit (decoded bytes no longer match the GPU-side sha256)', 'T2', c33,
        'INCOMPLETE_OR_INTEGRITY_ERROR', None, 'transfer integrity')

    def c34(m):
        m.t('T4')['status'] = 'timeout'
        m.t('T4')['errors'] = ['kernel t4_lock_la_L1 did not finish within 60.0 s']
    add('C34', 'a test did not complete on the device (timeout)', 'T4', c34, 'INCOMPLETE_OR_INTEGRITY_ERROR', 'ERROR',
        'completed on the device')

    def c35(m):
        m.meta['modules']['T5']['sha256'] = 'f' * 64
    add('C35', 'PTX provenance: the JIT-compiled PTX differs from this kernels.py', 'T5', c35, 'FAIL', None,
        'PTX regenerated')

    # ---- v2: cases for the checks added in check_results.py v2
    def c36(m):
        r = m.t('T5')['t5']['1']
        ks = sorted(r['hist'])
        r['hist'][ks[1]] += 1
        r['hist'][ks[0]] -= 1
        if r['hist'][ks[0]] == 0:
            del r['hist'][ks[0]]
    add('C36', 'T5 MP: aggregate histogram != sum of the per-launch histograms, total unchanged (v1 accepted this)',
        'T5', c36, 'FAIL', 'FAIL', 'aggregate histogram')

    def c37(m):
        m.t('T5')['t5']['5']['stats'][3][0] = 7
    add('C37', 'T5 SB: 7 soft-barrier timeouts in one launch: WARN only (v1 kept them in info)', 'T5', c37, 'PASS',
        'WARN', 'no soft-barrier timeouts')

    def c38(m):
        m.meta['scripts']['check_results.py'] = '1' * 64
    add('C38', 'provenance: the run used a checker that is neither this one nor a preserved check_results_v1.py: '
        'WARN only', 'T2', c38, 'PASS', None, 'harness scripts on review host')
    return cs


def stage_c(log, root, orc):
    t0 = time.time()
    sr = SynthRun(root)
    info = sr.build()
    log.case('C', 'synthetic correct full-profile result set built through run_gpu.pack() (%.0f s)' % (time.time() - t0),
             True, {'transfer_bytes': info['bytes'], 'arrays': info['entries'],
                    'codec_residual_nonzero_bytes': info['codec_residual_nonzero_bytes']})
    base_res = C.Results(info['transfer'])
    t1 = time.time()
    base = C.run_checks(base_res, orc, CAT)
    log.case('C', 'check_results on correct synthetic data: verdict PASS (%.0f s)' % (time.time() - t1),
             base['verdict'] == 'PASS', {'tests': {t: base['tests'][t]['status'] for t in R.TESTS},
                                         'warnings': base['warnings'], 'oracles_not_checked': base['oracles_not_checked']})
    weak = [(r['name'], r['weak_observed']) for r in base['tests']['T5']['info']['litmus_table'] if r['weak_observed']]
    log.case('C', 'allowed weak litmus outcomes that were observed are reported and accepted', bool(weak) and
             base['verdict'] == 'PASS', {'observed_allowed_weak': weak})
    with open(os.path.join(sr.dir, 'check_report_base.json'), 'w') as f:
        json.dump(base, f, default=str)
    for cid, desc, test, fn, want_verdict, want_status, want_check in corruption_cases():
        m = Mut(base_res.files)
        fn(m)
        res = m.results()
        rep = C.run_checks(res, orc, CAT, only=[test], prior=base)
        st = rep['tests'][test]['status']
        hits = [c for c in rep['tests'][test]['checks'] + rep['provenance']['checks']
                if want_check in c['name'] and c['status'] != 'PASS']
        ok = rep['verdict'] == want_verdict and (want_status is None or st == want_status) and bool(hits)
        log.case('C', '%s %s -> %s' % (cid, desc, want_verdict), ok,
                 {'verdict': rep['verdict'], 'test_status': st, 'flagged': [h['name'][:90] for h in hits][:2]})
    # oracle handling: missing oracles must be NOT_CHECKED, a disagreeing oracle must be caught
    none = C.Oracles('/nonexistent-oracle-root')
    rep = C.run_checks(base_res, none, CAT, only=['T2', 'T4', 'T5', 'T7'], prior=base)
    nc = [o for t in ('T2', 'T4', 'T5', 'T7') for o in rep['tests'][t]['oracle_checks']]
    log.case('C', 'missing oracles are reported NOT_CHECKED (never PASS); reference checks still decide',
             nc and all(o['status'] == 'NOT_CHECKED' for o in nc) and rep['verdict'] == 'PASS',
             {'oracle_statuses': sorted(set(o['status'] for o in nc)), 'verdict': rep['verdict']})

    class Fake(object):
        def __init__(self, fns):
            self.fns = fns
            self.status = {'fake': {'loaded': True}}

        def get(self, s):
            return self.fns.get(s)

        def why(self, k, s):
            return 'fake'
    fk = Fake({'gpu_mm_warp_ballot': lambda a, p: (a & p) ^ (1 if a == M32 else 0)})
    rep = C.run_checks(base_res, fk, CAT, only=['T2'], prior=base)
    log.case('C', 'an oracle that disagrees with silicon and reference (fake m2 ballot) makes T2 FAIL',
             rep['tests']['T2']['status'] == 'FAIL' and rep['verdict'] == 'FAIL',
             [o['status'] for o in rep['tests']['T2']['oracle_checks']])
    fk = Fake({'gpu_mm_memmodel_allowed': lambda tid, code: 0 if (tid == 1 and code == 1) else 1})
    rep = C.run_checks(base_res, fk, CAT, only=['T5'], prior=base)
    log.case('C', 'a model that forbids an observed outcome (fake m6: MP weak forbidden, contradicting the catalogue) '
             'yields FAIL+FINDINGS', rep['verdict'] == 'FAIL+FINDINGS' and any(f['test'] == 'MP' for f in rep['findings']),
             {'verdict': rep['verdict'], 'findings': rep['findings']})
    stage_c_v2(log, root, orc, base_res, base)
    return sr.dir


class Patched(object):
    """the real oracles with some functions replaced, or removed as if the library did not export them"""

    def __init__(self, real, replace=None, remove=()):
        self.status = copy.deepcopy(real.status)
        self.fns = dict(real.fns)
        self.fns.update(replace or {})
        for s in remove:
            self.fns.pop(s, None)
            for st in self.status.values():
                if s in st.get('symbols', {}):
                    st['symbols'][s] = 'missing'
                    st['missing_required_symbols'] = sorted(set(st.get('missing_required_symbols', [])) | {s})

    def get(self, s):
        return self.fns.get(s)

    def why(self, k, s):
        return C._why(self, k, s)


def stage_c_v2(log, root, orc, base_res, base):
    """cases for the rows added in check_results.py v2 (reviewer findings D3, D5, D6, D7, D8)"""
    import shutil
    loaded = {k: bool(orc.status.get(k, {}).get('loaded')) for k in C.ORACLES}
    m5 = orc.status.get('m5_atomics', {})
    opt = m5.get('optional_symbols') or {}
    s32_present = bool(opt) and all(v == 'present' for v in opt.values())
    t5c = base['tests']['T5']['checks']
    n_hist = sum(1 for c in t5c if 'aggregate histogram' in c['name'] and c['status'] == 'PASS')
    n_spin = sum(1 for c in t5c if 'no soft-barrier timeouts' in c['name'] and c['status'] == 'PASS')
    cas_rows = [o for o in base['tests']['T4']['oracle_checks'] if o['name'].startswith('m5 gpu_mm_atomics_cas')]
    s32_rows = [o for o in base['tests']['T4']['oracle_checks'] if '.s32' in o['name']]
    bind = [c for c in base['provenance']['checks'] if c['name'].startswith('oracle ')]
    want_bind = ['PASS' if loaded[k] else 'NOT_CHECKED' for k in sorted(C.ORACLES) for _ in (0, 1)]
    want_s32 = 'PASS' if s32_present else 'NOT_CHECKED'
    log.case('C', 'v2 rows on correct data: 15 T5 aggregate==sum(per_launch) PASS, 15 soft-barrier PASS, the m5 CAS '
             'oracle row PASS, the .s32 row %s, 8 oracle-binding rows' % want_s32,
             n_hist == 15 and n_spin == 15 and (len(cas_rows) == 1 and cas_rows[0]['status'] == 'PASS' or not loaded['m5_atomics'])
             and len(s32_rows) == 1 and s32_rows[0]['status'] == want_s32 and [c['status'] for c in bind] == want_bind
             and base['verdict'] == 'PASS',
             {'t5_hist_rows': n_hist, 't5_spin_rows': n_spin, 'cas': [(o['status'], o['detail']) for o in cas_rows],
              's32': [(o['status'], o['detail']) for o in s32_rows], 'binding': [c['status'] for c in bind]})
    if orc.get('gpu_mm_atomics_cas') is not None:
        pc = Patched(orc, replace={'gpu_mm_atomics_cas': lambda old, cmp, val: val})
        rep = C.run_checks(base_res, pc, CAT, only=['T4'], prior=base)
        rows = [o for o in rep['tests']['T4']['oracle_checks'] if o['name'].startswith('m5 gpu_mm_atomics_cas')]
        log.case('C', 'a wrong m5 CAS oracle (ignores the compare value) gives a FAIL row -> T4 FAIL',
                 bool(rows) and rows[0]['status'] == 'FAIL' and rep['tests']['T4']['status'] == 'FAIL' and
                 rep['verdict'] == 'FAIL', {'verdict': rep['verdict'], 'cas_row': rows[0]['detail'] if rows else None})
        pm = Patched(orc, remove=['gpu_mm_atomics_cas'])
        rep = C.run_checks(base_res, pm, CAT, only=['T4'], prior=base)
        er = [o['name'] for o in rep['tests']['T4']['oracle_checks'] if o['status'] == 'ERROR']
        pr = [c['name'] for c in rep['provenance']['checks'] if c['name'].startswith('oracle m5_atomics: exports') and
              c['status'] == 'ERROR']
        log.case('C', 'a required symbol missing from a LOADED oracle (m5 cas removed) is an ERROR in T4 and in '
                 'provenance -> INCOMPLETE_OR_INTEGRITY_ERROR (v1 stayed silent)',
                 rep['verdict'] == 'INCOMPLETE_OR_INTEGRITY_ERROR' and rep['tests']['T4']['status'] == 'ERROR' and
                 bool(er) and bool(pr), {'verdict': rep['verdict'], 'error_rows': er + pr})
        smax = lambda a, b: max(R.s32(a), R.s32(b)) & M32   # noqa: E731
        smin = lambda a, b: min(R.s32(a), R.s32(b)) & M32   # noqa: E731
        res2 = []
        for tag, fmax, want_row, want_verdict in (('correct .s32', smax, 'PASS', 'PASS'),
                                                  ('unsigned max posing as .s32', lambda a, b: max(a, b), 'FAIL', 'FAIL')):
            ps = Patched(orc, replace={'gpu_mm_atomics_max_s32': fmax, 'gpu_mm_atomics_min_s32': smin})
            rep = C.run_checks(base_res, ps, CAT, only=['T4'], prior=base)
            rows = [o for o in rep['tests']['T4']['oracle_checks'] if '.s32' in o['name']]
            res2.append((tag, rep['verdict'], [o['status'] for o in rows]))
            ok = len(rows) == 1 and rows[0]['status'] == want_row and rep['verdict'] == want_verdict
            if not ok:
                break
        log.case('C', 'an oracle that exports .s32 max/min is compared with the .s32 reference: a correct one PASSes, '
                 'an unsigned max posing as .s32 FAILs', ok and len(res2) == 2, res2)
        so_rel = C.ORACLES['m5_atomics'][0]
        for tag, mutate in (('a wrong library_sha256 in its build receipt', lambda b: dict(b, library_sha256='0' * 64)),
                            ('no build receipt', None)):
            troot = os.path.join(root, 'oracle_binding_' + ('wrong_sha' if mutate else 'no_receipt'))
            d = os.path.join(troot, os.path.dirname(so_rel))
            os.makedirs(d)
            shutil.copyfile(os.path.join(ROOT, so_rel), os.path.join(troot, so_rel))
            if mutate is not None:
                with open(os.path.join(ROOT, os.path.dirname(so_rel), 'build_receipt.json')) as f:
                    b = json.load(f)
                with open(os.path.join(d, 'build_receipt.json'), 'w') as f:
                    json.dump(mutate(b), f)
            ob = C.Oracles(troot)
            rep = C.run_checks(base_res, ob, CAT, only=['T4'], prior=base)
            row = [c['status'] for c in rep['provenance']['checks'] if c['name'].startswith('oracle m5_atomics: the loaded')]
            others = sorted(set(c['status'] for c in rep['provenance']['checks'] if c['name'].startswith('oracle ') and
                                'm5_atomics' not in c['name']))
            log.case('C', 'oracle binding: a loaded m5 .so with %s is an ERROR -> INCOMPLETE_OR_INTEGRITY_ERROR '
                     '(v1 never compared); the oracles absent from that root are NOT_CHECKED' % tag,
                     rep['verdict'] == 'INCOMPLETE_OR_INTEGRITY_ERROR' and row == ['ERROR'] and others == ['NOT_CHECKED'],
                     {'verdict': rep['verdict'], 'm5_binding': row, 'others': others,
                      'binding': rep['provenance']['info'].get('oracle_binding')})
    v1 = G.file_sha(os.path.join(HERE, 'check_results_v1.py'))
    if v1 is not None:
        m = Mut(base_res.files)
        m.meta['scripts']['check_results.py'] = v1
        rep = C.run_checks(m.results(), orc, CAT, only=['T2'], prior=base)
        row = [c for c in rep['provenance']['checks'] if c['name'].startswith('harness scripts on review host')][0]
        log.case('C', 'provenance: a run made with check_results v1 (preserved byte-identical as check_results_v1.py) '
                 'is accepted and recorded as superseded', rep['verdict'] == 'PASS' and row['status'] == 'PASS' and
                 'check_results.py' in rep['provenance']['info'].get('checker_superseded', {}),
                 {'row': row['status'], 'detail': row['detail']})


# ======================================================================= stage D: ctypes path against a stub libcuda
def stage_d(log, root):
    src = os.path.join(HERE, 'stub', 'libcuda_stub.c')
    so = os.path.join(root, 'libcuda_stub.so')
    p = subprocess.run(['gcc', '-O1', '-Wall', '-shared', '-fPIC', '-o', so, src], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=120)
    if not log.case('D', 'compile stub libcuda (gcc)', p.returncode == 0, p.stdout.decode()[-300:] or None):
        return
    env = dict(os.environ)
    env['STUB_LOG'] = os.path.join(root, 'stub_launches.log')
    cmd = [sys.executable, '-I', '-B', os.path.join(HERE, 'run_gpu.py'), '--backend', 'cuda', '--libcuda', so,
           '--profile', 'mini', '--tests', 'T7,T1', '--root', root]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=600)
    out = p.stdout.decode(errors='replace')
    run_dir = [l.split(' -> ')[1].strip() for l in out.splitlines() if l.startswith('[m7] run ')]
    run_dir = run_dir[0] if run_dir else None
    log.case('D', 'run_gpu.py --backend cuda against the stub: INFO/smoke, T7 and T1 complete through ctypes',
             run_dir is not None and '[m7] INFO completed' in out and '[m7] T7   completed' in out and
             '[m7] T1   completed' in out, out.splitlines()[-6:])
    if run_dir is None:
        return
    with open(os.path.join(run_dir, 'tests', 'T1.json')) as f:
        t1 = json.load(f)
    with open(env['STUB_LOG']) as f:
        lines = [l.split() for l in f if l.startswith('launch t1_')]
    rec = [(l['kernel'], l['grid'], l['block'], l['u32_args']) for l in t1['launches']]
    logged = [(l[1], [int(x) for x in l[3:6]], [int(x) for x in l[7:10]], [int(x) for x in l[11:]]) for l in lines]
    log.case('D', 'kernel parameters marshalled by ctypes == launch records (stub log of the u32 args, grids, blocks)',
             rec == logged, {'recorded': rec[:2], 'stub_saw': logged[:2]})
    with open(os.path.join(run_dir, 'tests', 'INFO.json')) as f:
        info = json.load(f)
    log.case('D', 'JIT log buffers / wall time / device attributes read back through ctypes',
             'stub JIT' in json.dumps(info['modules']) and info['device']['name'].startswith('STUB') and
             info['device']['compute_capability'] == [7, 5], {'jit': info['modules']['T7']['jit']})
    rep_path = os.path.join(run_dir, 'check_report_selftest.json')
    rc = C.main([os.path.join(run_dir, 'transfer.tar.xz'), '--out', rep_path, '--quiet'])
    with open(rep_path) as f:
        rep = json.load(f)
    log.case('D', 'checker: T7 (emulated by the stub) PASS, T1 (kernel not executed by the stub) FAIL -> verdict FAIL',
             rep['tests']['T7']['status'] == 'PASS' and rep['tests']['T1']['status'] == 'FAIL' and rep['verdict'] == 'FAIL'
             and rc == 1, {t: rep['tests'][t]['status'] for t in ('T1', 'T7')})


# ======================================================================= main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip', default='', help='comma list of stages to skip (A,B,C,D)')
    ap.add_argument('--runs-dir', default=os.path.join(HERE, 'selftest_runs'))
    ap.add_argument('--receipt-dir', default=os.path.join(HERE, 'receipts'))
    a = ap.parse_args()
    skip = set(x.strip().upper() for x in a.skip.split(',') if x.strip())
    stamp = now()
    root = os.path.join(a.runs_dir, stamp)
    os.makedirs(root)
    log = Log()
    t0 = time.time()
    log.say('M7 selftest %s (python %s) root %s' % (stamp, sys.version.split()[0], root))
    orc = C.Oracles(ROOT)
    log.say('oracles: ' + json.dumps({k: {'loaded': v['loaded'], 'sha256': (v.get('sha256') or '')[:16],
                                          'reason': v.get('reason')} for k, v in orc.status.items()}))
    stages = {}
    for st, fn in (('A', lambda: stage_a(log, False)), ('B', lambda: stage_b(log, root)),
                   ('C', lambda: stage_c(log, root, orc)), ('D', lambda: stage_d(log, root))):
        if st in skip:
            log.say('stage %s skipped' % st)
            continue
        ts = time.time()
        log.say('== stage %s' % st)
        try:
            fn()
        except Exception as e:
            import traceback
            log.case(st, 'stage %s raised' % st, False, traceback.format_exc()[-1500:])
        stages[st] = round(time.time() - ts, 1)
    ok = all(c['ok'] for c in log.cases)
    receipt = {'schema': R.SCHEMA + '.selftest', 'utc': stamp, 'ok': ok, 'cases': log.cases, 'stage_seconds': stages,
               'total_seconds': round(time.time() - t0, 1), 'python': sys.version, 'root': root,
               'skipped_stages': sorted(skip),
               'files_sha256': {n: G.file_sha(os.path.join(HERE, n)) for n in G.SCRIPT_FILES + ['stub/libcuda_stub.c']},
               'oracles': orc.status, 'shared_catalogue_sha256': G.file_sha(CAT),
               'checker_version': getattr(C, 'CHECKER_VERSION', None),
               'preserved_v1_sha256': {n: G.file_sha(os.path.join(HERE, n)) for n in ('check_results_v1.py', 'selftest_v1.py')}}
    rdir = a.receipt_dir
    os.makedirs(rdir, exist_ok=True)
    jp = os.path.join(rdir, 'selftest_%s.json' % stamp)
    with open(jp, 'w') as f:
        json.dump(receipt, f, indent=1, sort_keys=True, default=str)
    log.say('selftest %s: %d cases, %d not ok, %.0f s -> %s' % ('PASSED' if ok else 'FAILED', len(log.cases),
                                                             sum(1 for c in log.cases if not c['ok']), time.time() - t0, jp))
    with open(os.path.join(rdir, 'selftest_%s.txt' % stamp), 'w') as f:
        f.write('\n'.join(log.lines) + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
