#!/usr/bin/env python3
"""patch_check_results.py -- derive check_results.py v2 from check_results_v1.py by exact, unique string
replacements (each asserted to occur exactly once), so that every other byte is unchanged.

    python3 -I -B v2_tools/patch_check_results.py check_results_v1.py check_results.py
"""
import hashlib
import sys

EDITS = []


def edit(old, new):
    EDITS.append((old, new))


# ---------------------------------------------------------------- 1. docstring
edit('''FINDING.  Exit status: 0 PASS, 1 FAIL, 2 FINDINGS, 3 incomplete / integrity problem.
"""''', '''FINDING.  Exit status: 0 PASS, 1 FAIL, 2 FINDINGS, 3 incomplete / integrity problem.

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
"""''')

# ---------------------------------------------------------------- 2. optional symbols, version
edit('''CT = {'u32': ctypes.c_uint32, 'u64': ctypes.c_uint64}
''', '''OPTIONAL_SYMBOLS = {      # compared when the oracle exports them; their absence is reported, never an error
    'm5_atomics': {'gpu_mm_atomics_max_s32': ('u32', ['u32', 'u32']),
                   'gpu_mm_atomics_min_s32': ('u32', ['u32', 'u32'])}}
CHECKER_VERSION = 'm7-check-2'
CT = {'u32': ctypes.c_uint32, 'u64': ctypes.c_uint64}
''')

# ---------------------------------------------------------------- 3. oracle loading: binding + optional symbols
edit('''                br = os.path.join(os.path.dirname(path), 'build_receipt.json')
                if os.path.exists(br):
                    with open(br) as f:
                        b = json.load(f)
                    st['build_receipt'] = {k: b.get(k) for k in ('crate', 'status', 'upto', 'compiler_sha256')}
                lib = ctypes.CDLL(path)
                st['loaded'] = True
            except Exception as e:
                st['reason'] = 'load failed: %r' % (e,)
                continue
            for sym, (res, args) in syms.items():
                try:
                    f = getattr(lib, sym)
                    f.restype = CT[res]
                    f.argtypes = [CT[x] for x in args]
                    self.fns[sym] = f
                    st['symbols'][sym] = 'present'
                except AttributeError:
                    st['symbols'][sym] = 'missing'
''', '''                br = os.path.join(os.path.dirname(path), 'build_receipt.json')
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
''')

# ---------------------------------------------------------------- 4. helpers for unavailable oracle functions
edit('''    def get(self, sym):
        return self.fns.get(sym)


''', '''    def get(self, sym):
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


''')

# ---------------------------------------------------------------- 5. T1
edit('''        tr.ocheck('m2 gpu_mm_warp_shfl_src vs observed and vs reference', NOT_CHECKED, orc.why('m2_warp', 'gpu_mm_warp_shfl_src'))
''', '''        tr.ocheck('m2 gpu_mm_warp_shfl_src vs observed and vs reference', _missing_status(orc, 'm2_warp', ['gpu_mm_warp_shfl_src']),
                  _missing_detail(orc, 'm2_warp', ['gpu_mm_warp_shfl_src']))
''')

# ---------------------------------------------------------------- 6. T2
edit('''        tr.ocheck('m2 gpu_mm_warp_ballot vs observed and vs reference', NOT_CHECKED, orc.why('m2_warp', 'gpu_mm_warp_ballot'))
''', '''        tr.ocheck('m2 gpu_mm_warp_ballot vs observed and vs reference', _missing_status(orc, 'm2_warp', ['gpu_mm_warp_ballot']),
                  _missing_detail(orc, 'm2_warp', ['gpu_mm_warp_ballot']))
''')

# ---------------------------------------------------------------- 7. T4: .s32 oracle fold, CAS bookkeeping
edit('''        orc_rows.append(('m5 gpu_mm_atomics_max/min (u32) fold == reference', [a, b] == ref_mm[:2]))
    W = p['cas_words']
''', '''        orc_rows.append(('m5 gpu_mm_atomics_max/min (u32) fold == reference', [a, b] == ref_mm[:2]))
    f_smax, f_smin = orc.get('gpu_mm_atomics_max_s32'), orc.get('gpu_mm_atomics_min_s32')
    if f_smax is not None and f_smin is not None:
        a, b = mm_init[2], mm_init[3]
        for v in p['mm_v']:
            a, b = f_smax(a, v), f_smin(b, v)
        orc_rows.append(('m5 gpu_mm_atomics_max_s32/min_s32 (.s32) fold == reference', [a, b] == ref_mm[2:]))
    W = p['cas_words']
    cas = {'launches': 0, 'words': 0, 'oracle_calls': 0, 'words_disagreeing': 0, 'first': None}
''')

edit('''                if f_cas is not None and (f_cas(0, 0, winners[0] + 1) != cf[k] or f_cas(cf[k], 0, 12345) != cf[k]):
                    orc_rows.append(('m5 gpu_mm_atomics_cas reproduces word %d' % k, False))
''', '''                if f_cas is not None:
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
''')

edit('''    if not orc_rows and f_cas is None:
        tr.ocheck('m5 gpu_mm_atomics_* (add/max/min/cas)', NOT_CHECKED, orc.why('m5_atomics', 'gpu_mm_atomics_add'))
    for nm, ok in orc_rows:
        tr.ocheck(nm, PASS if ok else FAIL)
''', '''    m5_req = ['gpu_mm_atomics_add', 'gpu_mm_atomics_max', 'gpu_mm_atomics_min', 'gpu_mm_atomics_cas']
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
        tr.ocheck('m5 gpu_mm_atomics_cas: every contender\\'s CAS folded through the oracle (winner first, from 0) '
                  'reproduces each word\\'s final value and every returned old value (%d words in %d launches)'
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
''')

