import urllib.request,urllib.parse,json,hashlib,pathlib,zipfile,subprocess
root=pathlib.Path('.');d=root/'tool';d.mkdir(exist_ok=True)
filename='nvidia_cuda_nvcc_cu12-12.4.131-py3-none-manylinux2014_x86_64.whl'
expected='e4c9a35435c3b0e36c6397c5696334c9ea6650e524736cbd1c5d345ea099bb04'
meta=json.load(urllib.request.urlopen('https://pypi.org/pypi/nvidia-cuda-nvcc-cu12/12.4.131/json',timeout=20))
entry=next(x for x in meta['urls'] if x['filename']==filename)
assert entry['digests']['sha256']==expected and entry['size']<25_000_000 and urllib.parse.urlparse(entry['url']).hostname=='files.pythonhosted.org'
wheel=d/filename
if not wheel.exists():
 with urllib.request.urlopen(entry['url'],timeout=30) as response:data=response.read(25_000_001)
 assert len(data)==entry['size'] and hashlib.sha256(data).hexdigest()==expected
 wheel.write_bytes(data)
assert hashlib.sha256(wheel.read_bytes()).hexdigest()==expected
with zipfile.ZipFile(wheel) as z:
 ns=[x for x in z.namelist() if x.endswith('/bin/ptxas')];assert len(ns)==1
 p=d/'ptxas';p.write_bytes(z.read(ns[0]));p.chmod(0o700)
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert h(p)=='1173444a1de6fd2d0f183409c91ef7d05f66a55839dad8d8ab642b2596b79b0b'
ver=subprocess.check_output([str(p),'--version'],text=True);assert '12.4.131' in ver
subprocess.run([str(p),'-arch=sm_75','--fmad=false','-v','masked_softmax_vjp.ptx','-o','masked_softmax_vjp.cubin'],check=True,timeout=30)
assert h(root/'masked_softmax_vjp.cubin')=='a675ee6f74f8588dc88b825a82b3846c4f649cd0c21916092f6efebb917ce102'
print(ver.strip(),h(root/'masked_softmax_vjp.cubin'))
