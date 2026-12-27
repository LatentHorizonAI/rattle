#!/usr/bin/env python3
"""analyze_run2_weak.py -- independent re-derivation of the weak litmus outcomes of T5v2 run 2.

    python3 -I -B analyze_run2_weak.py --out run2_weak_outcomes.json

Written for the silicon-harness update (cc-opus55-gpu-mm-fs, 2026-12-27).  It writes ONE new JSON file
and nothing else.  Inputs (each verified by sha256 where a reference exists):
  * results/run2_extract/<run>/tests/T5V2.json, run_meta.json, kernels/T5V2.ptx (GPU-side records; the
    PTX must hash to run_meta.module_sha256);
  * shared/litmus_catalogue.json (must hash to the run's catalogue_sha256);
  * m6-memmodel/runs/final/gpu_mm_memmodel_proved.so (must hash to library_sha256 of its build receipt);
  * t5v2_ref.py (the reviewer's placement generator) ONLY to regenerate the placements of the launches
    that produced weak outcomes and compare them with the sha256 recorded at launch time.
Own code (no check_results / check_t5v2 functions): litmus parser, SC and whole-thread enumeration over
full keys, outcome codes, key decoding, classification, sums, exact Poisson bounds, PTX stress audit.
"""
import argparse
import array
import collections
import ctypes
import hashlib
import itertools
import json
import math
import os
import re
import sys

NOTES = os.path.dirname(os.path.abspath(__file__))
T5V2 = os.path.dirname(NOTES)
SUITE = os.path.normpath(os.path.join(T5V2, '..', '..'))
RUN_ID = '20261227T033917Z_t5v2_cuda_a36477304b98_736d23'
RUN = os.path.join(T5V2, 'results', 'run2_extract', RUN_ID)
CAT = os.path.join(SUITE, 'shared', 'litmus_catalogue.json')
M6 = os.path.join(SUITE, 'm6-memmodel', 'runs', 'final', 'gpu_mm_memmodel_proved.so')
STAT_NAMES = ['go_poll_timeouts', 'timer_spin_timeouts', 'testing_threads_finished', 'stress_iterations',
              'stress_threads_finished', 'late_warp_rounds']


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rb(p):
    with open(p, 'rb') as f:
        return f.read()


# ---------------------------------------------------------------- litmus semantics (own implementation)
def parse_thread(s):
    ops = []
    for part in [p.strip() for p in s.split(';') if p.strip()]:
        m = re.fullmatch(r'st\.(rlx|rel) ([xy])=(\d+)', part)
        if m:
            ops.append(('W', m.group(2), int(m.group(3))))
            continue
        m = re.fullmatch(r'r(\d)=ld\.(rlx|acq) ([xy])', part)
        if m:
            ops.append(('R', m.group(3), int(m.group(1))))
            continue
        if re.fullmatch(r'F\.(ar|sc)', part):
            continue                     # fences do not change SC values
        raise ValueError(part)
    return ops


def parse_obs(o):
    m = re.fullmatch(r'r(\d)==(\d+)', o)
    if m:
        return ('reg', int(m.group(1)), int(m.group(2)))
    m = re.fullmatch(r'final ([xy])==(\d+)', o)
    return ('fin', m.group(1), int(m.group(2)))


def run_order(threads, order):
    """execute a total order of (thread, op index) events; returns the full 6-byte key"""
    mem = {'x': 0, 'y': 0}
    regs = [0xFF] * 4
    for t, i in order:
        op = threads[t][i]
        if op[0] == 'W':
            mem[op[1]] = op[2]
        else:
            regs[op[2]] = mem[op[1]]
    return tuple(regs) + (mem['x'], mem['y'])


def sc_keys(threads):
    out = set()

    def rec(pcs, order):
        done = True
        for t in range(len(threads)):
            if pcs[t] < len(threads[t]):
                done = False
                rec(pcs[:t] + (pcs[t] + 1,) + pcs[t + 1:], order + [(t, pcs[t])])
        if done:
            out.add(run_order(threads, order))
    rec(tuple(0 for _ in threads), [])
    return out


def seq_keys(threads):
    out = set()
    for perm in itertools.permutations(range(len(threads))):
        out.add(run_order(threads, [(t, i) for t in perm for i in range(len(threads[t]))]))
    return out


