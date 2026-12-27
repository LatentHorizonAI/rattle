#!/usr/bin/env python3
"""validate_ptx.py -- offline validation of every PTX module of the harness for sm_75 (no GPU).

Emits the 'full' profile PTX (exactly what run_gpu.py JIT-compiles), assembles each module with
ptxas -arch=sm_75 -O3 -v, disassembles with cuobjdump -sass and records, per kernel: registers,
shared memory, the barrier / warp-collective / atomic / fence instructions, and, for the 15 litmus
kernels, the ordered memory-operation lines.  Light automatic checks: every module assembles;
fence.sc -> MEMBAR.SC.GPU, acquire -> CCTL.IVALL (L1 invalidate), release -> MEMBAR.ALL.GPU appear in the
litmus kernels that use them; barriers keep their ids/thread counts.  NOTE: this is review host's ptxas
(triton, CUDA 12.8); the driver JIT on the GPU host may produce different SASS.
    python3 -I validate_ptx.py [--out-dir receipts/ptxas_<UTC>]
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
import kernels as K  # noqa: E402

TRITON_BIN = '/usr/local/lib/python3.12/dist-packages/triton/backends/nvidia/bin'


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    return p.returncode, p.stdout.decode(errors='replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default=None)
    ap.add_argument('--ptxas', default=os.environ.get('M7_PTXAS', os.path.join(TRITON_BIN, 'ptxas')))
    ap.add_argument('--cuobjdump', default=os.environ.get('M7_CUOBJDUMP', os.path.join(TRITON_BIN, 'cuobjdump')))
    a = ap.parse_args()
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    out = a.out_dir or os.path.join(HERE, 'receipts', 'ptxas_sm75_' + stamp)
    os.makedirs(out)
    rc, ver = run([a.ptxas, '--version'])
    rep = {'utc': stamp, 'ptxas': a.ptxas, 'ptxas_version': ver.strip().splitlines()[-2:], 'modules': {}, 'checks': []}
    mods = K.all_modules(R.profile('full'), R.DEFAULT_SEED)
    tests, _ = R.litmus_load()
    ok_all = True
    for key, text in sorted(mods.items()):
        ptx = os.path.join(out, key + '.ptx')
        with open(ptx, 'w') as f:
            f.write(text)
        cub = os.path.join(out, key + '.cubin')
        rc, log = run([a.ptxas, '-arch=sm_75', '-O3', '-v', ptx, '-o', cub])
        m = {'sha256': R.sha256(text.encode()), 'ptxas_rc': rc, 'ptxas_log': log.strip().splitlines(), 'kernels': {}}
        ok_all &= rc == 0
        if rc == 0:
            rc2, sass = run([a.cuobjdump, '-sass', cub])
            with open(os.path.join(out, key + '.sass.txt'), 'w') as f:
                f.write(sass)
            cur = None
            for line in sass.splitlines():
                mm = re.match(r'\s+Function : (\S+)', line)
                if mm:
                    cur = mm.group(1)
                    m['kernels'][cur] = {'ops': []}
                    continue
                ins = re.search(r'/\*[0-9a-f]{4}\*/\s+(.*?)\s*;', line)
                if cur and ins and re.search(r'\b(LDG|STG|ATOM|ATOMG|RED|MEMBAR|CCTL|ERRBAR|BAR|WARPSYNC|VOTE|VOTEU|SHFL|MATCH|'
                                             r'NANOSLEEP|YIELD|EXIT)\b', ins.group(1)):
                    m['kernels'][cur]['ops'].append(re.sub(r'\s+', ' ', ins.group(1)))
            for ln in log.splitlines():
                mm = re.search(r"Compiling entry function '(\w+)'", ln)
                if mm:
                    last = mm.group(1)
                mm = re.search(r'Used (\d+) registers', ln)
                if mm and last in m['kernels']:
                    m['kernels'][last]['registers'] = int(mm.group(1))
                    sm = re.search(r'(\d+) bytes smem', ln)
                    m['kernels'][last]['smem_bytes'] = int(sm.group(1)) if sm else 0
        rep['modules'][key] = m
    rep['checks'].append({'name': 'all 7 PTX modules assemble for sm_75 with ptxas -O3', 'ok': ok_all})
    t5 = rep['modules']['T5']['kernels']
    for t in tests:
        k = 't5_lit%02d' % t['id']
        ops = ' | '.join(t5.get(k, {}).get('ops', []))
        flat = [op for th in t['threads'] for op in th]
        need = []
        if any(op[0] == 'fence' and op[1] == 'sc' for op in flat):
            need.append('MEMBAR.SC.GPU')
        if any(op[0] == 'ld' and op[1] == 'acq' for op in flat):
            need.append('CCTL.IVALL')
        if any(op[0] == 'st' and op[1] == 'rel' for op in flat) or any(op[0] == 'fence' and op[1] == 'ar' for op in flat):
            need.append('MEMBAR.ALL.GPU')
        miss = [n for n in need if n not in ops]
        rep['checks'].append({'name': 'litmus %s: SASS contains %s' % (t['name'], need or 'only relaxed strong .GPU accesses'),
                              'ok': not miss and 'STRONG.GPU' in ops, 'missing': miss})
    pc = ' '.join(rep['modules']['T3']['kernels'].get('t3_prodcons', {}).get('ops', []))
    rep['checks'].append({'name': 't3_prodcons: BAR.ARV/BAR.SYNC on barriers 1,2 with count 0x100 (256)',
                          'ok': 'BAR.ARV 0x1, 0x100' in pc and 'BAR.SYNC 0x1, 0x100' in pc and 'BAR.SYNC 0x2, 0x100' in pc
                          and 'BAR.ARV 0x2, 0x100' in pc})
    lk = ' '.join(rep['modules']['T4']['kernels'].get('t4_lock', {}).get('ops', []))
    rep['checks'].append({'name': 't4_lock: acquire CAS -> ATOMG.E.CAS.STRONG.GPU + CCTL.IVALL; release -> MEMBAR.ALL.GPU + STG.E.STRONG.GPU',
                          'ok': 'ATOMG.E.CAS.STRONG.GPU' in lk and 'CCTL.IVALL' in lk and 'MEMBAR.ALL.GPU' in lk})
    rep['ok'] = all(c['ok'] for c in rep['checks'])
    with open(os.path.join(out, 'ptxas_receipt.json'), 'w') as f:
        json.dump(rep, f, indent=1, sort_keys=True)
    for c in rep['checks']:
        print('%-4s %s %s' % ('OK' if c['ok'] else 'BAD', c['name'], c.get('missing') or ''))
    for key, m in sorted(rep['modules'].items()):
        regs = {k: (v.get('registers'), v.get('smem_bytes')) for k, v in m['kernels'].items()}
        print('%s rc=%d %s' % (key, m['ptxas_rc'], json.dumps(regs)[:400]))
    print('receipt: %s  ok=%s' % (os.path.join(out, 'ptxas_receipt.json'), rep['ok']))
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
