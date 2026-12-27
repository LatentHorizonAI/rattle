#!/usr/bin/env python3
"""make_recheck_receipt.py -- receipt for the v2 re-check of run 1 (and the inputs it relies on).
    python3 -I -B v2_tools/make_recheck_receipt.py receipts/v2/recheck_run1_<UTC>.json
"""
import collections
import hashlib
import json
import os
import sys
import time

S = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SUITE = os.path.dirname(S)
RUN1 = '20261227T022848Z_cuda_a36477304b98_9f6d86'
RUN2 = '20261227T033917Z_t5v2_cuda_a36477304b98_736d23'


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def rows(rep):
    out = {}
    for t, v in rep['tests'].items():
        for c in v['checks']:
            out[(t, 'check', c['name'])] = c['status']
        for c in v['oracle_checks']:
            out[(t, 'oracle', c['name'])] = c['status']
    for c in rep['provenance']['checks']:
        out[('provenance', 'check', c['name'])] = c['status']
    return out


def main():
    out = sys.argv[1]
    if os.path.exists(out):
        raise SystemExit('refusing to overwrite ' + out)
    p = lambda *a: os.path.join(S, *a)   # noqa: E731
    r1 = json.load(open(p('results', RUN1 + '.check_report.json')))
    r2 = json.load(open(p('results', RUN1 + '.check_report_v2.json')))
    a, b = rows(r1), rows(r2)
    new = [k for k in b if k not in a]
    st = json.load(open(p('receipts', 'v2', 'selftest_20261227T041116Z.json')))
    t5 = os.path.join(SUITE, 'silicon-review', 't5v2')
    rep2 = json.load(open(os.path.join(t5, 'results', RUN2 + '.check_report.json')))
    rec = {
        'schema': 'cc-gpu-machine-model.silicon.v2.recheck_receipt', 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'by': 'cc-opus55-gpu-mm-fs',
        'checker': {'v1': {'file': 'check_results_v1.py', 'sha256': sha(p('check_results_v1.py')),
                           'note': 'byte-identical copy of the checker that produced run 1 report v1 (== run_meta scripts sha)'},
                    'v2': {'file': 'check_results.py', 'sha256': sha(p('check_results.py')), 'version': r2.get('checker', {}).get('version'),
                           'derived_by': 'v2_tools/patch_check_results.py', 'patch_sha256': sha(p('v2_tools', 'patch_check_results.py'))}},
        'selftest': {'v1': {'file': 'selftest_v1.py', 'sha256': sha(p('selftest_v1.py'))},
                     'v2': {'file': 'selftest.py', 'sha256': sha(p('selftest.py')), 'derived_by': 'v2_tools/patch_selftest.py'},
                     'receipt': 'receipts/v2/selftest_20261227T041116Z.json',
                     'receipt_sha256': sha(p('receipts', 'v2', 'selftest_20261227T041116Z.json')),
                     'ok': st['ok'], 'cases': len(st['cases']), 'not_ok': sum(1 for c in st['cases'] if not c['ok']),
                     'total_seconds': st['total_seconds'], 'checker_sha256_used': st['files_sha256']['check_results.py']},
        'run1': {'run_id': RUN1, 'transfer': 'results/%s.transfer.tar.xz' % RUN1,
                 'transfer_sha256': sha(p('results', RUN1 + '.transfer.tar.xz')),
                 'report_v1': {'file': 'results/%s.check_report.json' % RUN1, 'sha256': sha(p('results', RUN1 + '.check_report.json')),
                               'verdict': r1['verdict'], 'checked_utc': r1['checked_utc']},
                 'report_v2': {'file': 'results/%s.check_report_v2.json' % RUN1,
                               'sha256': sha(p('results', RUN1 + '.check_report_v2.json')),
                               'stdout': 'results/check_stdout_v2.txt', 'stdout_sha256': sha(p('results', 'check_stdout_v2.txt')),
                               'verdict': r2['verdict'], 'checked_utc': r2['checked_utc'], 'warnings': r2['warnings'],
                               'oracles_not_checked': r2['oracles_not_checked'],
                               'oracle_binding': r2['provenance']['info'].get('oracle_binding'),
                               'checker_superseded': r2['provenance']['info'].get('checker_superseded')},
                 'rows_v1': len(a), 'rows_v2': len(b),
                 'v1_rows_missing_in_v2': [list(k) for k in a if k not in b],
                 'v1_rows_with_changed_status': [list(k) + [a[k], b[k]] for k in a if k in b and a[k] != b[k]],
                 'new_rows_by_test_and_status': {'%s %s' % k: v for k, v in sorted(collections.Counter((x[0], b[x]) for x in new).items())},
                 'new_rows': [list(k) + [b[k]] for k in new]},
        'oracles': {k: {'sha256': v.get('sha256'), 'library_sha256': (v.get('binding') or {}).get('library_sha256'),
                        'bound': (v.get('binding') or {}).get('bound'), 'missing_required_symbols': v.get('missing_required_symbols'),
                        'optional_symbols': v.get('optional_symbols')} for k, v in r2['oracles'].items()},
        'run2_unaffected': {'run_id': RUN2, 'transfer_sha256': sha(os.path.join(t5, 'results', RUN2 + '.transfer.tar.xz')),
                            'report': 'silicon-review/t5v2/results/%s.check_report.json' % RUN2,
                            'report_sha256': sha(os.path.join(t5, 'results', RUN2 + '.check_report.json')),
                            'verdict': rep2['verdict'],
                            't5v2_check_results_copy_sha256': sha(os.path.join(t5, 'check_results.py')),
                            'note': 'check_t5v2.py imports its own byte-identical copy of check_results v1; this update does not change it'},
        'scope': 'One device, one driver, sampled executions: conformance evidence for the model, never a proof.'}
    with open(out, 'w') as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    print(json.dumps({k: rec['run1'][k] for k in ('rows_v1', 'rows_v2', 'v1_rows_missing_in_v2', 'v1_rows_with_changed_status',
                                                   'new_rows_by_test_and_status')}))
    print('v1 verdict', r1['verdict'], 'v2 verdict', r2['verdict'], 'report_v2 sha', rec['run1']['report_v2']['sha256'])
    print('wrote', out, sha(out))


if __name__ == '__main__':
    main()