# ---------------------------------------------------------------- 8. T5: m6 missing, hist == sum(per_launch), soft-barrier WARN
edit('''        tr.ocheck('m6 gpu_mm_memmodel_allowed', NOT_CHECKED, orc.why('m6_memmodel', 'gpu_mm_memmodel_allowed'))
    table = []
''', '''        tr.ocheck('m6 gpu_mm_memmodel_allowed', _missing_status(orc, 'm6_memmodel', ['gpu_mm_memmodel_allowed']),
                  _missing_detail(orc, 'm6_memmodel', ['gpu_mm_memmodel_allowed']))
    table = []
''')

edit('''                 tot == L * N and len(r['per_launch']) == L and all(sum(h.values()) == N for h in r['per_launch']))
        roles = len(t['threads'])
''', '''                 tot == L * N and len(r['per_launch']) == L and all(sum(h.values()) == N for h in r['per_launch']))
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
''')

edit('''        spin_to = sum(s[0] for s in r['stats'])
        tr.info.setdefault('soft_barrier_timeouts', {})[t['name']] = spin_to
''', '''        spin_to = sum(s[0] for s in r['stats'])
        tr.info.setdefault('soft_barrier_timeouts', {})[t['name']] = spin_to
        tr.check('T5 %s: no soft-barrier timeouts (every testing thread saw all %d roles of its instance arrive within '
                 '%s polls)' % (t['name'], roles, r.get('spin_max', res.prof.get('t5_spin_max'))), spin_to == 0,
                 {'timeouts': spin_to, 'launches_with_timeouts': sum(1 for s in r['stats'] if s[0]),
                  'note': 'a timed-out thread runs its role anyway; its instance is valid but was not lined up'},
                 status=None if spin_to == 0 else WARN)
''')

# ---------------------------------------------------------------- 9. T7
edit('''            if f_lin is not None:
                o_n += 1
''', '''            if f_lin is not None and f_lane is not None and f_warp is not None:
                o_n += 1
''')
edit('''        tr.ocheck('m1 gpu_mm_grid_thread_linear/lane/warp', NOT_CHECKED, orc.why('m1_grid', 'gpu_mm_grid_thread_linear'))
''', '''        m1s = ['gpu_mm_grid_thread_linear', 'gpu_mm_grid_lane', 'gpu_mm_grid_warp']
        tr.ocheck('m1 gpu_mm_grid_thread_linear/lane/warp', _missing_status(orc, 'm1_grid', m1s),
                  _missing_detail(orc, 'm1_grid', [s for s in m1s if orc.get(s) is None] or m1s))
''')

# ---------------------------------------------------------------- 10. provenance: superseded checker
edit('''Oracles.why = _why


''', '''Oracles.why = _why


def _preserved_checker(name, sha):
    """The checker is not executed on the GPU host (run_gpu.py does not import it).  If it was revised on geth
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


''')

edit('''        if sha != cur:
            local[n] = {'run': sha, 'geth': cur}
    tr.check('harness scripts on geth == scripts that ran (sha256)', not local, local,
             status=None if not local else WARN)
''', '''        if sha != cur:
            pv = _preserved_checker(n, sha)
            if pv:
                superseded[n] = {'run': sha, 'geth_now': cur, 'run_copy_preserved_as': pv}
                continue
            local[n] = {'run': sha, 'geth': cur}
    tr.check('harness scripts on geth == scripts that ran (sha256)', not local,
             local if not superseded else {'differences': local, 'superseded_checker': superseded},
             status=None if not local else WARN)
    if superseded:
        tr.info['checker_superseded'] = superseded
''')
edit('''    local = {}
    absent = []
    for n, sha in res.meta.get('scripts', {}).items():
''', '''    local = {}
    superseded = {}
    absent = []
    for n, sha in res.meta.get('scripts', {}).items():
''')

# ---------------------------------------------------------------- 11. run_checks: binding rows, checker identity
edit('''    prov = TR('provenance')
    check_provenance(res, prov)
    report['provenance'] = prov.as_dict()
''', '''    prov = TR('provenance')
    check_provenance(res, prov)
    check_oracle_binding(orc, prov)
    report['provenance'] = prov.as_dict()
''')
edit('''    report['check_seconds'] = round(time.time() - t0, 2)
    return report
''', '''    report['check_seconds'] = round(time.time() - t0, 2)
    with open(os.path.abspath(__file__), 'rb') as f:
        report['checker'] = {'version': CHECKER_VERSION, 'file': os.path.basename(__file__), 'sha256': R.sha256(f.read())}
    return report
''')

# ---------------------------------------------------------------- 12. summary line for the oracle binding
edit('''    if report['oracles_not_checked']:
        out.append('  oracles NOT_CHECKED: %s' % '; '.join(report['oracles_not_checked']))
    out.append('  scope: ' + report['scope'])
''', '''    ob = report['provenance']['info'].get('oracle_binding')
    if ob:
        out.append('  oracle binding (.so sha256 == build-receipt library_sha256, required symbols): %s'
                   % ', '.join('%s %s' % kv for kv in sorted(ob.items())))
    if report['oracles_not_checked']:
        out.append('  oracles NOT_CHECKED: %s' % '; '.join(report['oracles_not_checked']))
    out.append('  scope: ' + report['scope'])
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
