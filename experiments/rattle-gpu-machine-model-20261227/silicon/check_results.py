#!/usr/bin/env python3
"""check_results.py -- check an M7 silicon results folder (or its transfer.tar.xz) on review host.

    python3 -I check_results.py <results_dir | transfer.tar.xz> [--out report.json]
                                [--oracle-root DIR] [--no-oracles]

For every test it (1) verifies the transfer: each raw array is decoded and must match the sha256
recorded on the GPU host, the configuration arrays are regenerated and must match the sha256s
recorded at launch time, and the PTX is regenerated from kernels.py and must match the sha256s of
the PTX that was JIT-compiled; (2) compares the observations with INDEPENDENT Python references
written in this file (shfl rule of shared/SHFL_SPEC.md, vote/match definitions, barrier
expectations, atomic totals/permutation/linearisation, litmus outcome codes with an SC
enumerator and the catalogue verdicts, a second T6 interpreter, grid linearisation); and (3) where
present, compares them with the proved oracles through ctypes.  A missing oracle is reported as
NOT_CHECKED, never as passed.  An observed litmus outcome that the model forbids is reported as a
FINDING.  Exit status: 0 PASS, 1 FAIL, 2 FINDINGS, 3 incomplete / integrity problem.

Version 2 (2026-12-27, after the silicon review; version 1 is kept byte-identical as check_results_v1.py,
the checker that produced run 1's first report).  Added, everything else unchanged:
  * T5: the aggregate histogram (the one the verdicts use) must equal the sum of the per-launch histograms;
  * T5: soft-barrier timeouts are a WARN row (a PASS row when there are none);
  * T4: a PASS/FAIL row for the m5 CAS oracle: every contender's CAS is folded through gpu_mm_atomics_cas
    (winner first) and must reproduce each word's final value and every returned old value;
  * T4: the .s32 atom.max/min are compared with the m5 oracle when it exports .s32 symbols
    (gpu_mm_atomics_max_s32 / _min_s32); otherwise a NOT_CHECKED row says so;
  * oracles: every loaded oracle .so must hash to library_sha256 of its runs/final/build_receipt.json
    (status passed, unproved_option_used false) and must export every required symbol, else ERROR;
    a required symbol missing from a LOADED oracle is an ERROR in the test rows too, never silent.
    A missing (not built) oracle library is still NOT_CHECKED, as before;
  * provenance: if this checker was revised after a run, the run's copy must be preserved byte-identical
    as check_results_v1.py (the checker never runs on the GPU host; run_gpu.py does not import it).
"""
import argparse
import array
import collections
import ctypes
import io
import json
import lzma
import os
import re
import sys
import tarfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402  (configuration regeneration + codec decoding only)

M32 = 0xFFFFFFFF
SENT = 0xFFFFFFFF
DEFAULT_ORACLE_ROOT = os.path.normpath(os.path.join(HERE, '..'))
ORACLES = {
    'm2_warp': ('m2-warp/runs/final/gpu_mm_warp_proved.so', {
        'gpu_mm_warp_shfl_src': ('u32', ['u32', 'u32', 'u32', 'u32']),
        'gpu_mm_warp_ballot': ('u32', ['u32', 'u32'])}),
    'm6_memmodel': ('m6-memmodel/runs/final/gpu_mm_memmodel_proved.so', {
        'gpu_mm_memmodel_allowed': ('u32', ['u32', 'u32'])}),
    'm5_atomics': ('m5-atomics/runs/final/gpu_mm_atomics_proved.so', {
        'gpu_mm_atomics_add': ('u32', ['u32', 'u32']),
        'gpu_mm_atomics_max': ('u32', ['u32', 'u32']),
        'gpu_mm_atomics_min': ('u32', ['u32', 'u32']),
        'gpu_mm_atomics_cas': ('u32', ['u32', 'u32', 'u32'])}),
    'm1_grid': ('m1-grid/runs/final/gpu_mm_grid_proved.so', {
        'gpu_mm_grid_thread_linear': ('u64', ['u32', 'u32', 'u32', 'u32', 'u32', 'u32']),
        'gpu_mm_grid_lane': ('u32', ['u64']),
        'gpu_mm_grid_warp': ('u64', ['u64'])}),
}
OPTIONAL_SYMBOLS = {      # compared when the oracle exports them; their absence is reported, never an error
    'm5_atomics': {'gpu_mm_atomics_max_s32': ('u32', ['u32', 'u32']),
                   'gpu_mm_atomics_min_s32': ('u32', ['u32', 'u32'])}}
CHECKER_VERSION = 'm7-check-2'
CT = {'u32': ctypes.c_uint32, 'u64': ctypes.c_uint64}
PASS, FAIL, WARN, NOT_RUN, ERROR, FINDING, NOT_CHECKED = ('PASS', 'FAIL', 'WARN', 'NOT_RUN', 'ERROR', 'FINDING',
                                                         'NOT_CHECKED')


# =========================================================================== oracles
class Oracles(object):
    def __init__(self, root, disabled=False):
        self.status = {}
        self.fns = {}
        for key, (rel, syms) in sorted(ORACLES.items()):
            path = os.path.join(root, rel)
            st = {'path': path, 'loaded': False, 'symbols': {}}
            self.status[key] = st
            if disabled:
                st['reason'] = 'disabled by --no-oracles'
                continue
            if not os.path.exists(path):
                st['reason'] = 'missing (not built yet)'
                continue
            try:
                with open(path, 'rb') as f:
                    st['sha256'] = R.sha256(f.read())
                br = os.path.join(os.path.dirname(path), 'build_receipt.json')
                st['binding'] = {'build_receipt': br, 'receipt_present': os.path.exists(br)}
                if os.path.exists(br):
                    with open(br) as f:
                        b = json.load(f)
                    st['build_receipt'] = {k: b.get(k) for k in ('crate', 'status', 'upto', 'compiler_sha256')}
                    st['binding'].update({k: b.get(k) for k in ('library_sha256', 'status', 'unproved_option_used')})
                lib = ctypes.CDLL(path)
                st['loaded'] = True
            except Exception as e:
                st['reason'] = 'load failed: %r' % (e,)
                continue
            bd = st['binding']
            bd['sha256_matches_library_sha256'] = bd.get('library_sha256') == st['sha256']
            bd['bound'] = bool(bd['receipt_present'] and bd['sha256_matches_library_sha256'] and
                               bd.get('status') == 'passed' and bd.get('unproved_option_used') is False)
            for sym, (res, args) in syms.items():
                try:
                    f = getattr(lib, sym)
                    f.restype = CT[res]
                    f.argtypes = [CT[x] for x in args]
                    self.fns[sym] = f
                    st['symbols'][sym] = 'present'
                except AttributeError:
                    st['symbols'][sym] = 'missing'
            st['missing_required_symbols'] = sorted(s for s, v in st['symbols'].items() if v == 'missing')
            for sym, (res, args) in sorted(OPTIONAL_SYMBOLS.get(key, {}).items()):
                try:
                    f = getattr(lib, sym)
                    f.restype = CT[res]
                    f.argtypes = [CT[x] for x in args]
                    self.fns[sym] = f
                    st.setdefault('optional_symbols', {})[sym] = 'present'
                except AttributeError:
                    st.setdefault('optional_symbols', {})[sym] = 'absent'

    def get(self, sym):
        return self.fns.get(sym)


def _missing_status(orc, key, syms):
    """Status of an oracle row whose function(s) are unavailable: ERROR when the oracle library IS loaded but
    does not export a required symbol (a wrong or broken oracle must never pass silently); NOT_CHECKED when
    the library is not loaded at all (not built yet, or --no-oracles)."""
    st = (getattr(orc, 'status', None) or {}).get(key, {})
    if st.get('loaded') and any(st.get('symbols', {}).get(s) == 'missing' for s in syms):
        return ERROR
    return NOT_CHECKED


def _missing_detail(orc, key, syms):
    st = (getattr(orc, 'status', None) or {}).get(key, {})
    miss = [s for s in syms if st.get('symbols', {}).get(s) == 'missing'] if st.get('loaded') else []
    if miss:
        return 'REQUIRED ORACLE SYMBOL(S) MISSING from the loaded library %s: %s' % (st.get('path'), ', '.join(miss))
    return orc.why(key, syms[0])


# =========================================================================== independent references
def ref_shfl(mode, lane, b, c):
    """Literal transcription of the PTX pseudocode (5-bit fields, signed j)."""
    bval = b & 0x1f
    cval = c & 0x1f
    segmask = (c >> 8) & 0x1f
    max_lane = (lane & segmask) | (cval & (0x1f & ~segmask))
    min_lane = lane & segmask
    if mode == 0:
        j = lane - bval
        pval = j >= max_lane
    elif mode == 1:
        j = lane + bval
        pval = j <= max_lane
    elif mode == 2:
        j = lane ^ bval
        pval = j <= max_lane
    else:
        j = min_lane | (bval & (0x1f & ~segmask))
        pval = j <= max_lane
    if not pval:
        j = lane
    return j, pval


