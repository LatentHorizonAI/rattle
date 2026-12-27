#!/usr/bin/env python3
"""trial_stage_c_v2.py -- dry run of selftest.stage_c_v2 against an existing synthetic transfer (no receipts)."""
import json
import os
import sys
import time
HERE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, HERE)
import selftest as S  # noqa: E402
import check_results as C  # noqa: E402
t0 = time.time()
tar = os.path.join(HERE, 'selftest_runs/20261227T021903Z/20261227T021944Z_synthetic_selftest/transfer.tar.xz')
root = os.path.join(HERE, 'v2_tools', 'trial_stage_c_v2')
orc = C.Oracles(S.ROOT)
base_res = C.Results(tar)
base = C.run_checks(base_res, orc, S.CAT)
print('base verdict', base['verdict'], base['warnings'], round(time.time() - t0, 1), flush=True)
log = S.Log()
for cid, desc, test, fn, want_verdict, want_status, want_check in S.corruption_cases()[-3:]:
    m = S.Mut(base_res.files)
    fn(m)
    rep = C.run_checks(m.results(), orc, S.CAT, only=[test], prior=base)
    st = rep['tests'][test]['status']
    hits = [c for c in rep['tests'][test]['checks'] + rep['provenance']['checks'] if want_check in c['name'] and c['status'] != 'PASS']
    log.case('C', '%s %s -> %s' % (cid, desc, want_verdict), rep['verdict'] == want_verdict and (want_status is None or st == want_status) and bool(hits),
             {'verdict': rep['verdict'], 'test_status': st, 'flagged': [h['name'][:90] for h in hits][:2]})
S.stage_c_v2(log, root, orc, base_res, base)
print('trial done: %d cases, %d not ok, %.0f s' % (len(log.cases), sum(1 for c in log.cases if not c['ok']), time.time() - t0))
