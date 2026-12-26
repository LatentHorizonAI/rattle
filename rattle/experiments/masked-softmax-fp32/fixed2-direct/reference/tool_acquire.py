import urllib.request,urllib.parse,json,hashlib,pathlib,zipfile,tarfile,subprocess
root=pathlib.Path('.');d=root/'tool';d.mkdir(exist_ok=True)
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fetch(url,p,sha,size):
 assert urllib.parse.urlparse(url).scheme=='https'
 if not p.exists():
  with urllib.request.urlopen(url,timeout=45) as q:
   data=q.read(size+1)
  assert len(data)==size and hashlib.sha256(data).hexdigest()==sha
  p.write_bytes(data)
 assert p.stat().st_size==size and h(p)==sha
wheel='nvidia_cuda_nvcc_cu12-12.4.131-py3-none-manylinux2014_x86_64.whl'
ws='e4c9a35435c3b0e36c6397c5696334c9ea6650e524736cbd1c5d345ea099bb04'
meta=json.load(urllib.request.urlopen('https://pypi.org/pypi/nvidia-cuda-nvcc-cu12/12.4.131/json',timeout=20))
entry=next(x for x in meta['urls'] if x['filename']==wheel)
assert entry['digests']['sha256']==ws and entry['size']==22265199 and urllib.parse.urlparse(entry['url']).hostname=='files.pythonhosted.org'
fetch(entry['url'],d/wheel,ws,entry['size'])
with zipfile.ZipFile(d/wheel) as z:
 ns=[x for x in z.namelist() if x.endswith('/bin/ptxas')];assert len(ns)==1
 p=d/'ptxas';p.write_bytes(z.read(ns[0]));p.chmod(0o700)
assert h(p)=='1173444a1de6fd2d0f183409c91ef7d05f66a55839dad8d8ab642b2596b79b0b'
nvbase='https://developer.download.nvidia.com/compute/cuda/redist/'
m=json.load(urllib.request.urlopen(nvbase+'redistrib_12.4.1.json',timeout=20))['cuda_nvdisasm']['linux-x86_64']
assert m['sha256']=='44018a76ee5977b603b0a1f3176a8398eaa893008dadf23e82d01733c20b5542' and int(m['size'])==49880772
archive=d/'nvdisasm.tar.xz';fetch(nvbase+m['relative_path'],archive,m['sha256'],int(m['size']))
with tarfile.open(archive,'r:xz') as t:
 files=[x for x in t.getmembers() if x.isfile() and x.name.endswith('/bin/nvdisasm')];assert len(files)==1
 q=d/'nvdisasm';q.write_bytes(t.extractfile(files[0]).read());q.chmod(0o700)
v=subprocess.check_output([str(p),'--version'],text=True);w=subprocess.check_output([str(q),'--version'],text=True)
assert '12.4.131' in v and '12.4.127' in w
out={'ptxas_wheel_sha256':ws,'ptxas_sha256':h(p),'ptxas_version':v.strip(),'nvdisasm_archive_sha256':m['sha256'],'nvdisasm_sha256':h(q),'nvdisasm_version':w.strip(),'nvdisasm_archive_bytes':int(m['size']),'source':'NVIDIA official redistrib 12.4.1 + official PyPI NVIDIA publisher'}
(root/'tool_receipt.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
