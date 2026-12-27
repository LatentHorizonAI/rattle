#!/usr/bin/env python3
"""rederive.py -- independent re-derivation of an M7 silicon run (review cc-opus55-gpu-mm-sr).

    python3 -I -B rederive.py <extracted_run_dir> <out.json>

silicon_ref is imported ONLY for (a) the deterministic configuration generators and (b) the codec
predictor needed to undo the XOR transfer codec.  Every decoded array is accepted only if its
sha256 equals BOTH GPU-side records (pack/index.json and tests/<T>.json).  All expected values
(shfl rule, vote/match, scan, hash, atomics, litmus semantics, SC enumeration, T6 interpreter,
grid linearisation) are written afresh here and do not call check_results.py.
Run with -B so that nothing is written into silicon/__pycache__.
"""
import array
import collections
import ctypes
import hashlib
import itertools
import json
import lzma
import os
import re
import sys
import time

SIL = '/mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon'
ROOT = '/mnt/geth-vol1/cc-gpu-machine-model-20261227'
sys.path.insert(0, SIL)
import silicon_ref as R  # noqa: E402

M32 = 0xFFFFFFFF
SENT = 0xFFFFFFFF


def H(b):
    return hashlib.sha256(b).hexdigest()


def u32s(b):
    a = array.array('I')
    a.frombytes(b)
    if sys.byteorder != 'little':
        a.byteswap()
    return a


class Run(object):
    def __init__(self, d):
        self.d = d
        self.meta = json.load(open(os.path.join(d, 'run_meta.json')))
        self.index = json.load(open(os.path.join(d, 'pack', 'index.json')))['entries']
        self.tests = {}
        for fn in os.listdir(os.path.join(d, 'tests')):
            if fn.endswith('.json'):
                self.tests[fn[:-5]] = json.load(open(os.path.join(d, 'tests', fn)))
        self.prof_name = self.meta['profile']
        self.prof = R.profile(self.prof_name)
        self.seed = self.meta['seed']
        self.decode_log = {}

    def raw(self, name):
        e = self.index[name]
        if e.get('local_only'):
            return None
        body = lzma.decompress(open(os.path.join(self.d, e['file']), 'rb').read())
        resid = len(body) - body.count(0)
        if e['codec'] == 'xor':
            pred = R.predict(e['pred'], self.prof_name, self.seed)
            if len(pred) != len(body):
                raise SystemExit('predictor length mismatch for %s' % name)
            data = bytes(x ^ y for x, y in zip(body, pred)) if len(body) < 4096 else \
                (int.from_bytes(body, 'little') ^ int.from_bytes(pred, 'little')).to_bytes(len(body), 'little')
        else:
            data = body
        t = e['test']
        rec_sha = self.tests[t]['raw'][name]['sha256']
        ok = H(data) == e['sha256'] == rec_sha and len(data) == e['bytes'] == self.tests[t]['raw'][name]['bytes']
        self.decode_log[name] = {'codec': e['codec'], 'residual_nonzero_bytes_recount': resid,
                                 'residual_recorded': e.get('residual_nonzero_bytes'), 'sha_ok': ok,
                                 'bytes': len(data)}
        if not ok:
            raise SystemExit('sha256 mismatch after decoding %s' % name)
        return data


# ----------------------------------------------------------------------------------- T1
def shfl_expect(mode, lane, b, c):
    """PTX ISA shfl.sync pseudocode, transcribed afresh (mode names, not numbers)."""
    bv, cv, seg = b % 32, c % 32, (c >> 8) % 32
    notseg = 31 - seg                      # == ~seg & 31 for seg in [0,31]
    hi = (lane & seg) | (cv & notseg)
    lo = lane & seg
    if mode == 'up':
        src = lane - bv
        ok = src >= hi
    elif mode == 'down':
        src = lane + bv
        ok = src <= hi
    elif mode == 'bfly':
        src = lane ^ bv
        ok = src <= hi
    else:
        src = lo | (bv & notseg)
        ok = src <= hi
    return (src if ok else lane), ok


