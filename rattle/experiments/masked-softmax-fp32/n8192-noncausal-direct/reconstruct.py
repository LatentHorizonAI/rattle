#!/usr/bin/env python3
import base64,zlib,hashlib,json
from pathlib import Path
from reference_pipeline import *
p=Path(".")
r=json.loads((p/"reference.json").read_text());dis=zlib.decompress(base64.b64decode((p/"reference.disasm.zlib.b64").read_text())).decode()
assert sha(dis.encode())=="bc8064e5754b3a49c570df16c1b3035016a6361372470ed35aa8e8efc6da5902"
rows,labels=parse_disasm(dis,ENTRY);t=text_from_rows(rows);assert sha(t)==r["text_sha256"];edges,reach,order=cfg(rows,labels)
assert candidate_paths(rows,edges,reach,order)==r["structural_path_counts_ld_st_bar_ex2_rcp_shfl"]
b=bytes.fromhex((p/"zero_text_scaffold.hex").read_text());off=r["text_offset"];n=r["text_bytes"]
assert sha(b)==r["scaffold_sha256"] and b[off:off+n]==bytes(n)
raw=b[:off]+t+b[off+n:]
assert sha(raw)==r["reference_cubin_sha256"] and read_section(raw,".text."+ENTRY)[2]==t
assert (p/"emit_candidate.rt").read_text()==make_emitter(t)
print("Exact reference reconstructed; no execution",len(raw),sha(raw))
