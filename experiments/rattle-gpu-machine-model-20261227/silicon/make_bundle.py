#!/usr/bin/env python3
"""make_bundle.py -- pack the files needed on the GPU host into bundle/m7_silicon_bundle_<sha12>.tar.gz
(deterministic tar, MANIFEST.sha256 inside).  python3 -I make_bundle.py"""
import hashlib
import io
import os
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ['run_gpu.py', 'silicon_ref.py', 'kernels.py', 'litmus_catalogue.json', 'check_results.py', 'ptx_interp.py']


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    shared = os.path.normpath(os.path.join(HERE, '..', 'shared', 'litmus_catalogue.json'))
    data = {}
    for n in FILES:
        with open(os.path.join(HERE, n), 'rb') as f:
            data[n] = f.read()
    with open(shared, 'rb') as f:
        if sha(f.read()) != sha(data['litmus_catalogue.json']):
            raise SystemExit('silicon/litmus_catalogue.json differs from shared/litmus_catalogue.json: refresh the copy first')
    manifest = ''.join('%s  %s\n' % (sha(data[n]), n) for n in FILES).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as tf:
        for n, b in [('MANIFEST.sha256', manifest)] + [(n, data[n]) for n in FILES]:
            ti = tarfile.TarInfo(n)
            ti.size = len(b)
            ti.mtime = 1798329600
            ti.mode = 0o644
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = 'root'
            tf.addfile(ti, io.BytesIO(b))
    import gzip
    gz = gzip.compress(buf.getvalue(), compresslevel=9, mtime=0)
    tag = sha(gz)[:12]
    os.makedirs(os.path.join(HERE, 'bundle'), exist_ok=True)
    out = os.path.join(HERE, 'bundle', 'm7_silicon_bundle_%s.tar.gz' % tag)
    if not os.path.exists(out):
        with open(out, 'wb') as f:
            f.write(gz)
        with open(out + '.sha256', 'w') as f:
            f.write('%s  %s\n' % (sha(gz), os.path.basename(out)))
    print(out)
    print('bytes %d sha256 %s' % (len(gz), sha(gz)))
    sys.stdout.write(manifest.decode())
    return 0


if __name__ == '__main__':
    sys.exit(main())