def do_t1(run, out):
    rec = run.tests['T1']
    res = {'modes': {}}
    lib = ctypes.CDLL(os.path.join(ROOT, 'm2-warp/runs/final/gpu_mm_warp_proved.so'))
    f = lib.gpu_mm_warp_shfl_src
    f.restype = ctypes.c_uint32
    f.argtypes = [ctypes.c_uint32] * 4
    total = bad = 0
    orc_sample = orc_bad = orc_distinct = 0
    for m, mn in enumerate(['up', 'down', 'bfly', 'idx']):
        warps = R.t1_warps(run.prof, m, run.seed)
        cfg_ok = H(R.t1_params_bytes(warps)) == rec['params']['t1_bc_m%d_sha256' % m]
        d = u32s(run.raw('t1_d_m%d' % m))
        p = run.raw('t1_p_m%d' % m)
        assert len(d) == 32 * len(warps) == len(p)
        salt = (0xA5 << 24) | (m << 21)
        nb = moved = pfalse = foreign = 0
        seen_out = set()
        for wi, wd in enumerate(warps):
            base = salt ^ (wi << 5)
            for lane in range(32):
                b = wd[2][lane] if wd[0] == 'v' else wd[2]
                src, ok = shfl_expect(mn, lane, b, wd[3])
                i = wi * 32 + lane
                k = d[i] ^ base
                if k >= 32:
                    foreign += 1
                if k != src or p[i] != int(ok):
                    nb += 1
                moved += src != lane
                pfalse += not ok
                if (i % 41) == 0:          # oracle sample, ~2.4% of lanes, every mode and kind
                    o = f(m, lane, b & M32, wd[3] & M32)
                    orc_sample += 1
                    seen_out.add(o)
                    if o != (src | (int(ok) << 5)):
                        orc_bad += 1
        orc_distinct += len(seen_out)
        n = 32 * len(warps)
        total += n
        bad += nb
        res['modes'][mn] = {'config_sha_ok': cfg_ok, 'lanes': n, 'mismatches': nb, 'foreign_values': foreign,
                            'lanes_whose_source_is_another_lane': moved, 'lanes_with_p_false': pfalse}
    # negative control: the oracle must disagree with a wrong expectation
    neg = sum(1 for lane in range(32) if f(0, lane, 1, 0) == (lane | 32))
    res.update({'lanes_total': total, 'mismatches_total': bad, 'm2_oracle_sampled_lanes': orc_sample,
                'm2_oracle_disagreements_on_sample': orc_bad, 'm2_oracle_distinct_outputs_sampled': orc_distinct,
                'm2_negative_control_identity_matches_of_32': neg})
    out['T1'] = res


# ----------------------------------------------------------------------------------- T2
def popc(x):
    return bin(x).count('1')


def do_t2(run, out):
    rec = run.tests['T2']
    cfgs, vals = R.t2_warps(run.prof, run.seed)
    na = run.prof['t2_warps_a']
    res = {}
    tot = bad = part = 0
    nontrivial = collections.Counter()
    for pname, lo, hi in (('a', 0, na), ('b', na, len(cfgs))):
        sha_ok = H(R.t2_cfg_bytes(cfgs[lo:hi])) == rec['params']['t2_cfg_%s_sha256' % pname] and \
            H(R.t2_val_bytes(vals[lo:hi])) == rec['params']['t2_val_%s_sha256' % pname]
        o = u32s(run.raw('t2_out_' + pname))
        assert len(o) == (hi - lo) * 256
        nb = 0
        for wi in range(hi - lo):
            c, V = cfgs[lo + wi], vals[lo + wi]
            for lane in range(32):
                tot += 1
                bit = 1 << lane
                got = list(o[(wi * 32 + lane) * 8:(wi * 32 + lane) * 8 + 8])
                if (c['ex'] & bit) or not ((c['at'] | c['ae']) & bit):
                    exp = [SENT] * 6 + [lane, 0xE00 if c['ex'] & bit else 0xD00]
                else:
                    part += 1
                    then = bool(c['at'] & bit)
                    S = (c['mt'] if then else c['me']) & ~c['ex'] & M32
                    bal = S & c['P']
                    nbal = S & ~c['P'] & M32
                    eq = 0
                    for k in range(32):
                        if (S >> k) & 1 and V[k] == V[lane]:
                            eq |= 1 << k
                    alleq = eq == S
                    fl = (bal != 0) | ((bal == S) << 1) | ((bal == S or bal == 0) << 2) | ((nbal != 0) << 3) | \
                        ((bal == 0) << 4) | (alleq << 5)
                    exp = [bal, nbal, S, eq, S if alleq else 0, fl, lane, 0x100 if then else 0x200]
                    nontrivial['ballot_not_0_or_S'] += bal not in (0, S)
                    nontrivial['match_any_proper_subset'] += eq != S
                    nontrivial['S_not_full_warp'] += S != M32
                if got != exp:
                    nb += 1
        bad += nb
        res[pname] = {'config_sha_ok': sha_ok, 'mismatching_lanes': nb}
    res.update({'lanes': tot, 'participating': part, 'mismatching_lanes_total': bad, 'nontrivial_counts': dict(nontrivial)})
    out['T2'] = res


