#!/usr/bin/env python3
"""selftest_t5v2.py -- show that check_t5v2.py accepts a correct T5v2 run and rejects corrupted ones.

    python3 -I -B selftest_t5v2.py <interp results dir (all 15 tests)> --out receipt.json

Every case below modifies an in-memory copy of the run (nothing on disk is changed) and checks the
checker's verdict.  The input must be an interpreter run (backend interp): these are harness tests,
never conformance evidence.
"""
import argparse
import array
import copy
import json
import lzma
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402
import t5v2_ref as V  # noqa: E402
import check_t5v2 as CK  # noqa: E402
import check_results as C  # noqa: E402


def load_dir(path):
    files = {}
    for dp, dn, fns in os.walk(path):
        for fn in fns:
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, path).replace(os.sep, '/')
            if rel.endswith(('.json', '.xz', '.ptx')) and not rel.startswith(('check_', 'raw/')):
                with open(full, 'rb') as f:
                    files[rel] = f.read()
    return files


class Edit(object):
    def __init__(self, files):
        self.f = {k: v for k, v in files.items()}
        self.rec = json.loads(self.f['tests/T5V2.json'].decode())
        self.idx = json.loads(self.f['pack/index.json'].decode())

    def raw(self, name):
        return bytearray(lzma.decompress(self.f[self.idx['entries'][name]['file']]))

    def put_raw(self, name, data, update_sha=True):
        ent = self.idx['entries'][name]
        self.f[ent['file']] = lzma.compress(bytes(data), format=lzma.FORMAT_XZ)
        if update_sha:
            ent['sha256'] = R.sha256(bytes(data))
            ent['bytes'] = len(data)
            self.rec['raw'][name]['sha256'] = ent['sha256']
            self.rec['raw'][name]['bytes'] = len(data)

    def done(self):
        self.f['tests/T5V2.json'] = json.dumps(self.rec).encode()
        self.f['pack/index.json'] = json.dumps(self.idx).encode()
        return self.f


def inc(d, k, by):
    d[k] = d.get(k, 0) + by
    if d[k] == 0:
        del d[k]


def replace_key(e, tid, L, inst_index, newkey_hex, update_raw=True):
    """change the outcome of one instance (round inst_index // N) of launch L consistently everywhere"""
    t = e.rec['tests'][str(tid)]
    lrec = t['launches'][L]
    N = lrec['N']
    name = 't5v2_%02d_keys_L%d' % (tid, L)
    kb = e.raw(name)
    old = bytes(kb[inst_index * 8:inst_index * 8 + 6]).hex()
    newb = bytes.fromhex(newkey_hex)
    if update_raw:
        kb[inst_index * 8:inst_index * 8 + 6] = newb
        e.put_raw(name, kb)
    k = inst_index // N
    for h in (lrec['hist'], lrec['hist_by_delay_class'][k & 3], t['hist']):
        inc(h, old, -1)
        inc(h, newkey_hex, 1)
    nr = t['roles']
    tname = 't5v2_%02d_tim_L%d' % (tid, L)
    prof = V.profile(e.rec['profile'])
    Kt = min(prof['timing_rounds'], prof['rounds'])
    if update_raw and tname in e.idx['entries'] and k < Kt:
        kq = array.array('Q')
        kq.frombytes(bytes(kb))
        tb = lzma.decompress(e.f[e.idx['entries'][tname]['file']])
        lrec['timing'] = V.timing_summary(R.bytes_u32(tb), kq, N, nr, Kt)
    return old