def well_formed(threads, key):
    written = {'x': set(), 'y': set()}
    reads = {}
    for th in threads:
        for op in th:
            if op[0] == 'W':
                written[op[1]].add(op[2])
            else:
                reads[op[2]] = op[1]
    for r in range(4):
        if r in reads:
            if key[r] != 0 and key[r] not in written[reads[r]]:
                return False
        elif key[r] != 0xFF:
            return False
    for loc, v in (('x', key[4]), ('y', key[5])):
        if written[loc]:
            if v not in written[loc]:
                return False
        elif v != 0:
            return False
    return True


def code_of(obs, key):
    c = 0
    for i, o in enumerate(obs):
        v = key[o[1]] if o[0] == 'reg' else (key[4] if o[1] == 'x' else key[5])
        if v == o[2]:
            c |= 1 << i
    return c


# ---------------------------------------------------------------- statistics
def pois_cdf(k, lam):
    term = math.exp(-lam)
    s = term
    for i in range(1, k + 1):
        term *= lam / i
        s += term
    return s


def bisect(f, lo, hi):
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def pois_ci95(k):
    """exact (Garwood) two-sided 95% interval for a Poisson count k"""
    up = bisect(lambda lam: pois_cdf(k, lam) > 0.025, 0.0, 200.0)
    lo = 0.0 if k == 0 else bisect(lambda lam: pois_cdf(k - 1, lam) > 0.975, 0.0, 200.0)
    return lo, up


def one_sided_upper95_zero(n):
    """95% upper bound on a per-trial rate after 0 events in n trials: rule of three (-ln 0.05 / n)
    and the exact binomial 1 - 0.05**(1/n)"""
    return {'rule_of_three': -math.log(0.05) / n, 'exact_binomial': 1 - 0.05 ** (1.0 / n)} if n else None


# ---------------------------------------------------------------- PTX stress audit
def ptx_kernels(text):
    out = {}
    for m in re.finditer(r'\.visible \.entry (\w+)\((.*?)\n\}\n', text, re.S):
        out[m.group(1)] = m.group(2)
    return out


def audit_kernel(name, body):
    """every memory instruction of the kernel with the textually last definition chain of its address
    register traced back to a kernel parameter (base) -- valid here because each address is computed in
    the same basic block as its use (checked: the definition precedes the use and no label intervenes
    for loc-based addresses)."""
    lines = [l.strip() for l in body.split('\n')]
    ld_param = {}
    for l in lines:
        m = re.match(r'ld\.param\.u64 (%rd\d+), \[(\w+)\];', l)
        if m:
            ld_param[m.group(1)] = m.group(2)
    defs = {}
    mem = []
    section = 'entry'
    for idx, l in enumerate(lines):
        if l.endswith(':'):
            section = l[:-1].split('_', 1)[1]
            continue
        m = re.match(r'(?:@!?%p\d+ )?(ld|st|atom|red)\.([\w.]+) (?:(%[rq]\d+), )?\[(%rd\d+)(\+\d+)?\]', l)
        if m:
            reg = m.group(4)
            mem.append({'line': idx, 'section': section, 'op': m.group(1) + '.' + m.group(2), 'addr': reg,
                        'off': m.group(5) or '', 'base': base_of(reg, defs, ld_param)})
        m = re.match(r'(?:@!?%p\d+ )?[\w.]+ (%rd\d+), (.*);', l)
        if m and not l.startswith(('ld.', 'st.', 'atom.', 'red.')):
            defs[m.group(1)] = (idx, l)
        m = re.match(r'cvta\.to\.global\.u64 (%rd\d+), (%rd\d+);', l)
        if m:
            defs[m.group(1)] = (idx, l)
    return mem