# ----------------------------------------------------------------------------------- T3
def hash_ptx(seed, a, b, c):
    """kernels.hash_lines, read off the PTX: d=a*C1; d^=seed; t=b*C2; d^=t; t=c*C3; d^=t; then mixing."""
    d = (a * 0x9E3779B1) & M32
    d ^= seed
    d ^= (b * 0x85EBCA77) & M32
    d ^= (c * 0xC2B2AE3D) & M32
    d ^= d >> 16
    d = (d * 0x7FEB352D) & M32
    d ^= d >> 15
    d = (d * 0x846CA68B) & M32
    d ^= d >> 16
    return d


def do_t3(run, out):
    rec = run.tests['T3']
    plan = R.t3_plan(run.prof, run.seed)
    res = {'plan_matches_record': rec['params'].get('t3_plan') == plan}
    n, rounds = plan['ctas'], plan['rounds']
    # prodcons consumer checksum: every word i of round r carries hash(seed, cta, r, i); nchk=512 -> all words
    cs = []
    for cta in range(n):
        s = 0
        for r in range(rounds):
            for i in range(512):
                s += hash_ptx(plan['seed_pc'], cta, r, i)
        cs.append(s & M32)
    xs = R.t3_scan_inputs(plan)
    shas = collections.defaultdict(set)
    bad = collections.Counter()
    for L in range(plan['launches']):
        pc = u32s(run.raw('t3_pc_L%d' % L))
        for cta in range(n):
            for tid in range(256):
                r4 = tuple(pc[(cta * 256 + tid) * 4:(cta * 256 + tid) * 4 + 4])
                exp = (0, 0, rounds, 1) if tid < 128 else (0, cs[cta], rounds, 2)
                bad['prodcons'] += r4 != exp
        for key in ('t3_nm', 't3_lp256', 't3_lp1024'):
            g = u32s(run.raw('%s_L%d' % (key, L)))
            bad[key + '_device_mismatch_counter_nonzero'] += sum(1 for i in range(0, len(g), 4) if g[i] != 0)
            bad[key + '_sentinel_left'] += sum(1 for i in range(0, len(g), 4) if g[i + 2] == SENT)
        sc, tt = u32s(run.raw('t3_scan_L%d' % L)), u32s(run.raw('t3_tot_L%d' % L))
        for cta in range(n):
            acc = 0
            for tid in range(256):
                acc = (acc + xs[cta * 256 + tid]) & M32
                bad['scan'] += sc[cta * 256 + tid] != acc
            bad['total'] += tt[cta] != acc
        for key in ('t3_pc', 't3_nm', 't3_lp256', 't3_lp1024', 't3_scan', 't3_tot'):
            shas[key].add(run.index['%s_L%d' % (key, L)]['sha256'])
    res['bad_counts'] = dict(bad)
    res['identical_over_launches'] = {k: len(v) == 1 for k, v in shas.items()}
    res['consumer_checksum_nontrivial'] = len(set(cs)) == n
    out['T3'] = res


# ----------------------------------------------------------------------------------- T4
def s32(x):
    return x - (1 << 32) if x & 0x80000000 else x


