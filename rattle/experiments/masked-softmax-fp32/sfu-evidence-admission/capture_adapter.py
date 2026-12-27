"""Offline-only adapter to a future authenticated raw SFU capture.

No registered active capture exists in this release. The caller must independently
authenticate/pin a capture and reference artifact; matching SHA is byte binding,
not hardware authentication. This code never launches CUDA or authorizes a row.
"""
import hashlib,json,struct,subprocess
from pathlib import Path
D=Path(__file__).resolve().parent
REGISTRY={}  # exact capture_sha -> independently reviewed identity + reference_sha; deliberately empty
def sha(b):return hashlib.sha256(b).hexdigest()
def reject(reason):return {'admitted':False,'reason':reason,'row_error_certificate_eligible':False,'universal_bound':False}
def verify_capture(capture_bytes,reference_bytes,registry=None,exe=None):
 registry=REGISTRY if registry is None else registry
 csha=sha(capture_bytes);entry=registry.get(csha)
 if entry is None:return reject('unregistered_capture')
 if not isinstance(entry,dict):return reject('invalid_registry')
 if entry.get('reference_sha256')!=sha(reference_bytes):return reject('reference_digest_mismatch')
 try:
  cap=json.loads(capture_bytes);ref=json.loads(reference_bytes)
  keys=('capture_source_sha256','probe_cubin_sha256','device_name','compute_capability','driver_version','entry_point','capture_kind')
  identity={k:cap[k]for k in keys}
  if identity!=entry.get('identity'):return reject('identity_mismatch')
  if cap['compute_capability']!=[7,5] or cap['capture_kind']!='sfu_point_probe':return reject('unsupported_capture_kind')
  if not all(isinstance(cap[k],str) and len(cap[k])==64 and all(c in '0123456789abcdef' for c in cap[k])for k in keys[:2]):return reject('invalid_source_or_cubin_hash')
  if ref.get('capture_sha256')!=csha:return reject('reference_capture_binding')
  rr=ref['records'];cr=cap['records']
  if not isinstance(rr,list)or not isinstance(cr,list)or not 0<len(cr)<=1500000 or len(rr)!=len(cr):return reject('count_or_type')
  out=[]
  for i,(a,b) in enumerate(zip(cr,rr)):
   if a['index']!=i or b['index']!=i or a['mode']!=b['mode'] or a['input_word']!=b['input_word']:return reject('record_alignment')
   m=a['mode'];x=a['input_word'];g=a['observed_word'];r=b['reference_word']
   if type(m) is not int or m not in (1,2,3) or any(type(w)is not int or not 0<=w<=0xffffffff for w in (x,g,r)):return reject('invalid_word')
   u=abs(g-r)
   v=[m,1,75,1,x,g,r,u,*([0]*16)]
   p=subprocess.run([exe or D/'sfu_admission.elf'],input=struct.pack('>24I',*v),capture_output=True,timeout=3)
   if p.returncode or p.stdout!=bytes([2 if m==3 else 1]):return reject('numeric_admission_failure')
   out.append({'index':i,'mode':m,'input_word':x,'observed_word':g,'reference_word':r,'ordered_ulp_distance':u,'ftz_cliff':m==3})
 except (ValueError,TypeError,KeyError,AttributeError,OverflowError,subprocess.TimeoutExpired,OSError):return reject('malformed_capture')
 return {'admitted':True,'scope':'registered_finite_point_records_only','capture_sha256':csha,'reference_sha256':sha(reference_bytes),'records':out,'row_error_certificate_eligible':False,'universal_bound':False,'reason':'separate exact row-trace binding and outward true-exp/Q48 error witness required'}
def selftest():
 # Deliberately synthetic data used only to exercise the offline interface.
 cap={'capture_source_sha256':'1'*64,'probe_cubin_sha256':'2'*64,'device_name':'SYNTHETIC_NOT_DEVICE','compute_capability':[7,5],'driver_version':'synthetic','entry_point':'fixture','capture_kind':'sfu_point_probe','records':[{'index':0,'mode':1,'input_word':0,'observed_word':0x3f800000}]}
 cb=json.dumps(cap).encode();cs=sha(cb);ref={'capture_sha256':cs,'records':[{'index':0,'mode':1,'input_word':0,'reference_word':0x3f800000}]}
 rb=json.dumps(ref).encode();identity={k:v for k,v in cap.items()if k!='records'};registered={cs:{'reference_sha256':sha(rb),'identity':identity}}
 checks=[]
 def test(name,got,want):
  assert got['admitted']==want and got['row_error_certificate_eligible'] is False and got['universal_bound'] is False
  checks.append({'name':name,'admitted':want,'reason':got['reason']})
 test('default_registry_rejects',verify_capture(cb,rb),False)
 test('synthetic_explicit_registration',verify_capture(cb,rb,registered),True)
 test('capture_modified',verify_capture(cb+b' ',rb,registered),False)
 test('reference_modified',verify_capture(cb,rb+b' ',registered),False)
 wrong={cs:{'reference_sha256':sha(rb),'identity':{**identity,'driver_version':'wrong'}}}
 test('wrong_identity',verify_capture(cb,rb,wrong),False)
 b=json.dumps({**ref,'records':[{'index':0,'mode':1,'input_word':0,'reference_word':0x3f800001}]}).encode()
 test('numeric_wrong_zero_anchor',verify_capture(cb,b,{cs:{'reference_sha256':sha(b),'identity':identity}}),False)
 b=json.dumps({**ref,'records':[{'index':0,'mode':1,'input_word':1,'reference_word':0x3f800000}]}).encode()
 test('misaligned_input',verify_capture(cb,b,{cs:{'reference_sha256':sha(b),'identity':identity}}),False)
 (D/'adapter-selftest.json').write_text(json.dumps({'synthetic_only':True,'actual_gpu_captures_admitted':0,'checks':checks},indent=2)+'\n')
 print(json.dumps(checks))
if __name__=='__main__':selftest()