def base_of(reg, defs, ld_param, depth=0):
    if depth > 20:
        return '?'
    if reg not in defs:
        return ld_param.get(reg, 'undefined')
    _, l = defs[reg]
    m = re.match(r'cvta\.to\.global\.u64 (%rd\d+), (%rd\d+);', l)
    if m:
        return ld_param.get(m.group(2), '?')
    m = re.match(r'add\.s64 (%rd\d+), (%rd\d+), (%rd\d+|\d+);', l)
    if m:
        a = m.group(2)
        if a == reg:              # in-place add: look at the earlier definition
            d2 = dict(defs)
            prev = [v for v in ALLDEFS.get(reg, []) if v[0] < defs[reg][0]]
            if prev:
                d2[reg] = prev[-1]
                return base_of(a, d2, ld_param, depth + 1)
            return ld_param.get(a, '?')
        return base_of(a, defs, ld_param, depth + 1)
    if l.startswith(('mul.wide', 'cvt.u64')):
        return 'offset-only'
    return '?'


ALLDEFS = {}


def stress_audit(ptx):
    ks = ptx_kernels(ptx)
    res = {}
    for name, body in sorted(ks.items()):
        if not name.startswith('t5v2_lit'):
            continue
        lines = [l.strip() for l in body.split('\n')]
        ALLDEFS.clear()
        for idx, l in enumerate(lines):
            m = re.match(r'(?:@!?%p\d+ )?(?!ld\.|st\.|atom\.|red\.)[\w.]+ (%rd\d+), ', l)
            if m:
                ALLDEFS.setdefault(m.group(1), []).append((idx, l))
        mem = audit_kernel(name, body)
        by = collections.defaultdict(set)
        for e in mem:
            by[e['section']].add((e['op'], e['addr'] + e['off'], e['base']))
        res[name] = {s: sorted(list(v)) for s, v in sorted(by.items())}
    loc = {}
    for name, secs in res.items():
        loc[name] = sorted(set((sec, op[0], op[1]) for sec, ops in secs.items() for op in ops if op[2] == 'p_loc'))
    nonrole = sorted(set((sec, op) for name in loc for sec, op, _ in loc[name] if not re.fullmatch(r'R\d', sec)))
    unknown = sorted(set((name, sec, op[0]) for name, secs in res.items() for sec, ops in secs.items() for op in ops
                         if op[2] in ('?', 'undefined', 'offset-only')))
    return {'memory_ops_by_kernel_and_section': res, 'p_loc_accesses_by_kernel': loc,
            'p_loc_accesses_outside_litmus_roles': nonrole, 'unresolved_bases': unknown}


def line_stress_disjoint():
    """same-line stress addresses: loc + inst*bsz + (k&1)*yoff + 64 + 4*(lane&15); x/y words: loc + inst*bsz
    (+ yoff).  Check (by enumeration over every distance used) that no stressed word is an x or y word of ANY
    instance, i.e. the stressed offsets modulo bsz never hit [0,4) or [yoff, yoff+4)."""
    out = {}
    for xy in (32, 64, 128, 256):
        bsz, yoff = 8 * xy, 4 * xy
        stressed = set()
        for k1 in (0, 1):
            for lane in range(32):
                off = k1 * yoff + 64 + 4 * (lane & 15)
                for b in range(4):
                    stressed.add((off + b) % bsz)
                assert off + 4 <= bsz
        xyb = set(range(0, 4)) | set(range(yoff, yoff + 4))
        out['xy%d' % xy] = {'bsz': bsz, 'yoff': yoff, 'stressed_byte_offsets': [min(stressed), max(stressed)],
                            'hits_x_or_y_word': bool(stressed & xyb),
                            'stressed_bytes_in_x_line': sorted(o for o in stressed if o < 128)[:1] +
                            sorted(o for o in stressed if o < 128)[-1:],
                            'stressed_bytes_in_y_line': sorted(o for o in stressed if yoff <= o < yoff + 128)[:1] +
                            sorted(o for o in stressed if yoff <= o < yoff + 128)[-1:]}
    return out