def do_t4(run, out):
    rec = run.tests['T4']
    p = R.t4_plan(run.prof, run.seed)
    res = {'inputs_sha_ok': H(R.u32_bytes(p['chain_v'])) == rec['params']['t4_chain_v_sha256'] and
           H(R.u32_bytes(p['mm_v'])) == rec['params']['t4_mm_v_sha256'], 'launches': []}
    for L in range(p['launches']):
        r = {}
        ctr, tick, old = u32s(run.raw('t4_ctr_L%d' % L)), u32s(run.raw('t4_tick_L%d' % L)), u32s(run.raw('t4_old_L%d' % L))
        r['add_final_ok'] = ctr[0] == p['add_n'] and ctr[1] == p['add_n']
        r['tickets_permutation'] = sorted(tick) == list(range(p['add_n']))
        tot = 0xE0000000
        for v in p['chain_v']:
            tot = (tot + v) & M32
        r['chain_final_ok'] = ctr[2] == tot
        # linearisation: sort the returned old values by the order they must have occurred
        by_old = {}
        dup = 0
        for t in range(p['chain_n']):
            if old[t] in by_old:
                dup += 1
            by_old[old[t]] = t
        cur, steps = 0xE0000000, 0
        while cur in by_old and steps < p['chain_n']:
            cur = (cur + p['chain_v'][by_old[cur]]) & M32
            steps += 1
        r['chain_linearisable'] = dup == 0 and steps == p['chain_n'] and cur == ctr[2]
        mo, mf = u32s(run.raw('t4_mmold_L%d' % L)), u32s(run.raw('t4_mmfin_L%d' % L))
        vals = p['mm_v']
        r['minmax_final_ok'] = list(mf) == [max(vals + [0]), min(vals + [M32]),
                                            max([s32(v) for v in vals] + [s32(0x80000000)]) & M32,
                                            min([s32(v) for v in vals] + [0x7FFFFFFF]) & M32]
        co, cf = u32s(run.raw('t4_casold_L%d' % L)), u32s(run.raw('t4_casfin_L%d' % L))
        W = p['cas_words']
        okc = True
        for k in range(W):
            cont = [t for t in range(p['cas_n']) if t % W == k]
            win = [t for t in cont if co[t] == 0]
            if len(win) != 1 or cf[k] != win[0] + 1 or any(co[t] != win[0] + 1 for t in cont if t != win[0]):
                okc = False
        r['cas_one_winner_per_word'] = okc
        for tag in ('lk', 'la'):
            o, fin = u32s(run.raw('t4_%s_out_L%d' % (tag, L))), u32s(run.raw('t4_%s_fin_L%d' % (tag, L)))
            succ, tout, viol, tries = sum(o[0::4]), sum(o[1::4]), sum(o[2::4]), sum(o[3::4])
            r['lock_' + tag] = {'participants': len(o) // 4, 'acquisitions': succ, 'timeouts': tout,
                                'violations': viol, 'cas_attempts': tries, 'counter': fin[1], 'lock_word': fin[0],
                                'counter_equals_acquisitions': fin[1] == succ}
        res['launches'].append(r)
    out['T4'] = res


# ----------------------------------------------------------------------------------- T5
LIT_ST = re.compile(r'^st\.(rlx|rel) ([xy])=(\d+)$')
LIT_LD = re.compile(r'^r(\d)=ld\.(rlx|acq) ([xy])$')


def my_parse(t):
    th = []
    for s in t['threads']:
        ops = []
        for x in [y.strip() for y in s.split(';') if y.strip()]:
            m = LIT_ST.match(x)
            if m:
                ops.append(('W', m.group(2), int(m.group(3))))
                continue
            m = LIT_LD.match(x)
            if m:
                ops.append(('R', m.group(3), int(m.group(1))))
                continue
            assert x in ('F.ar', 'F.sc'), x
            ops.append(('F',))
        th.append(ops)
    obs = []
    for o in t['observables']:
        m = re.match(r'^r(\d)==(\d+)$', o)
        if m:
            obs.append(('r', int(m.group(1)), int(m.group(2))))
        else:
            m = re.match(r'^final ([xy])==(\d+)$', o)
            obs.append(('f', m.group(1), int(m.group(2))))
    return th, obs


def outcome_code(obs, regs, fin):
    c = 0
    for i, o in enumerate(obs):
        v = regs.get(o[1]) if o[0] == 'r' else fin[o[1]]
        c |= (v == o[2]) << i
    return c


def run_order(th, order_ops, obs):
    mem, regs = {'x': 0, 'y': 0}, {}
    for (ti, k) in order_ops:
        op = th[ti][k]
        if op[0] == 'W':
            mem[op[1]] = op[2]
        elif op[0] == 'R':
            regs[op[2]] = mem[op[1]]
    return outcome_code(obs, regs, mem)


