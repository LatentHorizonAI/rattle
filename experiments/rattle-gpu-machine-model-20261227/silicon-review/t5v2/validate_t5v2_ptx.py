#!/usr/bin/env python3
"""validate_t5v2_ptx.py -- offline ptxas -arch=sm_75 validation of the T5v2 module (no GPU).

    python3 -I -B validate_t5v2_ptx.py --out-dir receipts/ptxas_<UTC>

Assembles the exact PTX that run_t5v2.py JIT-compiles, disassembles it and checks per kernel:
registers <= 64 (4 CTAs x 256 threads co-resident per SM), no spills / stack, no CTA barrier in
any kernel (no BAR instruction at all), litmus accesses are .STRONG.GPU, fence.sc -> MEMBAR.SC.GPU,
acquire -> CCTL.IVALL, release / fence.acq_rel -> MEMBAR.ALL.GPU, the %globaltimer and %clock reads
are present, and records the ordered memory operations of every role for review.  review host's ptxas is
triton's CUDA 12.8 build; the driver JIT on the GPU host may emit different SASS.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402
import t5v2_kernels as KV  # noqa: E402

TB = '/usr/local/lib/python3.12/dist-packages/triton/backends/nvidia/bin'


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    return p.returncode, p.stdout.decode(errors='replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--ptxas', default=os.path.join(TB, 'ptxas'))
    ap.add_argument('--cuobjdump', default=os.path.join(TB, 'cuobjdump'))
    a = ap.parse_args()
    os.makedirs(a.out_dir)          # a new folder every time (fails if it exists)
    text = KV.module_text(os.path.join(HERE, 'litmus_catalogue.json'))
    ptx = os.path.join(a.out_dir, 'T5V2.ptx')
    with open(ptx, 'w') as f:
        f.write(text)
    cub = os.path.join(a.out_dir, 'T5V2.sm75.cubin')
    rc, log = run([a.ptxas, '-arch=sm_75', '-O3', '-v', ptx, '-o', cub])
    rep = {'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'ptx_sha256': R.sha256(text.encode()),
           'ptx_bytes': len(text), 'ptxas': a.ptxas, 'ptxas_rc': rc, 'ptxas_log_tail': log[-3000:], 'kernels': {},
           'checks': []}
    _, ver = run([a.ptxas, '--version'])
    rep['ptxas_version'] = ver.strip().splitlines()[-2:]
    last = None
    for ln in log.splitlines():
        m = re.search(r"Compiling entry function '(\w+)'", ln)
        if m:
            last = m.group(1)
            rep['kernels'].setdefault(last, {})
        m = re.search(r'(\d+) bytes stack frame, (\d+) bytes spill stores, (\d+) bytes spill loads', ln)
        if m and last:
            rep['kernels'][last].update(stack=int(m.group(1)), spill_st=int(m.group(2)), spill_ld=int(m.group(3)))
        m = re.search(r'Used (\d+) registers, used (\d+) barriers', ln)
        if m and last:
            rep['kernels'][last].update(registers=int(m.group(1)), barriers=int(m.group(2)))
    sass = ''
    if rc == 0:
        rc2, sass = run([a.cuobjdump, '-sass', cub])
        with open(os.path.join(a.out_dir, 'T5V2.sass.txt'), 'w') as f:
            f.write(sass)
    cur = None
    for line in sass.splitlines():
        m = re.match(r'\s+Function : (\S+)', line)
        if m:
            cur = m.group(1)
            rep['kernels'].setdefault(cur, {})['sass_ops'] = []
            continue
        m = re.search(r'/\*[0-9a-f]{4}\*/\s+(.*?)\s*;', line)
        if cur and m and re.search(r'\b(LDG|STG|ATOMG|ATOM|RED|MEMBAR|CCTL|ERRBAR|BAR|WARPSYNC|VOTE|SHFL|NANOSLEEP|'
                                   r'S2R|S2UR|CS2R|BSSY|BSYNC|YIELD|EXIT)\b', m.group(1)):
            rep['kernels'][cur]['sass_ops'].append(re.sub(r'\s+', ' ', m.group(1)))
    tests, _ = R.litmus_load(os.path.join(HERE, 'litmus_catalogue.json'))
    rep['checks'].append({'name': 'module assembles for sm_75 with ptxas -O3', 'ok': rc == 0})
    ks = rep['kernels']
    rep['checks'].append({'name': 'every kernel: <= 64 registers, no spills, no stack frame, 0 barriers',
                          'ok': rc == 0 and len(ks) == 16 and all(k.get('registers', 99) <= 64 and k.get('spill_st', 1) == 0 and
                                                                  k.get('spill_ld', 1) == 0 and k.get('stack', 1) == 0 and
                                                                  k.get('barriers', 1) == 0 for k in ks.values()),
                          'detail': {n: [k.get('registers'), k.get('spill_st'), k.get('stack'), k.get('barriers')]
                                     for n, k in sorted(ks.items())}})
    for t in tests:
        n = 't5v2_lit%02d' % t['id']
        ops = ks.get(n, {}).get('sass_ops', [])
        flat = ' | '.join(ops)
        allops = [op for th in t['threads'] for op in th]
        need = ['STRONG.GPU', 'SR_GLOBALTIMERLO', 'SR_CLOCKLO']
        if any(op[0] == 'fence' and op[1] == 'sc' for op in allops):
            need.append('MEMBAR.SC.GPU')
        if any(op[0] == 'ld' and op[1] == 'acq' for op in allops):
            need.append('CCTL.IVALL')
        if any(op[0] == 'st' and op[1] == 'rel' for op in allops) or any(op[0] == 'fence' and op[1] == 'ar' for op in allops):
            need.append('MEMBAR.ALL.GPU')
        miss = [x for x in need if x not in flat]
        bars = [o for o in ops if re.match(r'(BAR|WARPSYNC)\b', o)]
        # ordered litmus accesses: STRONG.GPU loads/stores with offset 0 or 0x80 on the instance base, plus fences
        lit = [o for o in ops if re.search(r'(LDG|STG)\.E\.STRONG\.GPU R?\d*,? ?\[R\d+(\+0x80)?\]', o) or
               o.startswith(('MEMBAR', 'CCTL'))]
        rep['checks'].append({'name': 'litmus %s: SASS contains %s; no BAR/WARPSYNC' % (t['name'], need),
                              'ok': not miss and not bars, 'missing': miss, 'barriers': bars})
        rep['kernels'][n]['litmus_and_fence_ops_in_order'] = lit
    g = ' | '.join(ks.get('t5v2_gather', {}).get('sass_ops', []))
    rep['checks'].append({'name': 'gather: STRONG.GPU loads of x and y', 'ok': 'LDG.E.STRONG.GPU' in g})
    rep['ok'] = all(c['ok'] for c in rep['checks'])
    with open(os.path.join(a.out_dir, 'ptxas_receipt.json'), 'w') as f:
        json.dump(rep, f, indent=1, sort_keys=True)
    for c in rep['checks']:
        print('%-4s %s %s' % ('OK' if c['ok'] else 'BAD', c['name'], c.get('missing') or ''))
    print('receipt: %s ok=%s ptx_sha256=%s' % (os.path.join(a.out_dir, 'ptxas_receipt.json'), rep['ok'], rep['ptx_sha256']))
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