def lanes_of(m):
    return [i for i in range(32) if (m >> i) & 1]


def ref_t3_hash(seed, a, b, c):
    x = seed
    x ^= (a * 0x9E3779B1) % 4294967296
    x ^= (b * 0x85EBCA77) % 4294967296
    x ^= (c * 0xC2B2AE3D) % 4294967296
    x ^= x >> 16
    x = (x * 0x7FEB352D) % 4294967296
    x ^= x >> 15
    x = (x * 0x846CA68B) % 4294967296
    x ^= x >> 16
    return x


# ---- litmus: own parser, SC enumerator and outcome codes (independent of silicon_ref)
def lit_parse(test_json):
    threads = []
    for s in test_json['threads']:
        ops = []
        for part in [p.strip() for p in s.split(';') if p.strip()]:
            m = re.match(r'^st\.(rlx|rel) ([xy])=(\d+)$', part)
            if m:
                ops.append(('W', m.group(2), int(m.group(3))))
                continue
            m = re.match(r'^r(\d)=ld\.(rlx|acq) ([xy])$', part)
            if m:
                ops.append(('R', m.group(3), int(m.group(1))))
                continue
            if re.match(r'^F\.(ar|sc)$', part):
                ops.append(('F',))
                continue
            raise ValueError('litmus op %r' % part)
        threads.append(ops)
    obs = []
    for o in test_json['observables']:
        m = re.match(r'^r(\d)==(\d+)$', o)
        if m:
            obs.append(('reg', int(m.group(1)), int(m.group(2))))
            continue
        m = re.match(r'^final ([xy])==(\d+)$', o)
        obs.append(('fin', m.group(1), int(m.group(2))))
    return threads, obs


def lit_code(obs, regs, fx, fy):
    code = 0
    for i, o in enumerate(obs):
        v = regs.get(o[1]) if o[0] == 'reg' else (fx if o[1] == 'x' else fy)
        if v == o[2]:
            code |= 1 << i
    return code


def lit_sc_codes(threads, obs):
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
            out.add(lit_code(obs, regs, mem['x'], mem['y']))
    go(tuple(0 for _ in threads), {'x': 0, 'y': 0}, {})
    return out


def lit_key_ok(threads, key):
    """Valid instance: every register read by the test holds 0 or a value written to that location,
    unused register slots are untouched (0xff), finals are a written value (or 0 if never written)."""
    written = {'x': set(), 'y': set()}
    used = {}
    for th in threads:
        for op in th:
            if op[0] == 'W':
                written[op[1]].add(op[2])
            elif op[0] == 'R':
                used[op[2]] = op[1]
    for k in range(4):
        if k in used:
            if key[k] != 0 and key[k] not in written[used[k]]:
                return False
        elif key[k] != 0xFF:
            return False
    for loc, v in (('x', key[4]), ('y', key[5])):
        if (written[loc] and v not in written[loc]) or (not written[loc] and v != 0):
            return False
    return True


