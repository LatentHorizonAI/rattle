#!/usr/bin/env python3
"""check_t5v2.py -- check a T5v2 results folder (or its transfer.tar.xz) on review host.

    python3 -I -B check_t5v2.py <results_dir | transfer.tar.xz> --out report.json [--oracle-root DIR] [--no-oracles]

Outcome rules are those of M7 T5 and are applied with check_results.py's own functions (lit_parse,
lit_code, lit_sc_codes, lit_key_ok, Oracles): an observed outcome that the m6 model forbids is a
FINDING; an allowed outcome, observed or not, is fine.  In addition to M7's T5 checks this checker
  * verifies every raw array against both GPU-side sha256 records;
  * regenerates every launch's configuration and placement and compares the placement's sha256 with
    the one recorded at launch time, and checks the placement invariants (R distinct warps per
    instance, distinct CTAs for 'xcta', one CTA for 'intra', role-homogeneous warps);
  * checks that the test histogram equals the sum of the launch histograms, that every launch
    histogram equals the sum of its delay-class histograms and covers exactly K x N instances, that
    the transferred raw keys reproduce their launch histograms, that every testing and stressing
    thread finished, and reports barrier / timer timeouts as WARN;
  * recomputes the timing summaries of the launches whose raw timing records were transferred;
  * reports litmus strength: the fraction of instances whose outcome needs an interleaving of the
    roles (SC but not reachable by running whole threads one after another), per placement, stress
    mode and delay class, the timing alignment, overlap and skew, and rule-of-three bounds.
Exit status: 0 PASS (or PASS_SUBSET), 1 FAIL, 2 FINDINGS, 3 incomplete / integrity problem.
"""
import argparse
import array
import collections
import itertools
import json
import lzma
import os
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402
import t5v2_ref as V  # noqa: E402
import t5v2_kernels as KV  # noqa: E402
import check_results as C  # noqa: E402

SUITE_ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
PASS, FAIL, WARN, ERROR, FINDING, NOT_CHECKED = C.PASS, C.FAIL, C.WARN, C.ERROR, C.FINDING, C.NOT_CHECKED
M32 = 0xFFFFFFFF


class Results(object):
    def __init__(self, path):
        self.path = os.path.abspath(path)
        files = {}
        if os.path.isdir(path):
            for dp, dn, fns in os.walk(path):
                for fn in fns:
                    full = os.path.join(dp, fn)
                    rel = os.path.relpath(full, path).replace(os.sep, '/')
                    if rel.endswith(('.json', '.xz', '.ptx', '.bin.z')) and not rel.startswith('check_report'):
                        with open(full, 'rb') as f:
                            files[rel] = f.read()
        else:
            with tarfile.open(path, 'r:*') as tf:
                for m in tf.getmembers():
                    parts = m.name.split('/')
                    if not m.isfile():
                        continue
                    if m.name.startswith('/') or '..' in parts or len(parts) < 2:
                        raise ValueError('unsafe member name in archive: %r' % m.name)
                    files['/'.join(parts[1:])] = tf.extractfile(m).read()
        self._init(files)

    @classmethod
    def from_files(cls, files, path='<memory>'):
        self = cls.__new__(cls)
        self.path = path
        self._init(files)
        return self

    def _init(self, files):
        self.files = files
        self.meta = json.loads(files['run_meta.json'].decode())
        self.receipt = json.loads(files['receipt.json'].decode()) if 'receipt.json' in files else {}
        self.rec = json.loads(files['tests/T5V2.json'].decode()) if 'tests/T5V2.json' in files else None
        self.index = json.loads(files['pack/index.json'].decode())['entries'] if 'pack/index.json' in files else {}
        self.prof = V.profile(self.meta['profile'])
        self.seed = self.meta['seed']
        self.integrity = []
        self._cache = {}

    def raw(self, name):
        """decoded raw array, or None when absent / not transferred (absence of a transferred array is
        an integrity problem; local_only arrays are skipped by the caller)."""
        if name in self._cache:
            return self._cache[name]
        ent = self.index.get(name)
        data = None
        try:
            if ent is None or ent.get('local_only'):
                if ent is None:
                    self.integrity.append({'array': name, 'problem': 'absent from pack index'})
                self._cache[name] = None
                return None
            data = lzma.decompress(self.files[ent['file']])
            recd = (self.rec or {}).get('raw', {}).get(name, {})
            if R.sha256(data) != ent['sha256'] or ent['sha256'] != recd.get('sha256') or len(data) != recd.get('bytes'):
                self.integrity.append({'array': name, 'problem': 'sha256/size mismatch after decoding'})
                data = None
        except Exception as e:
            self.integrity.append({'array': name, 'problem': 'decode error %r' % (e,)})
            data = None
        self._cache[name] = data
        return data