def interleavings(lens):
    """all merges of per-thread op sequences (as lists of (thread, index))."""
    total = sum(lens)
    res = []

    def rec(pos, acc):
        if len(acc) == total:
            res.append(list(acc))
            return
        for t, L in enumerate(lens):
            if pos[t] < L:
                acc.append((t, pos[t]))
                rec(pos[:t] + (pos[t] + 1,) + pos[t + 1:], acc)
                acc.pop()
    rec(tuple(0 for _ in lens), [])
    return res


def litmus_classes(th, obs):
    lens = [len(x) for x in th]
    sc = set(run_order(th, o, obs) for o in interleavings(lens))
    seq = set()
    for perm in itertools.permutations(range(len(th))):
        o = [(t, k) for t in perm for k in range(lens[t])]
        seq.add(run_order(th, o, obs))
    return sc, seq


def do_t5(run, out):
    rec = run.tests['T5']
    cat = json.load(open(os.path.join(ROOT, 'shared', 'litmus_catalogue.json')))
    lib = ctypes.CDLL(os.path.join(ROOT, 'm6-memmodel/runs/final/gpu_mm_memmodel_proved.so'))
    allowed = lib.gpu_mm_memmodel_allowed
    allowed.restype = ctypes.c_uint32
    allowed.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    rows = []
    for t in cat['tests']:
        r = rec['t5'][str(t['id'])]
        th, obs = my_parse(t)
        written = {'x': set(), 'y': set()}
        used = {}
        for ops in th:
            for op in ops:
                if op[0] == 'W':
                    written[op[1]].add(op[2])
                elif op[0] == 'R':
                    used[op[2]] = op[1]
        hist = collections.Counter({bytes.fromhex(k): v for k, v in r['hist'].items()})
        summed = collections.Counter()
        for h in r['per_launch']:
            summed.update({bytes.fromhex(k): v for k, v in h.items()})
        raw0 = run.raw('t5_%02d_L0' % t['id'])
        c0 = collections.Counter(raw0[i:i + 6] for i in range(0, len(raw0), 6))
        pl0 = collections.Counter({bytes.fromhex(k): v for k, v in r['per_launch'][0].items()})
        codes = collections.Counter()
        invalid = 0
        for key, v in hist.items():
            ok = all((key[k] == 0 or key[k] in written[used[k]]) if k in used else key[k] == 0xFF for k in range(4))
            for loc, idx in (('x', 4), ('y', 5)):
                ok = ok and ((key[idx] in written[loc]) if written[loc] else key[idx] == 0)
            if not ok:
                invalid += v
                continue
            regs = {k: key[k] for k in range(4) if k in used}
            codes[outcome_code(obs, regs, {'x': key[4], 'y': key[5]})] += v
        sc, seq = litmus_classes(th, obs)
        nobs = len(obs)
        ver = {c: allowed(t['id'], c) for c in range(1 << nobs)}
        n = sum(hist.values())
        inter = sum(v for c, v in codes.items() if c in sc and c not in seq)
        weak_obs = sum(v for c, v in codes.items() if c not in sc)
        forb_obs = sum(v for c, v in codes.items() if ver[c] == 0)
        inter_per_launch = []
        for h in r['per_launch']:
            s = 0
            for k, v in h.items():
                kb = bytes.fromhex(k)
                regs = {kk: kb[kk] for kk in range(4) if kk in used}
                c = outcome_code(obs, regs, {'x': kb[4], 'y': kb[5]})
                if c in sc and c not in seq:
                    s += v
            inter_per_launch.append(s)
        st = r['stats']
        rows.append({
            'id': t['id'], 'name': t['name'], 'roles': len(th), 'instances': n,
            'launches': len(r['per_launch']), 'N_per_launch': r['layout']['N'],
            'hist_equals_sum_of_per_launch': hist == summed,
            'raw_L0_reproduces_per_launch_0': c0 == pl0 and sum(c0.values()) == r['layout']['N'],
            'invalid_instances': invalid,
            'codes_observed': {str(c): v for c, v in sorted(codes.items())},
            'sc_codes': sorted(sc), 'sequential_codes': sorted(seq),
            'interleaved_sc_codes': sorted(sc - seq),
            'model_allowed_non_sc_codes': sorted(c for c in range(1 << nobs) if c not in sc and ver[c] == 1),
            'model_forbidden_codes': sorted(c for c in range(1 << nobs) if ver[c] == 0),
            'model_bad_values': sorted(set(v for v in ver.values() if v not in (0, 1))),
            'weak_code': t['weak_code'], 'catalogue_verdict': t['expected_weak_verdict'],
            'model_verdict_weak': ver[t['weak_code']],
            'non_sc_observed': weak_obs, 'forbidden_observed': forb_obs,
            'interleaved_sc_instances': inter, 'interleaved_fraction': round(inter / n, 5) if n else None,
            'interleaved_per_launch_min_max': [min(inter_per_launch), max(inter_per_launch)],
            'rule_of_three_95pct_upper_bound_weak_rate_per_instance': round(2.996 / n, 9) if n else None,
            'rule_of_three_95pct_upper_bound_per_interleaved_instance': round(2.996 / inter, 7) if inter else None,
            'soft_barrier_timeouts': sum(s[0] for s in st),
            'stress_iterations_total': sum(s[1] for s in st),
            'finished_threads_ok': all(s[2] == r['layout']['N'] * len(th) for s in st),
            'gpu_ms_first_two_launches': [l['gpu_ms'] for l in rec['launches'] if l['kernel'] == 't5_lit%02d' % t['id']],
            'gpu_ms_sum_all_launches': rec['launch_stats']['t5_lit%02d' % t['id']]['gpu_ms_sum'],
        })
    out['T5'] = rows