# ---------------------------------------------------------------- main analysis
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit('refusing to overwrite ' + a.out)
    meta = json.loads(rb(os.path.join(RUN, 'run_meta.json')))
    rec = json.loads(rb(os.path.join(RUN, 'tests', 'T5V2.json')))
    ptx = rb(os.path.join(RUN, 'kernels', 'T5V2.ptx'))
    craw = rb(CAT)
    out = {'run_id': RUN_ID, 'inputs': {
        'T5V2.json_sha256': sha(rb(os.path.join(RUN, 'tests', 'T5V2.json'))),
        'transfer_sha256': sha(rb(os.path.join(T5V2, 'results', RUN_ID + '.transfer.tar.xz'))),
        'ptx_sha256': sha(ptx), 'ptx_matches_run_meta': sha(ptx) == meta['module_sha256'],
        'catalogue_sha256': sha(craw), 'catalogue_matches_run': sha(craw) == meta['catalogue_sha256']}}
    assert out['inputs']['ptx_matches_run_meta'] and out['inputs']['catalogue_matches_run']
    br = json.loads(rb(os.path.join(os.path.dirname(M6), 'build_receipt.json')))
    m6_sha = sha(rb(M6))
    out['inputs']['m6_so_sha256'] = m6_sha
    out['inputs']['m6_bound_to_build_receipt'] = (m6_sha == br['library_sha256'] and br['status'] == 'passed'
                                                  and br['unproved_option_used'] is False)
    assert out['inputs']['m6_bound_to_build_receipt']
    lib = ctypes.CDLL(M6)
    allowed = lib.gpu_mm_memmodel_allowed
    allowed.restype, allowed.argtypes = ctypes.c_uint32, [ctypes.c_uint32, ctypes.c_uint32]
    cat = json.loads(craw)
    prof = meta['profile_values']
    K = prof['rounds']
    nsm = rec['device']['sm_count']
    G, T = nsm * prof['ctas_per_sm'], prof['block']
    out['device'] = {k: rec['device'].get(k) for k in ('name', 'sm_count', 'compute_capability', 'cuda_driver_api_version', 'uuid')}
    out['worker'] = {k: rec.get(k) for k in ('status', 'started_utc', 'finished_utc', 'worker_seconds', 'errors', 'notes')}
    sys.path.insert(0, T5V2)
    import t5v2_ref as V   # placement regeneration only
    tests = {}
    weak_events = []
    for t in cat['tests']:
        tid, name = t['id'], t['name']
        threads = [parse_thread(s) for s in t['threads']]
        obs = [parse_obs(o) for o in t['observables']]
        nr = len(threads)
        sck, sqk = sc_keys(threads), seq_keys(threads)
        ver = {c: int(allowed(tid, c)) for c in range(1 << len(obs))}
        trec = rec['tests'][str(tid)]
        tot = collections.Counter()
        per_launch = []
        cls_tot = collections.Counter()
        by_cfg = collections.defaultdict(collections.Counter)
        incons = []
        for lrec in trec['launches']:
            L, cfg = lrec['launch'], lrec['cfg']
            lh = collections.Counter({k: v for k, v in lrec['hist'].items()})
            dsum = collections.Counter()
            lcls = collections.Counter()
            for dc, h in enumerate(lrec['hist_by_delay_class']):
                dsum.update(h)
                for k, v in h.items():
                    key = tuple(bytes.fromhex(k))
                    if not well_formed(threads, key):
                        c = 'invalid'
                    elif key in sqk:
                        c = 'sequential'
                    elif key in sck:
                        c = 'interleaved'
                    else:
                        c = 'non_sc'
                    lcls[c] += v
                    combo = (cfg['placement'], cfg['stress'], cfg['xy_words'], cfg['pre_iters'], dc)
                    by_cfg[combo][c] += v
                    by_cfg[combo]['instances'] += v
                    if c == 'non_sc':
                        weak_events.append({'test': name, 'launch': L, 'delay_class': dc,
                                            'delay_mask_cycles': prof['delay_masks'][dc],
                                            'rounds_of_this_class': [k2 for k2 in range(K) if k2 & 3 == dc],
                                            'key': {'r0': key[0], 'r1': key[1], 'r2': key[2], 'r3': key[3],
                                                    'final_x': key[4], 'final_y': key[5]},
                                            'key_hex': k, 'code': code_of(obs, key),
                                            'm6_verdict': {1: 'allowed', 0: 'forbidden'}.get(ver[code_of(obs, key)], 'bad'),
                                            'count': v, 'cfg': cfg, 'stat': dict(zip(STAT_NAMES, lrec['stat'])),
                                            'N': lrec['N'], 'ntw': lrec['ntw'],
                                            'timing_rounds_0_3': lrec.get('timing_compact')})
            if dsum != lh:
                incons.append(('launch_hist_ne_delay_class_sum', L))
            if sum(lh.values()) != K * lrec['N']:
                incons.append(('launch_hist_ne_KxN', L))
            st = lrec['stat']
            if st[2] != lrec['ntw'] * 32 or st[4] != G * T - lrec['ntw'] * 32:
                incons.append(('threads_not_all_finished', L))
            tot.update(lh)
            cls_tot.update(lcls)
            per_launch.append({'launch': L, 'placement': cfg['placement'], 'stress': cfg['stress'], 'xy_words': cfg['xy_words'],
                               'pre_iters': cfg['pre_iters'], 'instances': sum(lh.values()),
                               'interleaved': lcls['interleaved'], 'non_sc': lcls['non_sc'],
                               'interleaved_fraction': round(lcls['interleaved'] / sum(lh.values()), 5),
                               'stat': dict(zip(STAT_NAMES, st))})
        if tot != collections.Counter(trec['hist']):
            incons.append(('test_hist_ne_sum_of_launches', None))
        n = sum(tot.values())
        codes = collections.Counter()
        for k, v in tot.items():
            key = tuple(bytes.fromhex(k))
            if well_formed(threads, key):
                codes[code_of(obs, key)] += v
        forb_codes = sorted(c for c, x in ver.items() if x == 0)
        obs_forb = {c: codes[c] for c in forb_codes if codes.get(c)}
        observed_codes = sorted(codes)
        weak_code = t['weak_code']
        k_weak = codes.get(weak_code, 0)
        ninter = cls_tot['interleaved']
        row = {'id': tid, 'name': name, 'roles': nr, 'catalogue_weak_verdict': t['expected_weak_verdict'],
               'weak_code': weak_code, 'instances': n, 'launches': len(trec['launches']),
               'classes': dict(cls_tot), 'interleaved_fraction': round(ninter / n, 5),
               'codes_observed': {str(c): codes[c] for c in observed_codes},
               'm6_allowed_codes': sorted(c for c, x in ver.items() if x == 1), 'm6_forbidden_codes': forb_codes,
               'observed_subset_of_m6_allowed': all(ver[c] == 1 for c in observed_codes),
               'sc_codes': sorted(set(code_of(obs, k) for k in sck)),
               'observed_forbidden': obs_forb, 'weak_observed': k_weak,
               'consistency_problems': incons}
        if k_weak:
            lo, up = pois_ci95(k_weak)
            row['weak_rate'] = {'per_instance': k_weak / n, 'per_instance_95ci': [lo / n, up / n],
                                'per_interleaved_instance': k_weak / ninter,
                                'per_interleaved_instance_95ci': [lo / ninter, up / ninter]}
        else:
            row['weak_rate_95_upper_bound'] = {'per_instance': one_sided_upper95_zero(n),
                                               'per_interleaved_instance': one_sided_upper95_zero(ninter)}
        if forb_codes:
            row['forbidden_95_upper_bound_per_interleaved_instance'] = one_sided_upper95_zero(ninter) if not obs_forb else None
        # breakdown by placement / stress / distance / delay class
        agg = {}
        for dim, idx in (('placement', 0), ('stress', 1), ('xy_words', 2), ('pre_iters', 3), ('delay_class', 4)):
            d = collections.defaultdict(collections.Counter)
            for combo, c in by_cfg.items():
                d[str(combo[idx])].update(c)
            agg[dim] = {k: {'instances': v['instances'], 'interleaved': v['interleaved'], 'non_sc': v['non_sc'],
                            'interleaved_fraction': round(v['interleaved'] / v['instances'], 5)} for k, v in sorted(d.items())}
        row['by'] = agg
        row['per_launch'] = per_launch
        tests[name] = row
    out['tests'] = tests
    out['weak_events'] = weak_events
    # where did the weak outcomes come from; regenerate those launches' placements
    regen = []
    for e in weak_events:
        t = [x for x in cat['tests'] if x['name'] == e['test']][0]
        nr = len(t['threads'])
        lrec = rec['tests'][str(t['id'])]['launches'][e['launch']]
        cfg2 = V.launch_cfg(prof, meta['seed'], t['id'], e['launch'])
        asg, groups = V.assign(prof, nsm, nr, cfg2)
        ab = V.assign_bytes(asg)
        ctas_distinct = all(len(set(c for c, w in g)) == nr for g in groups)
        regen.append({'test': e['test'], 'launch': e['launch'], 'cfg_regenerates': cfg2 == lrec['cfg'],
                      'assign_sha256_matches_launch_record': sha(ab) == lrec['assign_sha256'],
                      'instances_per_round': len(groups) * 32, 'roles_in_distinct_ctas': ctas_distinct})
    out['weak_launch_placements'] = regen
    # timing (rounds 0-3 of every launch are timed): did a weak key fall in a timed round?
    timed = []
    for e in weak_events:
        trec = rec['tests'][str([x for x in cat['tests'] if x['name'] == e['test']][0]['id'])]
        combo = '%s/%s' % (e['cfg']['placement'], e['cfg']['stress'])
        sk = trec['timing_by_combo'].get(combo, {}).get('skew_by_key', {}).get(e['key_hex'])
        timed.append({'test': e['test'], 'launch': e['launch'], 'combo': combo, 'skew_bins_if_timed': sk})
    out['weak_keys_in_timed_rounds'] = timed
    # timing summary of the launches with weak outcomes (rounds 0-3)
    out['stress_audit_ptx'] = stress_audit(ptx.decode())
    out['line_stress_offsets'] = line_stress_disjoint()
    # late / timeout counters per placement and stress over all tests
    lw = collections.defaultdict(collections.Counter)
    for t in cat['tests']:
        trec = rec['tests'][str(t['id'])]
        nr = len(t['threads'])
        for lrec in trec['launches']:
            combo = '%s/%s' % (lrec['cfg']['placement'], lrec['cfg']['stress'])
            lw[combo]['warp_rounds'] += lrec['ntw'] * K
            for i, nm in enumerate(STAT_NAMES):
                if nm in ('go_poll_timeouts', 'timer_spin_timeouts', 'late_warp_rounds'):
                    lw[combo][nm] += lrec['stat'][i]
    out['release_counters_by_combo'] = {k: dict(v) for k, v in sorted(lw.items())}
    tim = {}
    for nm in ('MP', 'SB', 'LB'):
        t = [x for x in cat['tests'] if x['name'] == nm][0]
        trec = rec['tests'][str(t['id'])]
        for combo, s in sorted(trec['timing_by_combo'].items()):
            ni = s['instances']
            tim.setdefault(nm, {})[combo] = {'timed_instances': ni, 'aligned_fraction': round(s['aligned'] / ni, 4),
                                             'same_sm_fraction': round(s['same_sm'] / ni, 4),
                                             'overlap_fraction_of_aligned': round(s['overlap_aligned'] / s['aligned'], 4) if s['aligned'] else None,
                                             'flags': s['flags']}
    out['timing_rounds_0_3_by_combo'] = tim
    with open(a.out, 'w') as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
    # short text summary
    print('run', RUN_ID, 'inputs', json.dumps(out['inputs']))
    for nm, r in tests.items():
        print('%-12s n=%d inter=%d (%.4f) weak=%d nonSC=%d forbidden_obs=%s subset=%s incons=%s' % (
            nm, r['instances'], r['classes'].get('interleaved', 0), r['interleaved_fraction'], r['weak_observed'],
            r['classes'].get('non_sc', 0), r['observed_forbidden'], r['observed_subset_of_m6_allowed'], r['consistency_problems']))
    for e in weak_events:
        print('WEAK', e['test'], 'L%d' % e['launch'], 'dc%d' % e['delay_class'], e['key_hex'], 'x%d' % e['count'], e['m6_verdict'],
              e['cfg']['placement'], e['cfg']['stress'], 'xy', e['cfg']['xy_words'], 'pre', e['cfg']['pre_iters'],
              'tn', e['cfg']['target_n'], 'stride', e['cfg']['target_stride_words'], 'pat', e['cfg']['pattern'], e['stat'])
    print('regen', json.dumps(regen))
    print('timed', json.dumps(timed))
    print('line', json.dumps(out['line_stress_offsets']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
