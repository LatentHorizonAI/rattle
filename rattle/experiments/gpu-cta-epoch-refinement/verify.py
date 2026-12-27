"""Replay offline proofs and bind the recorded evidence to this experiment."""
from pathlib import Path
from hashlib import sha256
import argparse, json, subprocess, sys, os
root=Path(__file__).resolve().parent
os.chdir(root)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--rtl',action='store_true',help='also rerun Yosys on all three designs')
parser.add_argument('--antt',action='store_true',help='also rerun both AnTT kernels')
parser.add_argument('--image',type=Path,help='recheck original x86-64 ELF and execute its two host leaves')
args=parser.parse_args()

def require(ok, what):
    if not ok: raise ValueError(what)
def digest(path): return sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text())
def run(name,*argv,as_json=True):
    p=subprocess.run([sys.executable,'-B',name,*argv],check=True,capture_output=True,text=True)
    return json.loads(p.stdout) if as_json else p.stdout
def run_check(name,*argv):
    try: return run(name,*argv)
    except subprocess.CalledProcessError as e:
        print(e.stderr,file=sys.stderr)
        raise

for line in Path('SHA256SUMS').read_text().splitlines():
    h,name=line.split('  ',1)
    require(h==digest(name),name)
build=read('evidence/build.json')
for f,v in build['source'].items():
    require(digest(Path('rattle')/f)==v,f)
ant=read('evidence/antt.json')
require(ant['source']==build['source']['Exchange.antt'] and
        ant['kernel_results'].count('3 modules checked')==2 and
        '0 rejected, 0 with holes' in ant['check'] and len(ant['rejected'])==6,'AnTT record')
if args.antt:
    now=run_check('rattle/check_antt.py')
    require(now['source']==ant['source'] and now['rejected'].keys()==ant['rejected'].keys(),'AnTT replay')
native=read('evidence/native.json')
require(build['steps'][-1]==['verdict',native['native_sha256']] and native['mismatches']==0,'native receipt')
if args.image:
    args.image = args.image.resolve()
    require(args.image.name=='exchange.so' and digest(args.image)==native['native_sha256'],'original image required')
    require(run_check('rattle/check_native.py',str(args.image.parent))==native,'native replay')
x86=run_check('x86/check.py',*(['--image',str(args.image)] if args.image else []))
require(x86['original_elf_sha256']==native['native_sha256'] and
        x86['source_sha256']==build['source']['exchange.rt'] and len(x86['mutant_witnesses'])==6,'x86')
record=read('evidence/x86_image.json')
require(record['elf_rechecked'] and all(record[f]==x86[f] for f in
        ['source_sha256','original_elf_sha256','leaf_sha256','exchange_state','exchange_word']),'leaf binding')
run('silicon/verify_receipts.py',as_json=False)
run('linked/verify_listing.py',as_json=False)
reports=[read(n) for n in ['silicon/rtx2060.json','silicon/rtx2060_smid.json','linked/rtx2060_linked.json']]
for r in reports:
    require(r['payload_sha256']==native['payload_sha256'] and r['mismatches']==r['guard_mismatches']==0,'payload')
ptx=run_check('ptx_audit.py')
sass=run_check('sass_audit.py')
machine=run_check('machine.py')
skew=run_check('skew.py')
require(ptx['ptx_sha256']==reports[0]['ptx_sha256']==reports[2]['ptx_sha256'] and ptx['unsat_queries']==34,'PTX')
require(sass['text_sha256']==reports[2]['text_exchange_sha256'] and len(sass['unsat'])==24,'SASS')
require(len(machine['proved'])==22 and len(machine['witnesses'])==8,'machine')
require(skew==read('evidence/skew.json'),'schedules')
rtl=0
for name,check,field,count in [('receipt','verify','negative_controls',9),
                              ('lanes','verify_lanes','counterexamples',6),
                              ('exchange','verify_exchange','counterexamples',6)]:
    rec=read('rtl/'+name+'.json')
    for f,v in rec['sha256'].items(): require(digest(Path('rtl')/f)==v,f)
    for obj in [rec]+([run_check('rtl/'+check+'.py')] if args.rtl else []):
        require(len(obj[field])==count and all(obj[k]['result'] in ('UNSAT','no model found: SUCCESS!') for k in
                ('rtl','generic_gates')),name)
    rtl+=count
print(json.dumps(dict(offline=True,device_runs_recorded=len(reports),unique_expected_words=131072,
    hardware_word_comparisons=sum(r['words'] for r in reports),unchanged_guards=sum(r['guard_words'] for r in reports),
    observed_sm_ids=reports[1]['distinct_smid'],native_calls_recorded=native['total_native_calls'],
    ptx_queries=ptx['unsat_queries'],sass_queries=len(sass['unsat']),machine_queries=len(machine['proved']),
    rtl_counterexamples=rtl,rtl_replayed=args.rtl,antt_replayed=args.antt,host_image_replayed=bool(args.image),
    chip_equivalence_established=False),indent=2))
