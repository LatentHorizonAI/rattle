#!/usr/bin/env python3
"""Lead agent's independent receipt audit for the suite (read-only)."""
import hashlib, json, os, re, glob, sys
W = '/mnt/geth-vol1/cc-gpu-machine-model-20261227'
MODS = [('m1-grid','gpu_mm_grid','GpuGrid.antt'),('m2-warp','gpu_mm_warp','GpuWarp.antt'),('m3-simt','gpu_mm_simt','GpuSimt.antt'),
        ('m4-barrier','gpu_mm_barrier','GpuBarrier.antt'),('m5-atomics','gpu_mm_atomics','GpuAtomics.antt'),('m6-memmodel','gpu_mm_memmodel','GpuMemoryModel.antt')]
def sha(p):
    h = hashlib.sha256(); h.update(open(p,'rb').read()); return h.hexdigest()
out = {'modules': {}, 'problems': []}
for d, crate, th in MODS:
    m = {}
    r = json.load(open(f'{W}/{d}/runs/final/build_receipt.json'))
    m['build_status'] = r['status']; m['forbidden'] = len(r['forbidden_token_scan']); m['unproved'] = r.get('unproved_option_used')
    m['axioms_file_present'] = r.get('axioms_file_present')
    so = f'{W}/{d}/runs/final/{crate}_proved.so'
    m['so_sha_matches_receipt'] = sha(so) == r.get('library_sha256')
    m['so_sha256'] = r.get('library_sha256')
    spec_sha = r['specs'].get(th)
    m['theory_sha_matches_build'] = (spec_sha == sha(f'{W}/{d}/{th}'))
    m['theory_sha256'] = sha(f'{W}/{d}/{th}')
    src = list(r['source'].items())[0]
    m['source_sha_matches_build'] = (src[1] == sha(src[0]))
    dk = open(f'{W}/{d}/receipts/dual_kernel.txt', errors='replace').read()
    m['dual_rc0'] = 'ANTT_CORE_DUAL_RC=0' in dk
    mm = re.search(r'(\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes', dk)
    m['decls'] = mm.group(0) if mm else None
    vd = glob.glob(f'{W}/{d}/verify/**/dual_kernel*.txt', recursive=True)
    m['verify_dual_rc0'] = [os.path.relpath(p, W) for p in vd if 'ANTT_CORE_DUAL_RC=0' in open(p, errors='replace').read()]
    vr = f'{W}/{d}/verify/rebuild/build_receipt.json'
    if os.path.exists(vr):
        v = json.load(open(vr)); m['verify_rebuild'] = (v['status'], v.get('library_sha256') == r.get('library_sha256'))
    mu = json.load(open(f'{W}/{d}/receipts/mutants.json'))
    items = mu.get('mutants') if isinstance(mu, dict) else mu
    if isinstance(items, list):
        m['mutants_total'] = len(items)
        m['mutants_rejected'] = sum(1 for x in items if str(x.get('verdict', x.get('status', x.get('result', '')))).upper().startswith('REJECT') or x.get('rejected') is True)
    else:
        m['mutants_raw_keys'] = list(mu.keys())[:10]
    nt = json.load(open(f'{W}/{d}/receipts/native_test.json'))
    m['native'] = {k: nt.get(k) for k in ('total_cases', 'cases', 'mismatches', 'total_mismatches', 'status') if k in nt}
    v2 = glob.glob(f'{W}/{d}/receipts/v2/*')
    m['v2_receipts'] = len(v2)
    m['v2_dual_rc0'] = [os.path.basename(p) for p in v2 if p.endswith('.txt') and 'ANTT_CORE_DUAL_RC=0' in open(p, errors='replace').read()]
    m['v2_dual_files_with_rc_nonzero'] = [os.path.basename(p) for p in v2 if p.endswith('.txt') and re.search(r'ANTT_CORE_DUAL_RC=[1-9]', open(p, errors='replace').read())]
    for f in [os.path.basename(p) for p in v2]:
        pass
    out['modules'][d] = m
    if m['build_status'] != 'passed' or m['forbidden'] or m['unproved'] or not m['so_sha_matches_receipt'] or not m['theory_sha_matches_build'] or not m['dual_rc0']:
        out['problems'].append(d)
s1 = json.load(open(f'{W}/silicon/results/20261227T022848Z_cuda_a36477304b98_9f6d86.check_report.json'))
s1v2 = json.load(open(f'{W}/silicon/results/20261227T022848Z_cuda_a36477304b98_9f6d86.check_report_v2.json'))
s2 = json.load(open(f'{W}/silicon-review/t5v2/results/20261227T033917Z_t5v2_cuda_a36477304b98_736d23.check_report.json'))
out['silicon'] = {'run1': s1.get('verdict'), 'run1_recheck_v2': s1v2.get('verdict'), 'run2_t5v2': s2.get('verdict'),
                  'run1_findings': s1.get('findings'), 'run2_findings': s2.get('findings')}
print(json.dumps(out, indent=1))