# ----------------------------------------------------------------------------------- T6
def ev(e, v, x, lane):
    k = e[0]
    if k == 'v':
        return v[e[1]]
    if k == 'c':
        return e[1] & M32
    if k == 'x':
        return x
    if k == 'lane':
        return lane
    if k == 'bin':
        a, b = ev(e[2], v, x, lane), ev(e[3], v, x, lane)
        op = e[1]
        if op == 'add':
            return (a + b) & M32
        if op == 'sub':
            return (a - b) & M32
        if op == 'mul':
            return (a * b) & M32
        if op == 'xor':
            return a ^ b
        if op == 'and':
            return a & b
        if op == 'or':
            return a | b
        raise ValueError(op)
    a, s = ev(e[2], v, x, lane), e[3]
    if e[1] == 'shl':
        return (a << s) & M32
    if e[1] == 'shr':
        return a >> s
    if e[1] == 'rotl':
        return ((a << s) | (a >> (32 - s))) & M32
    raise ValueError(e)


def cd(c, v, x, lane):
    if c[0] == 'bit':
        return ((ev(c[1], v, x, lane) >> c[2]) & 1) == 1
    if c[0] == 'not':
        return not cd(c[1], v, x, lane)
    a, b = ev(c[2], v, x, lane), ev(c[3], v, x, lane)
    op = c[1]
    if op == 'eq':
        return a == b
    if op == 'ne':
        return a != b
    if op == 'ltu':
        return a < b
    if op == 'leu':
        return a <= b
    if op == 'gtu':
        return a > b
    if op == 'lts':
        return s32(a) < s32(b)
    raise ValueError(op)


def exec_block(stmts, v, x, lane, trace):
    for s in stmts:
        k = s[0]
        if k == 'set':
            v[s[1]] = ev(s[2], v, x, lane)
        elif k == 'if':
            b = cd(s[1], v, x, lane)
            trace.append(b)
            sig = exec_block(s[2] if b else s[3], v, x, lane, trace)
            if sig:
                return sig
        elif k == 'while':
            n = 0
            while n < s[3]:
                b = cd(s[1], v, x, lane)
                trace.append(b)
                if not b:
                    break
                sig = exec_block(s[2], v, x, lane, trace)
                n += 1
                if sig == 'brk':
                    break
        elif k == 'break':
            return 'brk'
        elif k == 'continue':
            return 'cnt'
        else:
            raise ValueError(k)
    return None


