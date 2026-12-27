"""CPU-only reconstruction of public probe input grids; never calls CUDA."""
import numpy as np, json, hashlib, struct, math
from fractions import Fraction as F
from pathlib import Path
D=Path(__file__).resolve().parent
A=json.loads((D/'published-report-data.json').read_text())['sfu_silicon_characterization']
rng=np.random.default_rng(20261226)
ex=np.concatenate([np.linspace(-126,0,400000,dtype=np.float32),np.arange(-126,1,dtype=np.float32),-np.logspace(-7,2.09,100000,dtype=np.float32),rng.uniform(-126,0,24161).astype(np.float32)])
ex=np.sort(np.clip(ex,np.float32(-126),np.float32(0)))
sub=np.linspace(-150,-126,131072,dtype=np.float32)
rc=np.concatenate([np.arange(1,4097,dtype=np.float32),np.linspace(1,4096,400000,dtype=np.float32),np.logspace(0,3.612,100000,dtype=np.float32),np.float32(1)+np.arange(0,20192,dtype=np.float32)*np.float32(2**-23)])
rc=np.sort(np.clip(rc,np.float32(1),np.float32(4096)))
def grid(a,pop,worst=None):
 words=a.view(np.uint32);uniq=np.unique(words)
 # both signed zeros treated separately as words; EX2 population includes both +0 and -0.
 row={'records':len(words),'unique_words_reconstructed':len(uniq),'duplicates_reconstructed':len(words)-len(uniq),'population_words':pop,'coverage_fraction_reconstructed':len(uniq)/pop,'upper_bound_coverage_from_count':len(words)/pop,'word_sha256_le':hashlib.sha256(words.astype('<u4').tobytes()).hexdigest()}
 if worst is not None:row['reported_worst_word_present_in_local_reconstruction']=bool(np.any(words==int(worst,16)))
 return row
grids={'ex2':grid(ex,0xc2fc0000-0x80000000+2,A['mufu_ex2_active_neg126_to_0']['worst_ulp_in_hex']),'cliff_inclusive':grid(sub,0xc3160000-0xc2fc0000+1),'rcp':grid(rc,0x45800000-0x3f800000+1,A['mufu_rcp_active_1_to_4096']['approx_ftz_worst_in_hex'])}
assert all(g['records']==n for g,n in zip(grids.values(),[524288,131072,524288]))
assert grids['ex2']['reported_worst_word_present_in_local_reconstruction'] and grids['rcp']['reported_worst_word_present_in_local_reconstruction']
def word(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def value(w):
 sign=-1 if w>>31 else 1; e=(w>>23)&255;m=w&0x7fffff
 if e==255:return None
 return sign*F(m if e==0 else m+(1<<23))*F(2)**(-149 if e==0 else e-150)
def cls(w):return 0 if w&0x7fffffff==0 else 1 if (w>>23)&255==0 else 3 if w&0x7fffffff==0x7f800000 else 4 if (w>>23)&255==255 else 2
def round_abs(x):
 if x>=F(2)**128-F(2)**103:return 0x7f800000
 initial=word(float(x))
 candidates=[w for w in [initial-1,initial,initial+1] if 0<=w<0x7f800000]
 return min(candidates,key=lambda w:(abs(value(w)-x),w&1))
def rcp_rn(w):
 k=cls(w);sg=w&0x80000000
 if k==4:return None
 if k==0:return sg|0x7f800000
 if k==3:return sg
 return sg|round_abs(1/abs(value(w)))
def ex2_special(w):
 k=cls(w)
 if k==4:return None
 if k in (0,1):return 0x3f800000
 if k==3:return 0 if w>>31 else 0x7f800000
 v=value(w)
 if v==1:return 0x40000000
 if v==-1:return 0x3f000000
 if v>=128:return 0x7f800000
 if v<=-127:return 0
 if v==-126:return 0x00800000
 # Remaining special smallest positive normal: rounds to one.
 assert v==F(2)**-126
 return 0x3f800000
records=[]
for sp in A['specials']:
 w,e,a,r=[int(sp[key],16) for key in ('in_hex','ex2_hex','rcp_approx_hex','rcp_rn_hex')]
 expected_e=ex2_special(w);expected_r=rcp_rn(w)
 if cls(w)==4:
  assert cls(e)==cls(a)==cls(r)==4
  expected_a=None
 else:
  assert e==expected_e and r==expected_r
  # FTZ input and outputs; remaining finite values compare to rounded ideal at this sample,
  # not a universal RCP approximation claim.
  expected_a=rcp_rn(w&0x80000000 if cls(w)==1 else w)
  if cls(expected_a)==1:expected_a&=0x80000000
  assert a==expected_a
 records.append({'input':sp['in_hex'],'input_class':cls(w),'reported':[sp['ex2_hex'],sp['rcp_approx_hex'],sp['rcp_rn_hex']],'independent_expected':[None if x is None else f'0x{x:08x}' for x in [expected_e,expected_a,expected_r]],'nan_class_only':cls(w)==4,'exact_or_class_match':True})
E=A['mufu_ex2_active_neg126_to_0'];R=A['mufu_rcp_active_1_to_4096'];C=A['mufu_ex2_subnormal_cliff_neg150_to_neg126']
assert C['flushed_to_zero_count']==C['n_inputs']-1 and C['first_nonzero_y']==-126.0 and E['max_ulp']==2 and R['approx_ftz_max_ulp']==1
assert value(int(E['worst_ulp_in_hex'],16))==F(E['worst_ulp_in_val']) and value(int(R['approx_ftz_worst_in_hex'],16))==F(R['approx_ftz_worst_in_val'])
assert E['mean_ulp']*E['n_inputs']==int(E['mean_ulp']*E['n_inputs']) and R['approx_ftz_mean_ulp']*R['n_inputs']==int(R['approx_ftz_mean_ulp']*R['n_inputs'])
out={'numpy_version':np.__version__,'source_commit':'46276aa1a22e14210f774036b9d4e5dbcbab5ab7','actual_raw_active_output_available':False,'counts_and_aggregate_metadata_reconstructed_not_independently_measured':True,'grid_reconstruction':grids,'special_rows_independently_checked':len(records),'special_output_words_checked':3*len(records),'nan_payload_not_required_by_reference':True,'specials':records,'ex2_mean_times_count':int(E['mean_ulp']*E['n_inputs']),'rcp_mean_times_count':int(R['approx_ftz_mean_ulp']*R['n_inputs']),'cliff_boundary_overlap':1,'fma_4k_note':'probe copies device value into reference for nonfinite input; not 4096 independent FMA references'}
(D/'grid-audit.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='specials'},indent=2))