def seq_codes(threads, obs):
    """outcome codes reachable by running whole threads one after another, in every order"""
    out = set()
    for perm in itertools.permutations(range(len(threads))):
        mem, regs = {'x': 0, 'y': 0}, {}
        for t in perm:
            for op in threads[t]:
                if op[0] == 'W':
                    mem[op[1]] = op[2]
                elif op[0] == 'R':
                    regs[op[2]] = mem[op[1]]
        out.add(C.lit_code(obs, regs, mem['x'], mem['y']))
    return out


def key_code(threads, obs, kb):
    if not C.lit_key_ok(threads, kb):
        return None
    regs = {i: kb[i] for i in range(4) if kb[i] != 0xFF}
    return C.lit_code(obs, regs, kb[4], kb[5])


def q_array(b):
    a = array.array('Q')
    a.frombytes(b)
    if sys.byteorder != 'little':
        a.byteswap()
    return a


def hist_hex(counter):
    return {(k & 0xFFFFFFFFFFFF).to_bytes(6, 'little').hex(): v for k, v in sorted(counter.items())}


def assign_invariants(a, groups, lay, nr, placement):
    """True if the placement is what the design says; returns (ok, detail)."""
    G, T = lay['G'], lay['T']
    inst = collections.defaultdict(list)
    for w in range(G * T // 32):
        lanes = a[w * 32:(w + 1) * 32]
        if all(x == V.SENT for x in lanes):
            continue
        if any(x == V.SENT for x in lanes):
            return False, 'warp %d mixes testing and stressing lanes' % w
        roles = set(x & 3 for x in lanes)
        grps = set((x >> 2) >> 5 for x in lanes)
        if len(roles) != 1 or len(grps) != 1:
            return False, 'warp %d is not role-homogeneous' % w
        for lane, x in enumerate(lanes):
            inst[x >> 2].append((x & 3, w // (T // 32), w))
    if len(inst) != len(groups) * 32:
        return False, 'instance count %d != %d' % (len(inst), len(groups) * 32)
    for i, lst in inst.items():
        if sorted(r for r, _, _ in lst) != list(range(nr)):
            return False, 'instance %d roles %r' % (i, sorted(r for r, _, _ in lst))
        if len(set(w for _, _, w in lst)) != nr:
            return False, 'instance %d roles not in distinct warps' % i
        ctas = set(c for _, c, _ in lst)
        if placement == 'xcta' and len(ctas) != nr:
            return False, 'xcta instance %d not in distinct CTAs' % i
        if placement == 'intra' and len(ctas) != 1:
            return False, 'intra instance %d spans CTAs' % i
    return True, None


def skew_stats(skew_by_key, cls_of_key):
    """per outcome class: aligned count and quantiles of the binned skew (bin units of SKEW_BIN cycles)"""
    out = {}
    for key, d in skew_by_key.items():
        cl = cls_of_key.get(key, 'invalid')
        o = out.setdefault(cl, collections.Counter())
        for b, v in d.items():
            o[b] += v
    res = {}
    for cl, c in out.items():
        al = sorted((int(b), v) for b, v in c.items() if b != 'unaligned')
        n = sum(v for _, v in al)
        q = {}
        if n:
            acc = 0
            marks = {0.05: None, 0.25: None, 0.5: None, 0.75: None, 0.95: None}
            for b, v in al:
                acc += v
                for m in marks:
                    if marks[m] is None and acc >= m * n:
                        marks[m] = b * V.SKEW_BIN
            q = {'p%02d_cycles' % int(m * 100): marks[m] for m in sorted(marks)}
            q['abs_skew_le_64_cycles'] = sum(v for b, v in al if -2 <= b <= 1) / n
        res[cl] = {'aligned': n, 'unaligned': c.get('unaligned', 0), 'skew_quantiles': q}
    return res


def check_test(res, tr, orc, t_cat, cat_tests_by_id):
    rec = res.rec
    tid = int(t_cat['id'])
    threads, obs = C.lit_parse(t_cat)
    nr = len(threads)
    trec = rec['tests'].get(str(tid))
    if trec is None:
        tr.check('T5v2 %s ran' % t_cat['name'], False, status=ERROR)
        return None
    prof = res.prof
    nsm = (rec.get('device') or {}).get('sm_count')
    lay = V.layout(prof, nsm)
    K = lay['K']
    nl_exp = prof['launches'] - trec.get('skipped_budget', 0)
    tr.check('T5v2 %s: %d launches recorded (%d skipped by the time budget)' % (t_cat['name'], len(trec['launches']),
                                                                               trec.get('skipped_budget', 0)),
             len(trec['launches']) == nl_exp and [l['launch'] for l in trec['launches']] == list(range(nl_exp)))
    if trec.get('skipped_budget'):
        tr.check('T5v2 %s: all scheduled launches ran' % t_cat['name'], False,
                 {'skipped_budget': trec['skipped_budget']}, status=WARN)
    sc = C.lit_sc_codes(threads, obs)
    seq = seq_codes(threads, obs)
    inter = sc - seq
    f_allowed = orc.get('gpu_mm_memmodel_allowed')
    ver = {c: int(f_allowed(tid, c)) for c in range(1 << len(obs))} if f_allowed else None
    weak = int(t_cat['weak_code'])
    code_of = {}
    cls_of_key = {}
    bad = collections.Counter()
    first = []
    total = collections.Counter()
    strength = collections.defaultdict(lambda: collections.Counter())
    stats_acc = collections.Counter()
    for lrec in trec['launches']:
        L = lrec['launch']
        cfg = V.launch_cfg(prof, res.seed, tid, L)
        if cfg != lrec['cfg']:
            bad['cfg_regenerate'] += 1
            continue
        a, groups = V.assign(prof, nsm, nr, cfg)
        N, ntw = len(groups) * 32, len(groups) * nr
        if R.sha256(V.assign_bytes(a)) != lrec['assign_sha256'] or N != lrec['N'] or ntw != lrec['ntw']:
            bad['assign_regenerate'] += 1
        ok, why = assign_invariants(a, groups, lay, nr, cfg['placement'])
        if not ok:
            bad['assign_invariants'] += 1
            if len(first) < 5:
                first.append({'launch': L, 'assign': why})
        lh = collections.Counter({bytes.fromhex(k): v for k, v in lrec['hist'].items()})
        cls_sum = collections.Counter()
        for h in lrec['hist_by_delay_class']:
            cls_sum.update({bytes.fromhex(k): v for k, v in h.items()})
        if cls_sum != lh:
            bad['launch_hist_ne_sum_of_delay_classes'] += 1
        if sum(lh.values()) != K * N:
            bad['launch_hist_not_K_x_N'] += 1
        if lrec.get('keys_pad_nonzero'):
            bad['keys_pad_nonzero'] += 1
        total.update(lh)
        st = lrec['stat']
        if st[2] != ntw * 32:
            bad['testing_threads_not_all_finished'] += 1
        if st[4] != lay['G'] * lay['T'] - ntw * 32:
            bad['stressing_threads_not_all_finished'] += 1
        for i, nm in enumerate(V.STAT_WORDS[:6]):
            stats_acc[nm] += st[i]
        stats_acc['warp_rounds'] += ntw * K
        for dc, h in enumerate(lrec['hist_by_delay_class']):
            for k, v in h.items():
                kb = bytes.fromhex(k)
                if k not in code_of:
                    code_of[k] = key_code(threads, obs, kb)
                c = code_of[k]
                combo = (cfg['placement'], cfg['stress'], cfg['xy_words'], cfg['pre_iters'], dc)
                strength[combo]['instances'] += v
                if c is None:
                    strength[combo]['invalid'] += v
                elif c in inter:
                    strength[combo]['interleaved'] += v
                elif c not in sc:
                    strength[combo]['non_sc'] += v
        # transferred raw keys reproduce the launch histogram (per delay class)
        kname = 't5v2_%02d_keys_L%d' % (tid, L)
        ie = res.index.get(kname)
        if ie is not None and not ie.get('local_only'):
            kb_raw = res.raw(kname)
            if kb_raw is None or len(kb_raw) != K * N * 8:
                bad['raw_keys_missing_or_short'] += 1
            else:
                kq = q_array(kb_raw)
                pc = [collections.Counter() for _ in range(4)]
                for k in range(K):
                    pc[k & 3].update(kq[k * N:(k + 1) * N])
                if [hist_hex(c) for c in pc] != lrec['hist_by_delay_class']:
                    bad['raw_keys_do_not_reproduce_histograms'] += 1
                tname = 't5v2_%02d_tim_L%d' % (tid, L)
                te = res.index.get(tname)
                if te is not None and not te.get('local_only'):
                    tb = res.raw(tname)
                    Kt = min(prof['timing_rounds'], K)
                    if tb is None or len(tb) != Kt * N * nr * 16:
                        bad['raw_timing_missing_or_short'] += 1
                    elif V.timing_summary(R.bytes_u32(tb), kq, N, nr, Kt) != lrec.get('timing'):
                        bad['raw_timing_does_not_reproduce_summary'] += 1
    th = collections.Counter({bytes.fromhex(k): v for k, v in trec['hist'].items()})
    tr.check('T5v2 %s: test histogram == sum of launch histograms' % t_cat['name'], th == total)
    tr.check('T5v2 %s: launch configurations and placements regenerate (sha256 at launch time), placement invariants hold, '
             'histograms cover K x N instances per launch and equal the sum of their delay classes, every testing and '
             'stressing thread finished, transferred raw keys and timing reproduce the records' % t_cat['name'],
             not bad, {'problems': dict(bad), 'first': first})
    to = stats_acc['go_poll_timeouts_warp_rounds'] + stats_acc['timer_spin_timeouts_warp_rounds']
    if to:
        tr.check('T5v2 %s: no go-word or timer timeouts' % t_cat['name'], False,
                 {'go_poll_timeouts': stats_acc['go_poll_timeouts_warp_rounds'],
                  'timer_timeouts': stats_acc['timer_spin_timeouts_warp_rounds']}, status=WARN)
    invalid = sum(v for k, v in th.items() if not C.lit_key_ok(threads, k))
    tr.check('T5v2 %s: every instance has well-formed registers and final values' % t_cat['name'], invalid == 0,
             {'invalid_instances': invalid})
    codes = collections.Counter()
    for k, v in th.items():
        c = key_code(threads, obs, k)
        if c is not None:
            codes[c] += v
    tr.check('T5v2 %s: catalogue weak code %d is not SC-reachable (catalogue sanity)' % (t_cat['name'], weak), weak not in sc)
    findings = []
    row = {'id': tid, 'name': t_cat['name'], 'roles': nr, 'instances': sum(th.values()),
           'launches': len(trec['launches']), 'codes': {str(c): n for c, n in sorted(codes.items())},
           'sc_codes': sorted(sc), 'sequential_codes': sorted(seq), 'interleaved_codes': sorted(inter),
           'weak_code': weak, 'catalogue_weak_verdict': t_cat['expected_weak_verdict'],
           'weak_observed': codes.get(weak, 0)}
    if ver is not None:
        bad_sc = [c for c in sc if ver[c] != 1]
        tr.ocheck('m6 allows every SC-reachable outcome of %s' % t_cat['name'], PASS if not bad_sc else FAIL, {'codes': bad_sc})
        exp = 1 if t_cat['expected_weak_verdict'] == 'allowed' else 0
        tr.ocheck('m6 verdict of the weak outcome of %s == catalogue (%s)' % (t_cat['name'], t_cat['expected_weak_verdict']),
                  PASS if ver[weak] == exp else FAIL, {'model': ver[weak]})
        forb = {c: n for c, n in codes.items() if ver.get(c) == 0}
        row['model_allowed_codes'] = sorted(c for c, v in ver.items() if v == 1)
        if forb:
            findings.append({'test': t_cat['name'], 'observed_forbidden_codes': forb, 'by': 'm6 oracle'})
            tr.check('T5v2 %s: no observed outcome is forbidden by the model' % t_cat['name'], False,
                     {'FINDING': 'observed outcome(s) forbidden by the proved model', 'codes': forb}, status=FINDING)
        else:
            tr.check('T5v2 %s: no observed outcome is forbidden by the model (m6)' % t_cat['name'], True)
        row['verdict_source'] = 'm6 oracle'
    else:
        tr.ocheck('m6 gpu_mm_memmodel_allowed', NOT_CHECKED, orc.why('m6_memmodel', 'gpu_mm_memmodel_allowed'))
        ow = codes.get(weak, 0)
        if t_cat['expected_weak_verdict'] == 'forbidden' and ow:
            findings.append({'test': t_cat['name'], 'observed_forbidden_codes': {weak: ow}, 'by': 'catalogue'})
            tr.check('T5v2 %s: catalogue-forbidden weak outcome not observed' % t_cat['name'], False,
                     {'FINDING': 'catalogue-forbidden weak outcome observed', 'count': ow}, status=FINDING)
        else:
            tr.check('T5v2 %s: catalogue-forbidden weak outcome not observed (reference only; m6 NOT_CHECKED)' % t_cat['name'], True)
        uncl = {c: n for c, n in codes.items() if c not in sc and c != weak}
        if uncl:
            tr.check('T5v2 %s: every observed outcome is SC or the catalogued weak outcome' % t_cat['name'], False,
                     {'unclassified_codes': uncl}, status=WARN)
        row['verdict_source'] = 'catalogue + SC enumeration (m6 oracle missing)'
    n = row['instances']
    ninter = sum(v for c, v in codes.items() if c in inter)
    row['interleaved_instances'] = ninter
    row['interleaved_fraction'] = round(ninter / n, 6) if n else None
    row['non_sc_observed'] = sum(v for c, v in codes.items() if c not in sc)
    row['rule_of_three_95_upper_bound_weak_per_instance'] = round(2.996 / n, 9) if n else None
    row['rule_of_three_95_upper_bound_weak_per_interleaved_instance'] = round(2.996 / ninter, 7) if ninter else None
    row['strength_by_placement_stress_delayclass'] = {
        '%s/%s/xy%d/pre%d/d%d' % k: {'instances': v['instances'], 'interleaved': v['interleaved'], 'non_sc': v['non_sc'],
                          'interleaved_fraction': round(v['interleaved'] / v['instances'], 6) if v['instances'] else None}
        for k, v in sorted(strength.items())}
    for k in code_of:
        c = code_of[k]
        cls_of_key[k] = 'invalid' if c is None else ('interleaved' if c in inter else ('sequential' if c in seq else 'non_sc'))
    tim = {}
    for combo, s in sorted(trec.get('timing_by_combo', {}).items()):
        for k in s.get('skew_by_key', {}):
            if k not in cls_of_key:
                c = key_code(threads, obs, bytes.fromhex(k))
                cls_of_key[k] = 'invalid' if c is None else ('interleaved' if c in inter else ('sequential' if c in seq else 'non_sc'))
        ni = s.get('instances', 0)
        tim[combo] = {'instances': ni, 'aligned_fraction': round(s['aligned'] / ni, 4) if ni else None,
                      'same_sm_fraction': round(s['same_sm'] / ni, 4) if ni else None,
                      'overlap_fraction_of_aligned': round(s['overlap_aligned'] / s['aligned'], 4) if s.get('aligned') else None,
                      'mean_litmus_duration_cycles_by_role': [round(d / ni, 1) for d in s['dur_sum_by_role']] if ni else None,
                      'mean_release_to_start_cycles': round(s['start_sum_aligned'] / (s['aligned'] * nr), 1) if s.get('aligned') else None,
                      'flags': s.get('flags'), 'skew_by_outcome_class': skew_stats(s.get('skew_by_key', {}), cls_of_key)}
    row['timing_by_placement_stress'] = tim
    nwr = stats_acc['warp_rounds']
    row['device_counters'] = dict(stats_acc)
    row['late_warp_round_fraction'] = round(stats_acc['late_warp_rounds'] / nwr, 5) if nwr else None
    return row, findings


def check_provenance(res, tr):
    text = KV.module_text(os.path.join(HERE, 'litmus_catalogue.json'))
    sha = R.sha256(text.encode())
    jit = (res.rec or {}).get('module', {}).get('sha256')
    shipped = res.files.get('kernels/T5V2.ptx')
    tr.check('PTX regenerated from this t5v2_kernels.py == PTX recorded and JIT-compiled on the device',
             sha == res.meta.get('module_sha256') == jit and (shipped is None or R.sha256(shipped) == sha),
             {'regenerated': sha, 'run_meta': res.meta.get('module_sha256'), 'jit': jit})
    local = {}
    for n, s in res.meta.get('scripts', {}).items():
        p = os.path.join(HERE, n)
        cur = None
        if os.path.exists(p):
            with open(p, 'rb') as f:
                cur = R.sha256(f.read())
        if s != cur:
            local[n] = {'run': s, 'review host': cur}
    tr.check('scripts on review host == scripts that ran (sha256)', not local, local, status=None if not local else WARN)
    with open(os.path.join(HERE, 'litmus_catalogue.json'), 'rb') as f:
        cs = R.sha256(f.read())
    with open(os.path.join(SUITE_ROOT, 'shared', 'litmus_catalogue.json'), 'rb') as f:
        ss = R.sha256(f.read())
    tr.check('catalogue used == shared/litmus_catalogue.json', res.meta.get('catalogue_sha256') == cs == ss,
             {'run': res.meta.get('catalogue_sha256'), 't5v2': cs, 'shared': ss})
    tr.info['backend'] = res.meta.get('backend')
    if res.meta.get('backend') != 'cuda':
        tr.check('results come from real silicon (backend cuda)', False,
                 'backend %r: harness self-test data, NOT conformance evidence' % res.meta.get('backend'), status=WARN)
    rec = res.rec or {}
    tr.info['device'] = rec.get('device')
    tr.info['smoke'] = rec.get('smoke')
    tr.info['worker_status'] = rec.get('status')
    tr.info['worker_seconds'] = rec.get('worker_seconds')
    tr.info['notes'] = rec.get('notes')
    tr.check('worker completed (smoke ok)', rec.get('status') in ('completed', 'completed_partial_budget') and
             (rec.get('smoke') or {}).get('ok'), {'status': rec.get('status'), 'errors': rec.get('errors')},
             status=None if rec.get('status') in ('completed', 'completed_partial_budget') else ERROR)
    tr.check('transfer integrity: every transferred raw array decoded and matched both GPU-side sha256 records',
             not res.integrity, res.integrity, status=None if not res.integrity else ERROR)


def run_checks(res, orc):
    cat = json.load(open(os.path.join(HERE, 'litmus_catalogue.json')))
    report = {'schema': V.SCHEMA + '.check_report', 'checked_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'input': res.path, 'run_id': res.meta.get('run_id'), 'backend': res.meta.get('backend'),
              'profile': res.meta.get('profile'), 'seed': res.seed, 'oracles': orc.status}
    t0 = time.time()
    tr = C.TR('T5V2')
    table, findings = [], []
    if res.rec is None or res.rec.get('status') not in ('completed', 'completed_partial_budget'):
        tr.check('T5v2 worker completed', False, {'status': (res.rec or {}).get('status'),
                                                  'errors': (res.rec or {}).get('errors')}, status=ERROR)
    by_id = {int(t['id']): t for t in cat['tests']}
    for tid in res.meta.get('test_ids', []):
        if res.rec is None:
            break
        try:
            out = check_test(res, tr, orc, by_id[tid], by_id)
        except Exception as e:
            import traceback
            tr.check('T5v2 test %d checker ran' % tid, False, {'exception': repr(e), 'traceback': traceback.format_exc()[-3000:]},
                     status=ERROR)
            continue
        if out is not None:
            table.append(out[0])
            findings += out[1]
    tr.info['litmus_table'] = table
    tr.info['findings'] = findings
    report['tests'] = {'T5V2': tr.as_dict()}
    prov = C.TR('provenance')
    check_provenance(res, prov)
    report['provenance'] = prov.as_dict()
    st, pst = report['tests']['T5V2']['status'], report['provenance']['status']
    if ERROR in (st, pst):
        verdict = 'INCOMPLETE_OR_INTEGRITY_ERROR'
    elif FAIL in (st, pst):
        verdict = 'FAIL'
    else:
        verdict = 'PASS'
    cat_ids = [int(t['id']) for t in cat['tests']]
    if verdict == 'PASS' and sorted(res.meta.get('test_ids', [])) != sorted(cat_ids):
        verdict = 'PASS_SUBSET'
    if findings:
        verdict = 'FINDINGS' if verdict in ('PASS', 'PASS_SUBSET') else verdict + '+FINDINGS'
    report['verdict'] = verdict
    report['findings'] = findings
    report['warnings'] = [c['name'] for c in tr.checks + prov.checks if c['status'] == WARN]
    report['oracles_not_checked'] = sorted(set(o['name'] for o in tr.oracle if o['status'] == NOT_CHECKED))
    report['scope'] = ('One device, one driver, sampled executions: conformance evidence for the model, never a proof. '
                       'Seeing no weak outcome does not show it is impossible; see interleaved_fraction for how often '
                       'the roles actually raced.' if res.meta.get('backend') == 'cuda' else
                       'NOT silicon: backend %s (harness self-test only).' % res.meta.get('backend'))
    report['check_seconds'] = round(time.time() - t0, 2)
    return report


def summarize(report):
    out = ['T5v2 check: run %s backend=%s profile=%s -> %s' % (report['run_id'], report['backend'], report['profile'],
                                                             report['verdict'])]
    dev = report['provenance']['info'].get('device') or {}
    out.append('device: %s sm=%s  worker %s in %s s' % (dev.get('name'), dev.get('sm_count'),
                                                       report['provenance']['info'].get('worker_status'),
                                                       report['provenance']['info'].get('worker_seconds')))
    for part in (report['tests']['T5V2'], report['provenance']):
        for c in part['checks']:
            if c['status'] != PASS:
                out.append('  %s: %s %s' % (c['status'], c['name'], json.dumps(c['detail'], default=str)[:300]))
        for o in part.get('oracle_checks', []):
            if o['status'] != PASS:
                out.append('  oracle %s: %s' % (o['status'], o['name']))
    if report['findings']:
        out.append('!!! LITMUS FINDINGS (observed outcomes forbidden by the model): %s' % json.dumps(report['findings']))
    out.append('  test  weak_code  weak_obs/instances  catalogue  interleaved_fraction  non_sc_observed  verdict_source')
    for row in report['tests']['T5V2']['info'].get('litmus_table', []):
        out.append('    %-12s %d  %d/%d  %s  %.5f  %d  %s' % (row['name'], row['weak_code'], row['weak_observed'], row['instances'],
                                                          row['catalogue_weak_verdict'], row['interleaved_fraction'] or 0.0,
                                                          row['non_sc_observed'], row['verdict_source']))
    if report['oracles_not_checked']:
        out.append('  oracles NOT_CHECKED: %s' % '; '.join(report['oracles_not_checked']))
    out.append('  scope: ' + report['scope'])
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description='check a T5v2 results folder or transfer.tar.xz')
    ap.add_argument('results')
    ap.add_argument('--out', default=None)
    ap.add_argument('--oracle-root', default=SUITE_ROOT)
    ap.add_argument('--no-oracles', action='store_true')
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args(argv)
    res = Results(a.results)
    orc = C.Oracles(a.oracle_root, disabled=a.no_oracles)
    report = run_checks(res, orc)
    out = a.out
    if out is None:
        base = a.results if os.path.isdir(a.results) else os.path.dirname(os.path.abspath(a.results))
        out = os.path.join(base, 'check_t5v2_%s.json' % time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
    if os.path.exists(out):
        raise SystemExit('refusing to overwrite %s' % out)
    with open(out, 'w') as f:
        json.dump(report, f, indent=1, sort_keys=True, default=str)
    if not a.quiet:
        print(summarize(report))
        print('report: %s' % out)
    return {'PASS': 0, 'PASS_SUBSET': 0, 'FAIL': 1, 'FINDINGS': 2, 'FAIL+FINDINGS': 1}.get(report['verdict'], 3)


if __name__ == '__main__':
    sys.exit(main())