# ---- T6: second interpreter (independent re-implementation of the AST semantics)
def _ev(e, v, x, lane):
    tag = e[0]
    if tag == 'v':
        return v[e[1]]
    if tag == 'c':
        return e[1] % 4294967296
    if tag == 'x':
        return x
    if tag == 'lane':
        return lane
    if tag == 'bin':
        a, b = _ev(e[2], v, x, lane), _ev(e[3], v, x, lane)
        return {'add': lambda: (a + b) % 4294967296, 'sub': lambda: (a - b) % 4294967296,
                'mul': lambda: (a * b) % 4294967296, 'xor': lambda: a ^ b, 'and': lambda: a & b,
                'or': lambda: a | b}[e[1]]()
    a, s = _ev(e[2], v, x, lane), e[3]
    if e[1] == 'shl':
        return (a * (1 << s)) % 4294967296
    if e[1] == 'shr':
        return a // (1 << s)
    return ((a * (1 << s)) % 4294967296) | (a // (1 << (32 - s)))


def _cd(c, v, x, lane):
    if c[0] == 'bit':
        return (_ev(c[1], v, x, lane) // (1 << c[2])) % 2 == 1
    if c[0] == 'not':
        return not _cd(c[1], v, x, lane)
    a, b = _ev(c[2], v, x, lane), _ev(c[3], v, x, lane)
    if c[1] == 'lts':
        a = a - 4294967296 if a >= 2147483648 else a
        b = b - 4294967296 if b >= 2147483648 else b
        return a < b
    return {'eq': a == b, 'ne': a != b, 'ltu': a < b, 'leu': a <= b, 'gtu': a > b}[c[1]]


class _Brk(Exception):
    pass


class _Cnt(Exception):
    pass


def _run(stmts, v, x, lane):
    for s in stmts:
        if s[0] == 'set':
            v[s[1]] = _ev(s[2], v, x, lane)
        elif s[0] == 'if':
            _run(s[2] if _cd(s[1], v, x, lane) else s[3], v, x, lane)
        elif s[0] == 'while':
            n = 0
            while _cd(s[1], v, x, lane) and n < s[3]:
                try:
                    _run(s[2], v, x, lane)
                except _Cnt:
                    pass
                except _Brk:
                    break
                n += 1
        elif s[0] == 'break':
            raise _Brk()
        else:
            raise _Cnt()


def ref_t6_thread(prog, x, lane):
    v = [x, lane, x ^ 0x9E3779B9, 0, (lane * 0x01000193) % 4294967296, 0x12345678]
    _run(prog, v, x, lane)
    return v


# =========================================================================== results loading / decoding
class Results(object):
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.files = {}
        if os.path.isdir(path):
            for dp, dn, fns in os.walk(path):
                for fn in fns:
                    full = os.path.join(dp, fn)
                    rel = os.path.relpath(full, path).replace(os.sep, '/')
                    if rel.endswith(('.json', '.xz', '.bin.z')) and not rel.startswith('check_report'):
                        with open(full, 'rb') as f:
                            self.files[rel] = f.read()
        else:
            with tarfile.open(path, 'r:*') as tf:
                for m in tf.getmembers():
                    parts = m.name.split('/')
                    if not m.isfile():
                        continue
                    if m.name.startswith('/') or '..' in parts or len(parts) < 2:
                        raise ValueError('unsafe member name in archive: %r' % m.name)
                    self.files['/'.join(parts[1:])] = tf.extractfile(m).read()
        self._parse()

    @classmethod
    def from_files(cls, files, path='<memory>'):
        self = cls.__new__(cls)
        self.path = path
        self.files = files
        self._parse()
        return self

    def _parse(self):
        self.meta = json.loads(self.files['run_meta.json'].decode())
        self.receipt = json.loads(self.files['receipt.json'].decode()) if 'receipt.json' in self.files else {}
        self.tests = {}
        for rel, b in self.files.items():
            if rel.startswith('tests/') and rel.endswith('.json'):
                self.tests[rel[6:-5]] = json.loads(b.decode())
        self.index = {}
        if 'pack/index.json' in self.files:
            self.index = json.loads(self.files['pack/index.json'].decode())['entries']
        self.prof_name = self.meta['profile']
        self.prof = R.profile(self.prof_name)
        self.seed = self.meta['seed']
        self.integrity = []
        self._cache = {}

    def raw(self, name):
        if name in self._cache:
            return self._cache[name]
        data = None
        ent = self.index.get(name)
        if ent is not None and ent.get('local_only'):
            rf = ent.get('raw_file_on_gpu_host')
            if rf and rf in self.files:
                ent = None
            else:
                self._cache[name] = None
                return None
        try:
            if ent is not None:
                body = lzma.decompress(self.files[ent['file']])
                if ent['codec'] == 'xor':
                    data = R.xor_bytes(body, R.predict(ent['pred'], self.prof_name, self.seed))
                else:
                    data = body
                want = ent['sha256']
            else:
                for rec in self.tests.values():
                    if name in rec.get('raw', {}):
                        e = rec['raw'][name]
                        data = zlib.decompress(self.files[e['file']])
                        want = e['sha256']
                        break
                else:
                    self.integrity.append({'array': name, 'problem': 'absent'})
                    self._cache[name] = None
                    return None
        except Exception as e:
            self.integrity.append({'array': name, 'problem': 'decode error %r' % (e,)})
            self._cache[name] = None
            return None
        if R.sha256(data) != want:
            self.integrity.append({'array': name, 'problem': 'sha256 mismatch after decoding'})
            data = None
        self._cache[name] = data
        return data

    def u32(self, name):
        b = self.raw(name)
        return None if b is None else R.bytes_u32(b)


class TR(object):
    def __init__(self, test):
        self.test = test
        self.checks = []
        self.oracle = []
        self.info = {}

    def check(self, name, ok, detail=None, status=None):
        self.checks.append({'name': name, 'status': status or (PASS if ok else FAIL), 'detail': detail})
        return ok

    def ocheck(self, name, status, detail=None):
        self.oracle.append({'name': name, 'status': status, 'detail': detail})

    def status(self):
        sts = [c['status'] for c in self.checks] + [o['status'] for o in self.oracle]
        for s in (ERROR, FAIL, FINDING, WARN):
            if s in sts:
                return s
        return PASS if self.checks else NOT_RUN

    def as_dict(self):
        return {'status': self.status(), 'checks': self.checks, 'oracle_checks': self.oracle, 'info': self.info}


def _launch_u32(rec, label):
    for l in rec.get('launches', []):
        if l['label'] == label:
            return l['u32_args']
    return None


# =========================================================================== T1
def check_t1(res, tr, orc):
    rec = res.tests['T1']
    f_or = orc.get('gpu_mm_warp_shfl_src')
    total = nm = o_ref = o_obs = 0
    bad, obad = [], []
    for m in range(4):
        mn = R.SHFL_MODES[m]
        warps = R.t1_warps(res.prof, m, res.seed)
        tr.check('T1.%s configuration (b,c per lane) regenerates to the sha256 recorded at launch' % mn,
                 R.sha256(R.t1_params_bytes(warps)) == rec['params'].get('t1_bc_m%d_sha256' % m))
        args = _launch_u32(rec, 't1_' + mn)
        salt = (0xA5 << 24) | (m << 21)
        tr.check('T1.%s launch scalars (salt, nwarps)' % mn, args == [salt, len(warps)], {'recorded': args})
        d, p = res.u32('t1_d_m%d' % m), res.raw('t1_p_m%d' % m)
        if d is None or p is None or len(d) != 32 * len(warps) or len(p) != 32 * len(warps):
            tr.check('T1.%s raw arrays present and complete' % mn, False, status=ERROR)
            continue
        for wi, wd in enumerate(warps):
            base = salt ^ (wi << 5)
            c = wd[3]
            for lane in range(32):
                b = wd[2][lane] if wd[0] == 'v' else wd[2]
                j, pv = ref_shfl(m, lane, b, c)
                i = wi * 32 + lane
                k = d[i] ^ base
                ok = k == j and p[i] == (1 if pv else 0)
                if not ok:
                    nm += 1
                    if len(bad) < 25:
                        bad.append({'mode': mn, 'warp': wi, 'kind': wd[0], 'lane': lane, 'b': b, 'c': c,
                                    'observed_src': k if k < 32 else 'foreign value %#x' % d[i],
                                    'observed_p': p[i], 'expected_src': j, 'expected_p': int(pv)})
                if f_or is not None:
                    o = f_or(m, lane, b & M32, c & M32)
                    if o != (j | (int(pv) << 5)):
                        o_ref += 1
                        if len(obad) < 10:
                            obad.append({'mode': mn, 'lane': lane, 'b': b, 'c': c, 'oracle': o, 'reference': j | (int(pv) << 5)})
                    if o != ((k if k < 32 else 64) | (p[i] << 5)):
                        o_obs += 1
        total += 32 * len(warps)
    tr.info['lanes_checked'] = total
    tr.check('T1 observed (source lane, predicate) == SHFL_SPEC reference for every lane (%d lanes)' % total,
             nm == 0, {'mismatches': nm, 'first': bad})
    if f_or is None:
        tr.ocheck('m2 gpu_mm_warp_shfl_src vs observed and vs reference', _missing_status(orc, 'm2_warp', ['gpu_mm_warp_shfl_src']),
                  _missing_detail(orc, 'm2_warp', ['gpu_mm_warp_shfl_src']))
    else:
        tr.ocheck('m2 gpu_mm_warp_shfl_src == independent reference (%d lanes)' % total, PASS if o_ref == 0 else FAIL,
                  {'disagreements': o_ref, 'first': obad})
        tr.ocheck('m2 gpu_mm_warp_shfl_src == observed silicon (%d lanes)' % total, PASS if o_obs == 0 else FAIL,
                  {'disagreements': o_obs})


# =========================================================================== T2
def check_t2(res, tr, orc):
    rec = res.tests['T2']
    cfgs, vals = R.t2_warps(res.prof, res.seed)
    na = res.prof['t2_warps_a']
    f_bal = orc.get('gpu_mm_warp_ballot')
    fields = ['ballot', 'ballot_not', 'activemask', 'match_any', 'match_all_d', 'pred_flags', 'laneid', 'marker']
    mism = collections.Counter()
    first = []
    am = collections.Counter()
    o_ref = o_obs = 0
    nlanes = npart = 0
    struct_ok = True
    for c in cfgs:
        at, ae, ex, mt, me = c['at'], c['ae'], c['ex'], c['mt'], c['me']
        if at & ae or at & ex or ae & ex or at & ~mt & M32 or mt & ~(at | ex) & M32 or ae & ~me & M32 \
                or me & ~(ae | ex) & M32 or (c['flags'] & 1 and mt & ex) or (c['flags'] & 2 and me & ex):
            struct_ok = False
    tr.check('T2 configurations satisfy the safety invariants (A subset M subset A|exited; warp-sync only without exited lanes)', struct_ok)
    for part, lo, hi in (('a', 0, na), ('b', na, len(cfgs))):
        tr.check('T2.%s configuration regenerates to the recorded sha256' % part,
                 R.sha256(R.t2_cfg_bytes(cfgs[lo:hi])) == rec['params'].get('t2_cfg_%s_sha256' % part) and
                 R.sha256(R.t2_val_bytes(vals[lo:hi])) == rec['params'].get('t2_val_%s_sha256' % part))
        out = res.u32('t2_out_' + part)
        if out is None or len(out) != (hi - lo) * 256:
            tr.check('T2.%s raw array present and complete' % part, False, status=ERROR)
            continue
        for wi in range(hi - lo):
            c, V = cfgs[lo + wi], vals[lo + wi]
            for lane in range(32):
                nlanes += 1
                got = out[(wi * 32 + lane) * 8:(wi * 32 + lane) * 8 + 8]
                bit = 1 << lane
                if c['ex'] & bit or not (c['at'] | c['ae']) & bit:
                    exp = [SENT] * 6 + [lane, 0xE00 if c['ex'] & bit else 0xD00]
                    S = None
                else:
                    M, mark = (c['mt'], 0x100) if c['at'] & bit else (c['me'], 0x200)
                    S = M & ~c['ex'] & M32
                    P = c['P']
                    ls = lanes_of(S)
                    ptrue = [k for k in ls if (P >> k) & 1]
                    bal = sum(1 << k for k in ptrue)
                    nbal = sum(1 << k for k in ls if not (P >> k) & 1)
                    anyp, allp = len(ptrue) > 0, len(ptrue) == len(ls)
                    flags = int(anyp) | int(allp) << 1 | int(allp or not anyp) << 2 | \
                        int(len(ptrue) < len(ls)) << 3 | int(not anyp) << 4
                    same = [k for k in ls if V[k] == V[lane]]
                    alleq = len(same) == len(ls)
                    flags |= int(alleq) << 5
                    exp = [bal, nbal, S, sum(1 << k for k in same), S if alleq else 0, flags, lane, mark]
                    npart += 1
                for fi in range(8):
                    if fi == 2 and S is not None:
                        a = got[2]
                        if a == S:
                            am['equal_to_participating_set'] += 1
                        elif a & ~S & M32 == 0 and (a >> lane) & 1:
                            am['proper_subset_containing_self'] += 1
                        else:
                            am['invalid'] += 1
                            mism['activemask'] += 1
                            if len(first) < 25:
                                first.append({'part': part, 'warp': wi, 'lane': lane, 'field': 'activemask',
                                              'observed': a, 'participating_set': S})
                        continue
                    if got[fi] != exp[fi]:
                        mism[fields[fi]] += 1
                        if len(first) < 25:
                            first.append({'part': part, 'warp': wi, 'lane': lane, 'field': fields[fi],
                                          'observed': got[fi], 'expected': exp[fi], 'cfg': c})
                if S is not None and f_bal is not None:
                    for pred, idx, e in ((c['P'], 0, exp[0]), (~c['P'] & M32, 1, exp[1])):
                        o = f_bal(S, pred)
                        o_ref += o != e
                        o_obs += o != got[idx]
    tr.info.update({'lanes_checked': nlanes, 'participating_lanes': npart, 'activemask': dict(am)})
    tr.check('T2 ballot/any/all/uni/match.any/match.all/laneid/path == reference for every lane (%d lanes, %d participating)'
             % (nlanes, npart), sum(v for k, v in mism.items() if k != 'activemask') == 0,
             {'mismatches_by_field': dict(mism), 'first': first})
    tr.check('T2 activemask contains own lane and only participating lanes', am['invalid'] == 0, dict(am))
    if am['proper_subset_containing_self']:
        tr.check('T2 activemask == full participating set (SIMT-stack expectation)', False,
                 'some lanes reported a proper subset (allowed by the PTX ISA wording, differs from a reconverged SIMT stack)',
                 status=WARN)
    if f_bal is None:
        tr.ocheck('m2 gpu_mm_warp_ballot vs observed and vs reference', _missing_status(orc, 'm2_warp', ['gpu_mm_warp_ballot']),
                  _missing_detail(orc, 'm2_warp', ['gpu_mm_warp_ballot']))
    else:
        tr.ocheck('m2 gpu_mm_warp_ballot(active, pred) == reference', PASS if o_ref == 0 else FAIL, {'disagreements': o_ref})
        tr.ocheck('m2 gpu_mm_warp_ballot(active, pred) == observed ballot words', PASS if o_obs == 0 else FAIL,
                  {'disagreements': o_obs})


# =========================================================================== T3
def check_t3(res, tr, orc):
    rec = res.tests['T3']
    plan = R.t3_plan(res.prof, res.seed)
    tr.check('T3 plan regenerates to the recorded plan', rec['params'].get('t3_plan') == plan)
    n, R_, nchk, big = plan['ctas'], plan['rounds'], plan['nchk'], plan['loop_ctas_big']
    exp = {}
    pc = []
    for cta in range(n):
        tab = [[ref_t3_hash(plan['seed_pc'], cta, r, i) for i in range(512)] for r in range(R_)]
        rowsum = [sum(row) for row in tab]
        for tid in range(256):
            if tid < 128:
                pc.append((0, 0, R_, 1))
            else:
                q = tid - 128
                if nchk == 512:     # i -> (q + 13 i) mod 512 is a bijection: every word is read once per round
                    cs = sum(rowsum)
                else:
                    cs = sum(tab[r][(q + 13 * i) % 512] for r in range(R_) for i in range(nchk))
                pc.append((0, cs % 4294967296, R_, 2))
    exp['t3_pc'] = pc
    it = plan['named_iters']
    nmv = []
    for cta in range(n):
        tab = [[ref_t3_hash(plan['seed_nm'], cta, k, i) for i in range(256)] for k in range(it)]
        for tid in range(256):
            g, loc = tid // 128, tid % 128
            cs = sum(tab[k][g * 128 + (loc + 1 + 7 * k) % 128] for k in range(it))
            nmv.append((0, cs % 4294967296, it, g))
    exp['t3_nm'] = nmv
    for ntid, ctas in ((256, n), (1024, big)):
        lp = []
        it = plan['loop_iters']
        for cta in range(ctas):
            tab = [[ref_t3_hash(plan['seed_lp'], cta, k, i) for i in range(ntid)] for k in range(it)]
            for tid in range(ntid):
                cs = sum(tab[k][(tid + 1 + 97 * k) % ntid] for k in range(it))
                lp.append((0, cs % 4294967296, it, 0))
        exp['t3_lp%d' % ntid] = lp
    xs = R.t3_scan_inputs(plan)
    scan, tot = [], []
    for cta in range(n):
        acc = 0
        for tid in range(256):
            acc = (acc + xs[cta * 256 + tid]) % 4294967296
            scan.append(acc)
        tot.append(acc)
    for L in range(plan['launches']):
        for key, nm in (('t3_pc', 'prodcons bar.arrive/bar.sync named barriers 1,2 (count 256)'),
                        ('t3_nm', 'two named barriers 3,4 with thread count 128'),
                        ('t3_lp256', 'bar.sync 0 in a loop (256 threads)'),
                        ('t3_lp1024', 'bar.sync 0 in a loop (1024 threads)')):
            got = res.u32('%s_L%d' % (key, L))
            e = exp[key]
            if got is None or len(got) != 4 * len(e):
                tr.check('T3 %s launch %d raw array present' % (key, L), False, status=ERROR)
                continue
            bad = [(i, tuple(got[4 * i:4 * i + 4]), e[i]) for i in range(len(e)) if tuple(got[4 * i:4 * i + 4]) != e[i]]
            consumers_bad = sum(got[4 * i] for i in range(len(e)))
            tr.check('T3 %s launch %d: every thread saw every value it checked; records == reference' % (nm, L),
                     not bad, {'bad_threads': len(bad), 'sum_of_device_mismatch_counters': consumers_bad,
                               'first': [{'thread': i, 'observed': g, 'expected': x} for i, g, x in bad[:10]]})
        gs, gt = res.u32('t3_scan_L%d' % L), res.u32('t3_tot_L%d' % L)
        tr.check('T3 race-free scan/reduction launch %d == reference prefix sums and totals' % L,
                 gs is not None and gt is not None and list(gs) == scan and list(gt) == tot)
    for key in ('t3_pc', 't3_nm', 't3_lp256', 't3_lp1024', 't3_scan', 't3_tot'):
        shas = set(rec['raw'].get('%s_L%d' % (key, L), {}).get('sha256') for L in range(plan['launches']))
        tr.check('T3 %s identical on every one of %d launches' % (key, plan['launches']), len(shas) == 1 and None not in shas)


# =========================================================================== T4
def _s32(x):
    return x - 4294967296 if x >= 2147483648 else x


def check_t4(res, tr, orc):
    rec = res.tests['T4']
    p = R.t4_plan(res.prof, res.seed)
    tr.check('T4 inputs regenerate to the recorded sha256',
             R.sha256(R.u32_bytes(p['chain_v'])) == rec['params'].get('t4_chain_v_sha256') and
             R.sha256(R.u32_bytes(p['mm_v'])) == rec['params'].get('t4_mm_v_sha256'))
    f_add, f_max, f_min, f_cas = (orc.get('gpu_mm_atomics_add'), orc.get('gpu_mm_atomics_max'),
                                  orc.get('gpu_mm_atomics_min'), orc.get('gpu_mm_atomics_cas'))
    init_chain = 0xE0000000
    ref_final = init_chain
    for v in p['chain_v']:
        ref_final = (ref_final + v) % 4294967296
    mm_init = [0x00000000, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF]
    ref_mm = [max([mm_init[0]] + p['mm_v']), min([mm_init[1]] + p['mm_v']),
              max([_s32(mm_init[2])] + [_s32(v) for v in p['mm_v']]) % 4294967296,
              min([_s32(mm_init[3])] + [_s32(v) for v in p['mm_v']]) % 4294967296]
    orc_rows = []
    if f_add is not None:
        o = init_chain
        for v in p['chain_v']:
            o = f_add(o, v)
        orc_rows.append(('m5 gpu_mm_atomics_add fold == reference chain total', o == ref_final))
    if f_max is not None and f_min is not None:
        a, b = mm_init[0], mm_init[1]
        for v in p['mm_v']:
            a, b = f_max(a, v), f_min(b, v)
        orc_rows.append(('m5 gpu_mm_atomics_max/min (u32) fold == reference', [a, b] == ref_mm[:2]))
    f_smax, f_smin = orc.get('gpu_mm_atomics_max_s32'), orc.get('gpu_mm_atomics_min_s32')
    if f_smax is not None and f_smin is not None:
        a, b = mm_init[2], mm_init[3]
        for v in p['mm_v']:
            a, b = f_smax(a, v), f_smin(b, v)
        orc_rows.append(('m5 gpu_mm_atomics_max_s32/min_s32 (.s32) fold == reference', [a, b] == ref_mm[2:]))
    W = p['cas_words']
    cas = {'launches': 0, 'words': 0, 'oracle_calls': 0, 'words_disagreeing': 0, 'first': None}
    for L in range(p['launches']):
        ctr, tick, old = res.u32('t4_ctr_L%d' % L), res.u32('t4_tick_L%d' % L), res.u32('t4_old_L%d' % L)
        if ctr is None or tick is None or old is None:
            tr.check('T4 add launch %d raw arrays present' % L, False, status=ERROR)
        else:
            n = p['add_n']
            tr.check('T4 atom.add 1 by %d threads in %d CTAs: final == total (launch %d)' % (n, n // p['block'], L),
                     ctr[0] == n, {'final': ctr[0], 'expected': n})
            tr.check('T4 returned tickets are a permutation of 0..%d (launch %d)' % (n - 1, L),
                     sorted(tick) == list(range(n)), {'distinct': len(set(tick)), 'min': min(tick), 'max': max(tick)})
            tr.check('T4 red.add 1 by every thread: final == total (launch %d)' % L, ctr[1] == n, {'final': ctr[1]})
            tr.check('T4 atom.add of %d values (wrapping mod 2^32): final == sum (launch %d)' % (p['chain_n'], L),
                     ctr[2] == ref_final, {'final': ctr[2], 'expected': ref_final})
            nxt = {}
            for t in range(p['chain_n']):
                nxt.setdefault(old[t], []).append(t)
            cur, seen, okc = init_chain, 0, True
            while seen < p['chain_n']:
                ts = nxt.get(cur)
                if not ts or len(ts) != 1:
                    okc = False
                    break
                cur = (cur + p['chain_v'][ts[0]]) % 4294967296
                seen += 1
            tr.check('T4 atom.add returned values form one linearisation chain init -> ... -> final (launch %d)' % L,
                     okc and cur == ctr[2], {'chained': seen, 'of': p['chain_n']})
        olds, fin = res.u32('t4_mmold_L%d' % L), res.u32('t4_mmfin_L%d' % L)
        if olds is None or fin is None:
            tr.check('T4 minmax launch %d raw arrays present' % L, False, status=ERROR)
        else:
            tr.check('T4 atom.max/min .u32/.s32 finals == reference (launch %d)' % L, list(fin) == ref_mm,
                     {'final': list(fin), 'expected': ref_mm})
            vals = [set([mm_init[k]] + p['mm_v']) for k in range(4)]
            okm = True
            for t in range(p['minmax_n']):
                o = olds[4 * t:4 * t + 4]
                if any(o[k] not in vals[k] for k in range(4)) or o[0] > fin[0] or o[1] < fin[1] or \
                        _s32(o[2]) > _s32(fin[2]) or _s32(o[3]) < _s32(fin[3]):
                    okm = False
            tr.check('T4 every returned old value of atom.max/min is a prior value and bounded by the final (launch %d)' % L, okm)
        co, cf = res.u32('t4_casold_L%d' % L), res.u32('t4_casfin_L%d' % L)
        if co is None or cf is None:
            tr.check('T4 cas launch %d raw arrays present' % L, False, status=ERROR)
        else:
            okw, why = True, None
            for k in range(W):
                cont = [t for t in range(p['cas_n']) if t & (W - 1) == k]
                winners = [t for t in cont if co[t] == 0]
                if len(winners) != 1 or cf[k] != winners[0] + 1 or any(co[t] != cf[k] for t in cont if t != winners[0]):
                    okw, why = False, {'word': k, 'winners': winners[:5], 'final': cf[k]}
                    break
                if f_cas is not None:
                    # the v1 probes, then the fold: the winner's CAS first (it saw 0), every other contender after it
                    # (it saw the winner's value); each step must return the oracle's word value before it
                    bad_k = f_cas(0, 0, winners[0] + 1) != cf[k] or f_cas(cf[k], 0, 12345) != cf[k]
                    mem = 0
                    for t in [winners[0]] + [t for t in cont if t != winners[0]]:
                        bad_k = bad_k or co[t] != mem
                        mem = f_cas(mem, 0, t + 1)
                    bad_k = bad_k or mem != cf[k]
                    cas['words'] += 1
                    cas['oracle_calls'] += 2 + len(cont)
                    if bad_k:
                        cas['words_disagreeing'] += 1
                        if cas['first'] is None:
                            cas['first'] = {'launch': L, 'word': k, 'winner': winners[0], 'final': cf[k], 'oracle_final': mem}
            if f_cas is not None:
                cas['launches'] += 1
            tr.check('T4 atom.cas: exactly one winner per word (%d words x %d contenders), all others see the winner (launch %d)'
                     % (W, p['cas_n'] // W, L), okw, why)
        for tag, nm, allf in (('lk', 'one lane per warp', 0), ('la', 'all 32 lanes of each warp (ITS)', 1)):
            out, fin = res.u32('t4_%s_out_L%d' % (tag, L)), res.u32('t4_%s_fin_L%d' % (tag, L))
            if out is None or fin is None:
                tr.check('T4 lock %s launch %d raw arrays present' % (tag, L), False, status=ERROR)
                continue
            succ, tout, viol, tries = sum(out[0::4]), sum(out[1::4]), sum(out[2::4]), sum(out[3::4])
            iters = p['lock_iters'] if not allf else p['lockall_iters']
            parts = len(out) // 4
            tr.check('T4 CAS spinlock (%s): non-atomic counter == successful acquisitions, no mutual-exclusion violation, '
                     'lock released (launch %d)' % (nm, L),
                     fin[1] == succ and viol == 0 and fin[0] == 0 and all(out[4 * i] + out[4 * i + 1] <= iters for i in range(parts)),
                     {'counter': fin[1], 'acquisitions': succ, 'violations': viol, 'lock_word': fin[0],
                      'participants': parts, 'timeouts': tout, 'cas_attempts': tries})
            if tout:
                tr.check('T4 spinlock %s: no bounded-retry timeouts (launch %d)' % (nm, L), False,
                         {'threads_that_timed_out': tout}, status=WARN)
            elif succ != parts * iters:
                tr.check('T4 spinlock %s: all acquisitions completed (launch %d)' % (nm, L), False, status=FAIL)
    m5_req = ['gpu_mm_atomics_add', 'gpu_mm_atomics_max', 'gpu_mm_atomics_min', 'gpu_mm_atomics_cas']
    if not orc_rows and f_cas is None and _missing_status(orc, 'm5_atomics', m5_req) == NOT_CHECKED:
        tr.ocheck('m5 gpu_mm_atomics_* (add/max/min/cas)', NOT_CHECKED, orc.why('m5_atomics', 'gpu_mm_atomics_add'))
    else:
        for nm, syms in (('m5 gpu_mm_atomics_add fold vs reference chain total', ['gpu_mm_atomics_add']),
                         ('m5 gpu_mm_atomics_max/min (u32) fold vs reference', ['gpu_mm_atomics_max', 'gpu_mm_atomics_min']),
                         ('m5 gpu_mm_atomics_cas vs the observed CAS words', ['gpu_mm_atomics_cas'])):
            if any(orc.get(s) is None for s in syms):
                tr.ocheck(nm, _missing_status(orc, 'm5_atomics', syms), _missing_detail(orc, 'm5_atomics', syms))
    for nm, ok in orc_rows:
        tr.ocheck(nm, PASS if ok else FAIL)
    if f_cas is not None:
        tr.ocheck('m5 gpu_mm_atomics_cas: every contender\'s CAS folded through the oracle (winner first, from 0) '
                  'reproduces each word\'s final value and every returned old value (%d words in %d launches)'
                  % (cas['words'], cas['launches']),
                  (PASS if cas['words_disagreeing'] == 0 else FAIL) if cas['words'] else NOT_CHECKED,
                  cas if cas['words'] else dict(cas, reason='no CAS word reached the oracle comparison '
                                                            '(CAS data missing, or the reference check failed first)'))
    if f_smax is None or f_smin is None:
        st5 = (getattr(orc, 'status', None) or {}).get('m5_atomics', {})
        tr.ocheck('m5 .s32 atom.max/min vs the oracle', NOT_CHECKED,
                  {'reason': ('the loaded m5 oracle exports no .s32 max/min: m5 models the .u32 forms only '
                              '(m5-atomics/README.md)' if st5.get('loaded') else 'the m5 oracle is not loaded') +
                             '; the .s32 finals and returned old values are checked against the independent reference only',
                   'optional_symbols': st5.get('optional_symbols') or {}})


# =========================================================================== T5
def check_t5(res, tr, orc, catalogue_path):
    rec = res.tests['T5']
    with open(catalogue_path, 'rb') as f:
        craw = f.read()
    cat = json.loads(craw.decode())
    tr.check('T5 catalogue used on the GPU host == %s' % catalogue_path,
             R.sha256(craw) == rec['params'].get('catalogue_sha256'),
             {'gpu_side': rec['params'].get('catalogue_sha256'), 'geth_side': R.sha256(craw)})
    f_allowed = orc.get('gpu_mm_memmodel_allowed')
    if f_allowed is None:
        tr.ocheck('m6 gpu_mm_memmodel_allowed', _missing_status(orc, 'm6_memmodel', ['gpu_mm_memmodel_allowed']),
                  _missing_detail(orc, 'm6_memmodel', ['gpu_mm_memmodel_allowed']))
    table = []
    findings = []
    nsm = (res.receipt.get('device') or {}).get('sm_count') or res.tests.get('INFO', {}).get('device', {}).get('sm_count')
    for t in cat['tests']:
        tid = str(t['id'])
        r = rec.get('t5', {}).get(tid)
        threads, obs = lit_parse(t)
        if r is None:
            tr.check('T5 %s (%s) ran' % (tid, t['name']), False, status=ERROR)
            continue
        lay = r['layout']
        N, L = lay['N'], r['launches']
        hist = {tuple(bytes.fromhex(k)): v for k, v in r['hist'].items()}
        tot = sum(hist.values())
        tr.check('T5 %s: histogram covers launches x instances (%d x %d)' % (t['name'], L, N),
                 tot == L * N and len(r['per_launch']) == L and all(sum(h.values()) == N for h in r['per_launch']))
        pl_sum = collections.Counter()
        for h in r['per_launch']:
            pl_sum.update({tuple(bytes.fromhex(k)): v for k, v in h.items()})
        agg = {k: v for k, v in hist.items() if v}
        pls = {k: v for k, v in pl_sum.items() if v}
        hdiff = [k for k in sorted(set(agg) | set(pls)) if agg.get(k, 0) != pls.get(k, 0)]
        tr.check('T5 %s: aggregate histogram (the one the verdicts use) == sum of the %d per-launch histograms'
                 % (t['name'], len(r['per_launch'])), not hdiff,
                 {'keys_differing': len(hdiff),
                  'first': [{'key': '%02x%02x%02x%02x%02x%02x' % k, 'aggregate': agg.get(k, 0),
                             'sum_of_launches': pls.get(k, 0)} for k in hdiff[:5]]})
        roles = len(t['threads'])
        tr.check('T5 %s: every testing thread finished in every launch' % t['name'],
                 all(s[2] == N * roles for s in r['stats']), {'expected_per_launch': N * roles})
        spin_to = sum(s[0] for s in r['stats'])
        tr.info.setdefault('soft_barrier_timeouts', {})[t['name']] = spin_to
        tr.check('T5 %s: no soft-barrier timeouts (every testing thread saw all %d roles of its instance arrive within '
                 '%s polls)' % (t['name'], roles, r.get('spin_max', res.prof.get('t5_spin_max'))), spin_to == 0,
                 {'timeouts': spin_to, 'launches_with_timeouts': sum(1 for s in r['stats'] if s[0]),
                  'note': 'a timed-out thread runs its role anyway; its instance is valid but was not lined up'},
                 status=None if spin_to == 0 else WARN)
        if nsm:
            lay2 = R.t5_layout(res.prof, nsm, roles)
            tr.check('T5 %s: layout regenerates' % t['name'], lay2 == lay)
        a0 = R.t5_assign(lay, R.t5_launch_seed(res.seed, t['id'], 0))
        okp = True
        insts = collections.defaultdict(list)
        for g, v in enumerate(a0):
            if v != SENT:
                insts[v >> 2].append((v & 3, g // lay['T']))
        for i in range(N):
            rs = sorted(insts.get(i, []))
            if [x[0] for x in rs] != list(range(roles)) or len(set(x[1] for x in rs)) != roles:
                okp = False
        tr.check('T5 %s: placement (launch 0) puts the %d roles of every instance in %d distinct CTAs' % (t['name'], roles, roles), okp)
        for Lr in range(res.prof['t5_raw_launches']):
            nm_raw = 't5_%02d_L%d' % (t['id'], Lr)
            ie = res.index.get(nm_raw, {})
            if Lr > 0 and ie.get('local_only') and ie.get('raw_file_on_gpu_host') not in res.files:
                continue
            rb = res.raw(nm_raw)
            if rb is None:
                tr.check('T5 %s raw launch %d present' % (t['name'], Lr), False, status=ERROR)
                continue
            c = collections.Counter(tuple(rb[6 * i:6 * i + 6]) for i in range(len(rb) // 6))
            tr.check('T5 %s: raw records of launch %d reproduce that launch histogram' % (t['name'], Lr),
                     {'%02x%02x%02x%02x%02x%02x' % k: v for k, v in c.items()} == r['per_launch'][Lr])
        invalid = sum(v for k, v in hist.items() if not lit_key_ok(threads, k))
        tr.check('T5 %s: every instance has well-formed registers and final values' % t['name'], invalid == 0,
                 {'invalid_instances': invalid})
        codes = collections.Counter()
        for k, v in hist.items():
            if lit_key_ok(threads, k):
                regs = {i: k[i] for i in range(4) if k[i] != 0xFF}
                codes[lit_code(obs, regs, k[4], k[5])] += v
        sc = lit_sc_codes(threads, obs)
        weak = t['weak_code']
        row = {'id': t['id'], 'name': t['name'], 'instances': tot, 'codes': {str(c): n for c, n in sorted(codes.items())},
               'sc_codes': sorted(sc), 'weak_code': weak, 'catalogue_weak_verdict': t['expected_weak_verdict'],
               'weak_observed': codes.get(weak, 0), 'soft_barrier_timeouts': spin_to}
        tr.check('T5 %s: catalogue weak code %d is not SC-reachable (catalogue sanity)' % (t['name'], weak), weak not in sc)
        if f_allowed is not None:
            ver = {c: int(f_allowed(t['id'], c)) for c in range(1 << len(obs))}
            row['model_verdicts'] = {str(c): ('allowed' if ver[c] == 1 else 'forbidden' if ver[c] == 0 else 'bad%d' % ver[c])
                                     for c in sorted(ver)}
            bad_sc = [c for c in sc if ver[c] != 1]
            tr.ocheck('m6 allows every SC-reachable outcome of %s' % t['name'], PASS if not bad_sc else FAIL, {'codes': bad_sc})
            exp = 1 if t['expected_weak_verdict'] == 'allowed' else 0
            tr.ocheck('m6 verdict of the weak outcome of %s == catalogue (%s)' % (t['name'], t['expected_weak_verdict']),
                      PASS if ver[weak] == exp else FAIL, {'model': ver[weak]})
            forb = {c: n for c, n in codes.items() if ver.get(c) == 0}
            if forb:
                findings.append({'test': t['name'], 'observed_forbidden_codes': forb, 'by': 'm6 oracle'})
                tr.check('T5 %s: no observed outcome is forbidden by the model' % t['name'], False,
                         {'FINDING': 'observed outcome(s) forbidden by the proved model', 'codes': forb}, status=FINDING)
            else:
                tr.check('T5 %s: no observed outcome is forbidden by the model (m6)' % t['name'], True)
            row['verdict_source'] = 'm6 oracle'
        else:
            obs_weak = codes.get(weak, 0)
            if t['expected_weak_verdict'] == 'forbidden' and obs_weak:
                findings.append({'test': t['name'], 'observed_forbidden_codes': {weak: obs_weak}, 'by': 'catalogue'})
                tr.check('T5 %s: catalogue-forbidden weak outcome not observed' % t['name'], False,
                         {'FINDING': 'catalogue-forbidden weak outcome observed', 'count': obs_weak}, status=FINDING)
            else:
                tr.check('T5 %s: catalogue-forbidden weak outcome not observed (reference only; m6 NOT_CHECKED)' % t['name'], True)
            uncl = {c: n for c, n in codes.items() if c not in sc and c != weak}
            if uncl:
                tr.check('T5 %s: every observed outcome is SC or the catalogued weak outcome' % t['name'], False,
                         {'unclassified_codes': uncl, 'note': 'needs the m6 oracle for a verdict'}, status=WARN)
            row['verdict_source'] = 'catalogue + SC enumeration (m6 oracle missing)'
        table.append(row)
    tr.info['litmus_table'] = table
    tr.info['findings'] = findings


# =========================================================================== T6
def check_t6(res, tr, orc):
    rec = res.tests['T6']
    progs = R.t6_programs(res.prof, res.seed)
    tot = bad = 0
    first = []
    for i, (name, prog) in enumerate(progs):
        xs = R.t6_inputs(res.prof, res.seed, i)
        tr.check('T6 %s inputs regenerate to the recorded sha256' % name,
                 R.sha256(R.u32_bytes(xs)) == rec['params'].get('t6_in_%02d_sha256' % i))
        got = res.u32('t6_%02d' % i)
        if got is None or len(got) != 8 * len(xs):
            tr.check('T6 %s raw array present' % name, False, status=ERROR)
            continue
        nb = 0
        for w0 in range(0, len(xs), 32):
            vs = [ref_t6_thread(prog, xs[w0 + l], l) for l in range(32)]
            bal = sum(1 << l for l, v in enumerate(vs) if (v[0] ^ v[1] ^ v[2] ^ v[3] ^ v[4] ^ v[5]) & 1)
            for l, v in enumerate(vs):
                e = [v[0], v[1], v[2], v[3], bal, v[4], v[5], 0xC0DE]
                g = list(got[8 * (w0 + l):8 * (w0 + l) + 8])
                if g != e:
                    nb += 1
                    if len(first) < 15:
                        first.append({'program': name, 'thread': w0 + l, 'x': xs[w0 + l], 'observed': g, 'expected': e})
        tot += len(xs)
        bad += nb
        tr.info.setdefault('per_program_bad_threads', {})[name] = nb
    tr.check('T6 per-lane results of %d divergent if/while programs == per-thread interpreter (%d threads)'
             % (len(progs), tot), bad == 0, {'bad_threads': bad, 'first': first})


# =========================================================================== T7
def check_t7(res, tr, orc):
    f_lin, f_lane, f_warp = orc.get('gpu_mm_grid_thread_linear'), orc.get('gpu_mm_grid_lane'), orc.get('gpu_mm_grid_warp')
    o_bad = o_n = 0
    for k, cfg in enumerate(R.t7_configs(res.prof)):
        (gx, gy, gz), (bx, by, bz) = cfg
        tpc, nct = bx * by * bz, gx * gy * gz
        total = tpc * nct
        rec, ctr = res.u32('t7_c%d' % k), res.u32('t7_ctr_c%d' % k)
        if rec is None or ctr is None or len(rec) != 16 * total:
            tr.check('T7 config %d raw arrays present' % k, False, status=ERROR)
            continue
        problems = collections.Counter()
        first = []
        sm_by_cta = {}
        warp_ids = {}
        for g in range(total):
            r = rec[16 * g:16 * g + 16]
            tx, ty, tz, nx, ny, nz, cx, cy, cz, ncx, ncy, ncz, lane, warpid, smid, packed = r
            if r[0] == SENT and r[6] == SENT:
                problems['missing_record'] += 1
                continue
            t = tx + bx * (ty + by * tz)
            c = cx + gx * (cy + gy * cz)
            errs = []
            if (nx, ny, nz) != (bx, by, bz) or (ncx, ncy, ncz) != (gx, gy, gz):
                errs.append('ntid/nctaid')
            if not (tx < bx and ty < by and tz < bz and cx < gx and cy < gy and cz < gz):
                errs.append('range')
            if c * tpc + t != g:
                errs.append('linearisation')
            if lane != t % 32:
                errs.append('laneid != linear tid % 32')
            nsm, nwarp = packed >> 16, packed & 0xFFFF
            if not (smid < nsm and warpid < nwarp):
                errs.append('smid/warpid range')
            for e in errs:
                problems[e] += 1
            if errs and len(first) < 10:
                first.append({'slot': g, 'record': list(r), 'problems': errs})
            sm_by_cta.setdefault(c, set()).add(smid)
            warp_ids.setdefault((c, t // 32), set()).add(warpid)
            if f_lin is not None and f_lane is not None and f_warp is not None:
                o_n += 1
                if f_lin(tx, ty, tz, bx, by, bz) != t or f_lane(t) != lane or f_warp(t) != t // 32:
                    o_bad += 1
        name = 'grid %r block %r' % (list(cfg[0]), list(cfg[1]))
        tr.check('T7 %s: %d records, ctr ok, every slot filled exactly by the thread whose (ctaid,tid) linearises to it, '
                 'laneid == linear tid %% 32' % (name, total),
                 not problems and ctr[0] == 0 and ctr[1] == total,
                 {'problems': dict(problems), 'overflow': ctr[0], 'records': ctr[1], 'first': first})
        nonuni = sum(1 for s in sm_by_cta.values() if len(s) != 1)
        tr.check('T7 %s: %%smid uniform within each CTA' % name, nonuni == 0, {'ctas_with_several_smids': nonuni})
        wnon = sum(1 for s in warp_ids.values() if len(s) != 1)
        tr.info.setdefault('warpid_nonuniform_warps', {})[name] = wnon
        tr.info.setdefault('distinct_smids', {})[name] = len(set().union(*sm_by_cta.values())) if sm_by_cta else 0
    if f_lin is None or f_lane is None or f_warp is None:
        m1s = ['gpu_mm_grid_thread_linear', 'gpu_mm_grid_lane', 'gpu_mm_grid_warp']
        tr.ocheck('m1 gpu_mm_grid_thread_linear/lane/warp', _missing_status(orc, 'm1_grid', m1s),
                  _missing_detail(orc, 'm1_grid', [s for s in m1s if orc.get(s) is None] or m1s))
    else:
        tr.ocheck('m1 gpu_mm_grid_thread_linear/lane/warp == observed silicon (%d records)' % o_n,
                  PASS if o_bad == 0 else FAIL, {'disagreements': o_bad})


# =========================================================================== provenance, driver
def _why(self, key, sym):
    st = self.status.get(key, {})
    if not st.get('loaded'):
        return 'oracle %s not available: %s (%s)' % (key, st.get('reason'), st.get('path'))
    return 'symbol %s %s in %s' % (sym, st['symbols'].get(sym, 'missing'), st.get('path'))


Oracles.why = _why


def _preserved_checker(name, sha):
    """The checker is not executed on the GPU host (run_gpu.py does not import it).  If it was revised on review host
    after a run, the run's copy is accepted only when it is preserved byte-identical as check_results_v1.py."""
    if name != 'check_results.py':
        return None
    p = os.path.join(HERE, 'check_results_v1.py')
    if os.path.exists(p):
        with open(p, 'rb') as f:
            if R.sha256(f.read()) == sha:
                return 'check_results_v1.py'
    return None


def check_oracle_binding(orc, tr):
    """Every LOADED oracle must be the library its build receipt certifies (sha256 == library_sha256, status
    passed, unproved_option_used false) and must export every symbol this checker requires; otherwise ERROR.
    A library that is not loaded (not built yet, --no-oracles) is NOT_CHECKED here and in the test rows."""
    status = getattr(orc, 'status', None) or {}
    summary = {}
    for key in sorted(ORACLES):
        st = status.get(key, {})
        req = sorted(ORACLES[key][1])
        if not st.get('loaded'):
            why = {'reason': st.get('reason', 'not loaded by this checker'), 'path': st.get('path')}
            # a library that is present but could not be read, bound or loaded is an integrity problem, not 'not built'
            bad = str(st.get('reason', '')).startswith('load failed')
            tr.check('oracle %s: the loaded .so is the library its build receipt certifies' % key, False, why,
                     status=ERROR if bad else NOT_CHECKED)
            tr.check('oracle %s: exports every required symbol' % key, False, why, status=ERROR if bad else NOT_CHECKED)
            summary[key] = ERROR if bad else NOT_CHECKED
            continue
        bd = st.get('binding', {})
        ok = bool(bd.get('bound'))
        tr.check('oracle %s: the loaded .so is the library its build receipt certifies (sha256 == library_sha256, '
                 'status passed, unproved_option_used false)' % key, ok,
                 {'so_sha256': st.get('sha256'), 'library_sha256': bd.get('library_sha256'), 'status': bd.get('status'),
                  'unproved_option_used': bd.get('unproved_option_used'), 'build_receipt': bd.get('build_receipt'),
                  'receipt_present': bd.get('receipt_present')}, status=None if ok else ERROR)
        miss = st.get('missing_required_symbols', [s for s in req if st.get('symbols', {}).get(s) != 'present'])
        tr.check('oracle %s: exports every required symbol (%s)' % (key, ', '.join(req)), not miss,
                 {'missing': miss, 'optional_symbols': st.get('optional_symbols', {})}, status=None if not miss else ERROR)
        summary[key] = PASS if ok and not miss else ERROR
    tr.info['oracle_binding'] = summary


def check_provenance(res, tr):
    import kernels as K
    mods = K.all_modules(res.prof, res.seed)
    bad = {k: (R.sha256(v.encode()), res.meta['modules'].get(k, {}).get('sha256')) for k, v in mods.items()
           if R.sha256(v.encode()) != res.meta['modules'].get(k, {}).get('sha256')}
    tr.check('PTX regenerated from this kernels.py == PTX that was JIT-compiled on the device (sha256 of 7 modules)',
             not bad, {'differences': bad})
    jit_mismatch = []
    for t, rec in res.tests.items():
        for k, m in rec.get('modules', {}).items():
            if m.get('sha256') != res.meta['modules'].get(k, {}).get('sha256'):
                jit_mismatch.append((t, k))
    tr.check('every worker loaded exactly the PTX recorded by the driver', not jit_mismatch, jit_mismatch)
    local = {}
    superseded = {}
    absent = []
    for n, sha in res.meta.get('scripts', {}).items():
        if sha is None:          # not shipped to the GPU host (e.g. selftest.py): nothing ran from it
            absent.append(n)
            continue
        p = os.path.join(HERE, n)
        cur = None
        if os.path.exists(p):
            with open(p, 'rb') as f:
                cur = R.sha256(f.read())
        if sha != cur:
            pv = _preserved_checker(n, sha)
            if pv:
                superseded[n] = {'run': sha, 'geth_now': cur, 'run_copy_preserved_as': pv}
                continue
            local[n] = {'run': sha, 'review host': cur}
    tr.check('harness scripts on review host == scripts that ran (sha256)', not local,
             local if not superseded else {'differences': local, 'superseded_checker': superseded},
             status=None if not local else WARN)
    if superseded:
        tr.info['checker_superseded'] = superseded
    tr.info['scripts_absent_on_gpu_host'] = absent
    tr.info['backend'] = res.meta.get('backend')
    if res.meta.get('backend') != 'cuda':
        tr.check('results come from real silicon (backend cuda)', False,
                 'backend %r: harness self-test data, NOT conformance evidence' % res.meta.get('backend'), status=WARN)
    info = res.tests.get('INFO', {})
    tr.info['device'] = info.get('device')
    tr.info['smoke'] = info.get('smoke')
    tr.check('INFO/smoke stage completed', info.get('status') == 'completed' and (info.get('smoke') or {}).get('ok'),
             {'status': info.get('status'), 'errors': info.get('errors')})
    tr.check('transfer integrity: every raw array decoded and matched its GPU-side sha256', not res.integrity,
             res.integrity, status=None if not res.integrity else ERROR)


CHECKERS = {'T1': check_t1, 'T2': check_t2, 'T3': check_t3, 'T4': check_t4, 'T6': check_t6, 'T7': check_t7}


def run_checks(res, orc, catalogue_path, only=None, prior=None):
    report = {'schema': R.SCHEMA + '.check_report', 'checked_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'input': res.path, 'run_id': res.meta.get('run_id'), 'backend': res.meta.get('backend'),
              'profile': res.prof_name, 'seed': res.seed, 'oracles': orc.status, 'tests': {}}
    t0 = time.time()
    for t in R.TESTS:
        tr = TR(t)
        rec = res.tests.get(t)
        if t not in res.meta.get('tests', []):
            report['tests'][t] = {'status': NOT_RUN, 'checks': [], 'oracle_checks': [], 'info': {'reason': 'not requested'}}
            continue
        if only is not None and t not in only:
            report['tests'][t] = prior['tests'][t]
            continue
        if rec is None or rec.get('status') != 'completed':
            tr.check('%s completed on the device' % t, False,
                     {'status': None if rec is None else rec.get('status'),
                      'errors': None if rec is None else rec.get('errors')}, status=ERROR)
        else:
            try:
                if t == 'T5':
                    check_t5(res, tr, orc, catalogue_path)
                else:
                    CHECKERS[t](res, tr, orc)
            except Exception as e:
                import traceback
                tr.check('%s checker ran' % t, False, {'exception': repr(e), 'traceback': traceback.format_exc()[-3000:]},
                         status=ERROR)
        tr.info['check_seconds'] = round(time.time() - t0, 2)
        report['tests'][t] = tr.as_dict()
    prov = TR('provenance')
    check_provenance(res, prov)
    check_oracle_binding(orc, prov)
    report['provenance'] = prov.as_dict()
    sts = [report['tests'][t]['status'] for t in R.TESTS if t in res.meta.get('tests', [])]
    findings = report['tests'].get('T5', {}).get('info', {}).get('findings') or []
    pst = report['provenance']['status']
    if ERROR in sts or pst == ERROR:
        verdict = 'INCOMPLETE_OR_INTEGRITY_ERROR'
    elif FAIL in sts or pst == FAIL:
        verdict = 'FAIL'
    else:
        verdict = 'PASS'
    report['tests_requested'] = [t for t in R.TESTS if t in res.meta.get('tests', [])]
    if verdict == 'PASS' and len(report['tests_requested']) < len(R.TESTS):
        verdict = 'PASS_SUBSET'      # only the requested tests were run and checked
    if findings:     # an observed outcome forbidden by the model is always reported loudly in the verdict
        verdict = 'FINDINGS' if verdict == 'PASS' else verdict + '+FINDINGS'
    report['verdict'] = verdict
    report['findings'] = findings
    report['warnings'] = [(t, c['name']) for t in R.TESTS for c in report['tests'][t]['checks'] if c['status'] == WARN] + \
        [('provenance', c['name']) for c in report['provenance']['checks'] if c['status'] == WARN]
    report['oracles_not_checked'] = sorted(set(o['name'] for t in R.TESTS for o in report['tests'][t]['oracle_checks']
                                               if o['status'] == NOT_CHECKED))
    report['scope'] = ('One device, one driver, sampled executions: conformance evidence for the model, never a proof.'
                       if res.meta.get('backend') == 'cuda' else
                       'NOT silicon: backend %s (harness self-test only).' % res.meta.get('backend'))
    report['check_seconds'] = round(time.time() - t0, 2)
    with open(os.path.abspath(__file__), 'rb') as f:
        report['checker'] = {'version': CHECKER_VERSION, 'file': os.path.basename(__file__), 'sha256': R.sha256(f.read())}
    return report


def summarize(report):
    out = ['M7 silicon check: run %s backend=%s profile=%s -> %s' % (report['run_id'], report['backend'],
                                                                   report['profile'], report['verdict'])]
    dev = report['provenance']['info'].get('device') or {}
    out.append('device: %s cc=%s driver_api=%s' % (dev.get('name'), dev.get('compute_capability'),
                                                  dev.get('cuda_driver_api_version')))
    for t in R.TESTS:
        r = report['tests'][t]
        nchk = len(r['checks'])
        nf = sum(1 for c in r['checks'] if c['status'] != PASS)
        oc = ', '.join('%s:%s' % (o['name'].split(' ')[0] + ' ' + o['name'].split(' ')[1] if ' ' in o['name'] else o['name'],
                                  o['status']) for o in r['oracle_checks'][:3])
        out.append('  %-3s %-8s %3d checks (%d not PASS)  oracle: %s' % (t, r['status'], nchk, nf, oc or '-'))
        for c in r['checks']:
            if c['status'] != PASS:
                out.append('        %s: %s %s' % (c['status'], c['name'], json.dumps(c['detail'], default=str)[:300]))
    for c in report['provenance']['checks']:
        if c['status'] != PASS:
            out.append('  provenance %s: %s %s' % (c['status'], c['name'], json.dumps(c['detail'], default=str)[:300]))
    if report['findings']:
        out.append('!!! LITMUS FINDINGS (observed outcomes forbidden by the model): %s' % json.dumps(report['findings']))
    lt = report['tests'].get('T5', {}).get('info', {}).get('litmus_table')
    if lt:
        out.append('  litmus: test  weak_code  observed_weak/instances  catalogue  verdict_source')
        for row in lt:
            out.append('    %-12s %d  %d/%d  %s  %s' % (row['name'], row['weak_code'], row['weak_observed'], row['instances'],
                                                   row['catalogue_weak_verdict'], row['verdict_source']))
    ob = report['provenance']['info'].get('oracle_binding')
    if ob:
        out.append('  oracle binding (.so sha256 == build-receipt library_sha256, required symbols): %s'
                   % ', '.join('%s %s' % kv for kv in sorted(ob.items())))
    if report['oracles_not_checked']:
        out.append('  oracles NOT_CHECKED: %s' % '; '.join(report['oracles_not_checked']))
    out.append('  scope: ' + report['scope'])
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description='check an M7 silicon results folder or transfer.tar.xz')
    ap.add_argument('results')
    ap.add_argument('--out', default=None)
    ap.add_argument('--oracle-root', default=DEFAULT_ORACLE_ROOT)
    ap.add_argument('--no-oracles', action='store_true')
    ap.add_argument('--catalogue', default=os.path.join(DEFAULT_ORACLE_ROOT, 'shared', 'litmus_catalogue.json'))
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args(argv)
    res = Results(a.results)
    orc = Oracles(a.oracle_root, disabled=a.no_oracles)
    report = run_checks(res, orc, a.catalogue)
    out = a.out
    if out is None:
        base = a.results if os.path.isdir(a.results) else os.path.dirname(os.path.abspath(a.results))
        out = os.path.join(base, 'check_report_%s.json' % time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
    if os.path.exists(out):
        raise SystemExit('refusing to overwrite %s' % out)
    with open(out, 'w') as f:
        json.dump(report, f, indent=1, sort_keys=True, default=str)
    text = summarize(report)
    if not a.quiet:
        print(text)
        print('report: %s' % out)
    return {'PASS': 0, 'PASS_SUBSET': 0, 'FAIL': 1, 'FINDINGS': 2, 'FAIL+FINDINGS': 1}.get(report['verdict'], 3)


if __name__ == '__main__':
    sys.exit(main())
