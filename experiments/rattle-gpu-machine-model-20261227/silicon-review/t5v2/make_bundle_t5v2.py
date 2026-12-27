#!/usr/bin/env python3
"""make_bundle_t5v2.py -- deterministic bundle t5v2/bundle/t5v2_bundle_<sha12>.tar.gz (MANIFEST.sha256 inside).
Refuses to build unless the reused M7 files are byte-identical to silicon/ and the catalogue to shared/."""
import gzip, hashlib, io, os, sys, tarfile
HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.normpath(os.path.join(HERE, '..', '..'))
FILES = ['run_t5v2.py', 't5v2_ref.py', 't5v2_kernels.py', 'check_t5v2.py', 'silicon_ref.py', 'kernels.py',
         'run_gpu.py', 'check_results.py', 'ptx_interp_v2.py', 'litmus_catalogue.json']
UNCHANGED = {'silicon_ref.py': 'silicon/silicon_ref.py', 'kernels.py': 'silicon/kernels.py', 'run_gpu.py': 'silicon/run_gpu.py',
             'check_results.py': 'silicon/check_results.py', 'litmus_catalogue.json': 'shared/litmus_catalogue.json'}
sha = lambda b: hashlib.sha256(b).hexdigest()
data = {n: open(os.path.join(HERE, n), 'rb').read() for n in FILES}
for n, ref in UNCHANGED.items():
    if sha(open(os.path.join(SUITE, ref), 'rb').read()) != sha(data[n]):
        raise SystemExit('%s differs from %s' % (n, ref))
manifest = ''.join('%s  %s\n' % (sha(data[n]), n) for n in FILES).encode()
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as tf:
    for n, b in [('MANIFEST.sha256', manifest)] + [(n, data[n]) for n in FILES]:
        ti = tarfile.TarInfo(n); ti.size = len(b); ti.mtime = 1798329600; ti.mode = 0o644
        ti.uid = ti.gid = 0; ti.uname = ti.gname = 'root'
        tf.addfile(ti, io.BytesIO(b))
gz = gzip.compress(buf.getvalue(), compresslevel=9, mtime=0)
os.makedirs(os.path.join(HERE, 'bundle'), exist_ok=True)
out = os.path.join(HERE, 'bundle', 't5v2_bundle_%s.tar.gz' % sha(gz)[:12])
if not os.path.exists(out):
    open(out, 'wb').write(gz)
    open(out + '.sha256', 'w').write('%s  %s\n' % (sha(gz), os.path.basename(out)))
print(out); print('bytes %d sha256 %s' % (len(gz), sha(gz))); sys.stdout.write(manifest.decode())