def verdict(files, oracles=True):
    res = CK.Results.from_files(files)
    orc = C.Oracles(CK.SUITE_ROOT, disabled=not oracles)
    rep = CK.run_checks(res, orc)
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run_dir')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit('refusing to overwrite ' + a.out)
    base = load_dir(a.run_dir)
    meta = json.loads(base['run_meta.json'].decode())
    assert meta['backend'] == 'interp', 'selftest input must be an interpreter run'
    assert sorted(meta['test_ids']) == list(range(1, 16)), 'selftest needs all 15 tests'
    cases = []

    def case(name, files, expect, oracles=True, extra=None):
        t0 = time.time()
        rep = verdict(files, oracles)
        ok = rep['verdict'] == expect and (extra is None or extra(rep))
        cases.append({'case': name, 'expected': expect, 'got': rep['verdict'], 'ok': ok,
                      'findings': rep['findings'], 'seconds': round(time.time() - t0, 2),
                      'not_pass': [(c['name'][:90], c['status']) for c in rep['tests']['T5V2']['checks'] +
                                   rep['provenance']['checks'] if c['status'] != 'PASS'][:6]})
        print('%-4s %-62s expected %-30s got %s' % ('OK' if ok else 'BAD', name, expect, rep['verdict']), flush=True)
        return rep

    rep0 = case('A0 unmodified interpreter run', base, 'PASS',
                extra=lambda r: any('NOT conformance evidence' in str(c['detail']) for c in r['provenance']['checks']))
    tbl = {row['id']: row for row in rep0['tests']['T5V2']['info']['litmus_table']}
    # forbidden outcome of MP+F.sc (id 4): r0=1 (saw y), r1=0 (missed x) -> code 1, forbidden by m6
    forb = '0100ffff0101'
    e = Edit(base)
    replace_key(e, 4, 0, 5, forb)
    fx = e.done()
    case('B1 forbidden MP+F.sc outcome injected consistently (raw, histograms, timing)', fx, 'FINDINGS',
         extra=lambda r: r['findings'] and r['findings'][0]['test'] == 'MP+F.sc')
    case('B2 same, oracles disabled: catalogue fallback still reports it', fx, 'FINDINGS', oracles=False,
         extra=lambda r: r['findings'] and r['findings'][0]['by'] == 'catalogue')
    e = Edit(base)
    replace_key(e, 4, 0, 5, forb, update_raw=False)
    case('B3 forbidden outcome only in histograms (raw keys disagree)', e.done(), 'FAIL+FINDINGS')
    e = Edit(base)
    replace_key(e, 1, 0, 7, '0100ffff0101')
    case('B4 allowed weak MP outcome injected: no finding, counted as non-SC', e.done(), 'PASS',
         extra=lambda r: [x for x in r['tests']['T5V2']['info']['litmus_table'] if x['id'] == 1][0]['non_sc_observed'] == 1)
    e = Edit(base)
    inc(e.rec['tests']['5']['hist'], next(iter(e.rec['tests']['5']['hist'])), 1)
    case('C1 test histogram != sum of launch histograms', e.done(), 'FAIL')
    e = Edit(base)
    lr = e.rec['tests']['5']['launches'][3]
    k0 = next(iter(lr['hist']))
    inc(lr['hist'], k0, -1)
    for h in lr['hist_by_delay_class']:
        if k0 in h:
            inc(h, k0, -1)
            break
    inc(e.rec['tests']['5']['hist'], k0, -1)
    case('C2 one instance removed from a launch (not K x N)', e.done(), 'FAIL')
    e = Edit(base)
    name = 't5v2_08_keys_L0'
    kb = e.raw(name)
    kb[0] ^= 1
    e.put_raw(name, kb, update_sha=False)
    case('D1 raw keys byte flipped, sha256 not updated', e.done(), 'INCOMPLETE_OR_INTEGRITY_ERROR')
    f = dict(base)
    ent = json.loads(f['pack/index.json'].decode())['entries']['t5v2_09_tim_L1']
    del f[ent['file']]
    case('D2 transferred raw timing file missing from the archive', f, 'INCOMPLETE_OR_INTEGRITY_ERROR')
    e = Edit(base)
    c = e.rec['tests']['11']['launches'][2]['cfg']
    c['placement'] = 'intra' if c['placement'] == 'xcta' else 'xcta'
    case('E1 recorded launch configuration does not regenerate', e.done(), 'FAIL')
    e = Edit(base)
    e.rec['tests']['13']['launches'][1]['assign_sha256'] = '0' * 64
    case('E2 recorded placement sha256 does not regenerate', e.done(), 'FAIL')
    e = Edit(base)
    e.rec['tests']['14']['launches'][0]['stat'][2] -= 32
    case('F1 one testing warp did not finish', e.done(), 'FAIL')
    e = Edit(base)
    e.rec['tests']['2']['launches'][0]['stat'][0] = 5
    case('F2 go-word poll timeouts: WARN only', e.done(), 'PASS',
         extra=lambda r: any('timeouts' in w for w in r['warnings']))
    e = Edit(base)
    replace_key(e, 1, 1, 3, '0700ffff0101')
    case('G1 invalid register value (7) in an MP instance', e.done(), 'FAIL')
    e = Edit(base)
    e.rec['status'] = 'error'
    case('H1 worker did not complete', e.done(), 'INCOMPLETE_OR_INTEGRITY_ERROR')
    case('H2 oracles disabled on the unmodified run: PASS, m6 NOT_CHECKED reported', base, 'PASS', oracles=False,
         extra=lambda r: bool(r['oracles_not_checked']))
    out = {'schema': V.SCHEMA + '.selftest', 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'input': os.path.abspath(a.run_dir), 'run_id': meta['run_id'], 'cases': cases,
           'all_ok': all(c['ok'] for c in cases),
           'baseline_interleaved_fraction': {str(k): v['interleaved_fraction'] for k, v in sorted(tbl.items())}}
    with open(a.out, 'w') as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print('all_ok', out['all_ok'], '->', a.out)
    return 0 if out['all_ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