def do_t6(run, out):
    rec = run.tests['T6']
    progs = R.t6_programs(run.prof, run.seed)
    res = {'programs': {}}
    tot = bad = 0
    for i, (name, prog) in enumerate(progs):
        xs = R.t6_inputs(run.prof, run.seed, i)
        sha_ok = H(R.u32_bytes(xs)) == rec['params']['t6_in_%02d_sha256' % i]
        g = u32s(run.raw('t6_%02d' % i))
        nb = 0
        div_warps = 0
        changed = 0
        for w0 in range(0, len(xs), 32):
            vs, trs = [], []
            for l in range(32):
                v = [xs[w0 + l], l, xs[w0 + l] ^ 0x9E3779B9, 0, (l * 0x01000193) & M32, 0x12345678]
                init = list(v)
                tr = []
                exec_block(prog, v, xs[w0 + l], l, tr)
                vs.append(v)
                trs.append(tuple(tr))
                changed += v != init
            div_warps += len(set(trs)) > 1
            bal = 0
            for l, v in enumerate(vs):
                if (v[0] ^ v[1] ^ v[2] ^ v[3] ^ v[4] ^ v[5]) & 1:
                    bal |= 1 << l
            for l, v in enumerate(vs):
                exp = [v[0], v[1], v[2], v[3], bal, v[4], v[5], 0xC0DE]
                if list(g[8 * (w0 + l):8 * (w0 + l) + 8]) != exp:
                    nb += 1
        tot += len(xs)
        bad += nb
        res['programs'][name] = {'inputs_sha_ok': sha_ok, 'threads': len(xs), 'bad': nb,
                                 'warps': len(xs) // 32, 'divergent_warps': div_warps,
                                 'threads_whose_state_changed': changed}
    res.update({'threads': tot, 'bad_threads': bad})
    out['T6'] = res


# ----------------------------------------------------------------------------------- T7
def do_t7(run, out):
    res = {'configs': []}
    total = 0
    for k, ((gx, gy, gz), (bx, by, bz)) in enumerate(R.t7_configs(run.prof)):
        n = gx * gy * gz * bx * by * bz
        total += n
        r = u32s(run.raw('t7_c%d' % k))
        ctr = u32s(run.raw('t7_ctr_c%d' % k))
        seen = bytearray(n)
        probs = collections.Counter()
        sm_of_cta = collections.defaultdict(set)
        for g in range(n):
            w = r[16 * g:16 * g + 16]
            tx, ty, tz, nx, ny, nz, cx, cy, cz, ncx, ncy, ncz, lane, warp, sm, packed = w
            if w[0] == SENT:
                probs['empty_slot'] += 1
                continue
            t = (tz * by + ty) * bx + tx
            c = (cz * gy + cy) * gx + cx
            slot = c * (bx * by * bz) + t
            if slot != g:
                probs['wrong_slot'] += 1
            if slot < n:
                seen[slot] += 1
            if (nx, ny, nz, ncx, ncy, ncz) != (bx, by, bz, gx, gy, gz):
                probs['dims'] += 1
            if lane != t % 32:
                probs['laneid'] += 1
            if not (sm < (packed >> 16) and warp < (packed & 0xFFFF)):
                probs['sm_warp_range'] += 1
            sm_of_cta[c].add(sm)
        probs['slot_not_filled_exactly_once'] = sum(1 for s in seen if s != 1)
        probs['cta_on_several_sms'] = sum(1 for s in sm_of_cta.values() if len(s) > 1)
        res['configs'].append({'cfg': [[gx, gy, gz], [bx, by, bz]], 'threads': n, 'ctr': list(ctr),
                               'problems': {a: b for a, b in probs.items() if b},
                               'distinct_sms': len(set().union(*sm_of_cta.values())) if sm_of_cta else 0})
    res['threads_total'] = total
    out['T7'] = res


def main():
    run = Run(sys.argv[1])
    out = {'run_id': run.meta['run_id'], 'backend': run.meta['backend'], 'profile': run.prof_name, 'seed': run.seed,
           'timing_s': {}}
    only = sys.argv[3].split(',') if len(sys.argv) > 3 else ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
    for name, fn in (('T5', do_t5), ('T4', do_t4), ('T7', do_t7), ('T2', do_t2), ('T3', do_t3), ('T6', do_t6), ('T1', do_t1)):
        if name not in only:
            continue
        t0 = time.time()
        fn(run, out)
        out['timing_s'][name] = round(time.time() - t0, 1)
        sys.stderr.write('%s done in %.1fs\n' % (name, out['timing_s'][name]))
    out['decode_log'] = run.decode_log
    if os.path.exists(sys.argv[2]):
        raise SystemExit('refusing to overwrite ' + sys.argv[2])
    with open(sys.argv[2], 'w') as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
    return 0


if __name__ == '__main__':
    sys.exit(main())
