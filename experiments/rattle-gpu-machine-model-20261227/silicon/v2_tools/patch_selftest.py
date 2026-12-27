#!/usr/bin/env python3
"""patch_selftest.py -- derive selftest.py v2 from selftest_v1.py by exact, unique string replacements.
Adds cases for the checks that check_results.py v2 introduced; every v1 case is kept unchanged.

    python3 -I -B v2_tools/patch_selftest.py selftest_v1.py selftest.py
"""
import hashlib
import sys

EDITS = []


def edit(old, new):
    EDITS.append((old, new))


edit('''  D  the CUDA (ctypes) code path of run_gpu.py driven against a C stub libcuda (compiled here with
     gcc) that emulates only the T7 kernel: INFO/smoke and T7 must pass through the real ctypes
     marshalling, and the meaningless T1 output must be rejected.
"""''', '''  D  the CUDA (ctypes) code path of run_gpu.py driven against a C stub libcuda (compiled here with
     gcc) that emulates only the T7 kernel: INFO/smoke and T7 must pass through the real ctypes
     marshalling, and the meaningless T1 output must be rejected.

Version 2 (2026-12-27; version 1 is kept as selftest_v1.py) adds stage-C cases for the checks added in
check_results.py v2: C36 (T5 aggregate histogram != sum of the per-launch histograms with the total kept,
which v1 accepted), C37 (soft-barrier timeouts -> WARN), C38 (a run made with an unknown checker -> WARN),
the new rows on correct data, a wrong m5 CAS oracle (FAIL), a required oracle symbol missing from a loaded
library (ERROR), .s32 max/min oracle exports (compared when present), oracle .so not bound to its build
receipt (ERROR), and a run made with the preserved check_results_v1.py (accepted as superseded).
Run it with --receipt-dir receipts/v2: the receipts of v1 in receipts/ are never touched.
"""''')

edit('''    def c35(m):
        m.meta['modules']['T5']['sha256'] = 'f' * 64
    add('C35', 'PTX provenance: the JIT-compiled PTX differs from this kernels.py', 'T5', c35, 'FAIL', None,
        'PTX regenerated')
    return cs
''', '''    def c35(m):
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
        'WARN only', 'T2', c38, 'PASS', None, 'harness scripts on geth')
    return cs
''')

edit('''    log.case('C', 'a model that forbids an observed outcome (fake m6: MP weak forbidden, contradicting the catalogue) '
             'yields FAIL+FINDINGS', rep['verdict'] == 'FAIL+FINDINGS' and any(f['test'] == 'MP' for f in rep['findings']),
             {'verdict': rep['verdict'], 'findings': rep['findings']})
    return sr.dir
''', '''    log.case('C', 'a model that forbids an observed outcome (fake m6: MP weak forbidden, contradicting the catalogue) '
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
        row = [c for c in rep['provenance']['checks'] if c['name'].startswith('harness scripts on geth')][0]
        log.case('C', 'provenance: a run made with check_results v1 (preserved byte-identical as check_results_v1.py) '
                 'is accepted and recorded as superseded', rep['verdict'] == 'PASS' and row['status'] == 'PASS' and
                 'check_results.py' in rep['provenance']['info'].get('checker_superseded', {}),
                 {'row': row['status'], 'detail': row['detail']})
''')

edit('''               'oracles': orc.status, 'shared_catalogue_sha256': G.file_sha(CAT)}
''', '''               'oracles': orc.status, 'shared_catalogue_sha256': G.file_sha(CAT),
               'checker_version': getattr(C, 'CHECKER_VERSION', None),
               'preserved_v1_sha256': {n: G.file_sha(os.path.join(HERE, n)) for n in ('check_results_v1.py', 'selftest_v1.py')}}
''')


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src) as f:
        s = f.read()
    for i, (old, new) in enumerate(EDITS):
        n = s.count(old)
        if n != 1:
            raise SystemExit('edit %d: expected exactly one occurrence, found %d:\\n%s' % (i, n, old[:200]))
        s = s.replace(old, new)
    with open(dst, 'w') as f:
        f.write(s)
    print('%d edits applied; %s sha256 %s' % (len(EDITS), dst, hashlib.sha256(s.encode()).hexdigest()))


if __name__ == '__main__':
    main()
