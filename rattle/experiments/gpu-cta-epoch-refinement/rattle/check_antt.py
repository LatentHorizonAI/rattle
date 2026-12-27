"""Re-elaborate the entire project in a new directory, then check both kernels."""
import os, tempfile, hashlib, subprocess, json, re
from pathlib import Path
root = Path(__file__).resolve().parent
A, K, STD = (Path(os.environ[k]).resolve() for k in ('ANTT', 'ANTT_CORE', 'ANTT_STD'))
sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
text = (root/'Exchange.antt').read_text()
def run(command, cwd, fail=False):
    env = dict(os.environ, ANTT_CACHE_DIR=str(cwd/'cache'))
    p = subprocess.run(command,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                       timeout=90,text=True)
    if fail:
        if p.returncode != 1 or 'rejected' not in p.stdout or not any(t in p.stdout for t in ('TacticRefused','TypeMismatch')):
            raise ValueError(p.stdout)
    elif p.returncode:
        raise ValueError(p.stdout)
    return p.stdout.replace(str(cwd),'.')

def check(src, mutation=None):
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd/'src').mkdir()
        (cwd/'antt-project.json').write_text(json.dumps(
            {'name':'ctaepoch','mounts':{'std':str(STD)},'native-extensions':['nat']}))
        (cwd/'src/Lib.antt').write_bytes((root/'SpecLib.antt').read_bytes())
        (cwd/'src/Exchange.antt').write_text(src)
        s = run([A,'check','-j','1','src'],cwd,bool(mutation))
        if mutation:
            return s[:380]
        # Checking only the entry file can leave the root absent from the cache.
        if not (cwd/'cache/ctaepoch.Exchange.oantt').is_file() or '17 declaration(s) admitted, 0 rejected, 0 with holes' not in s:
            raise ValueError(s)
        k = run([K,'--kernel','both','--allow-native-ext','nat','-j','1','cache'],cwd)
        if not all(t in k for t in ('kernel: new','kernel: proved','passed')) or k.count('3 modules checked') != 2:
            raise ValueError(k)
        return {'source':sha(root/'Exchange.antt'),'antt':sha(A),'antt_core':sha(K),
                'check':s,'kernel_results':k}
res = check(text)
res['rejected'] = {}
for name,old,new in [
  ('early_release','w + r ≡ q + 1 → a','w + r ≡ q → a'),
  ('count_read_twice','c ≡ r + 1 → P','c ≡ r + 2 → P'),
  ('stale_write','y ≡ history (w + 1)','y ≡ history w'),
  ('advance_by_two','a ≡ q + 1 → b','a ≡ q + 2 → b'),
  ('shared_output_alias','(e * 64 + b) * 256','(e * 64 + b) * 255'),
  ('wrong_neighbour','offset b e t + 33','offset b e t + 32')]:
    if text.count(old)!=1: raise ValueError(old)
    res['rejected'][name]=check(text.replace(old,new),name)
print(json.dumps(res,indent=2,ensure_ascii=False))
