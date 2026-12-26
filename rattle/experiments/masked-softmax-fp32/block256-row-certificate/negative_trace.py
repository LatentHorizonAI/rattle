# SPDX-License-Identifier: Apache-2.0
# Host-only extra controls; no duplicate native budget validation.
import json,copy
from pathlib import Path
ns={};exec(Path('certificate.py').read_text().split('rows=json.loads(TRACE.read_bytes());certs=[];summaries=[]')[0],ns)
row=json.loads(Path('replay_rows.json').read_bytes())[0]
out=[]
for name,patch in [
 ('nonfinite_input',lambda r:r['x'].__setitem__(0,'7fc00000')),
 ('nonfinite_supplied_sfu',lambda r:r['sfus']['EX2'].__setitem__(0,'7f800000')),
 ('false_mass_reference',lambda r:r.__setitem__('reference_mass','00000000')),
 ('forged_final_output',lambda r:r['replay']['p'].__setitem__(0,'00000000'))]:
 r=copy.deepcopy(row);patch(r)
 try:ns['exact_row'](r)
 except ValueError as e:out.append({'case':name,'result':'REJECT','reason':str(e)})
 else:raise AssertionError(name)
print(json.dumps(out,indent=2))
