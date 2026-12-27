from pathlib import Path
import json,struct,hashlib
w=json.loads(Path("words.json").read_text())
assert [x["slot"] for x in w]==list(range(88))
raw=b"".join(struct.pack("<QQ",int(x["lo"],16),int(x["hi"],16)) for x in w)
assert len(raw)==1408
text_hash=hashlib.sha256(raw).hexdigest()
assert text_hash=="b75bf73f5b3f1a4d6c3c68b48641c63033553fe7211de9c64945a2cc5f027be8"
mut=raw[:576]+raw[592:]
mut_hash=hashlib.sha256(mut).hexdigest()
assert mut_hash=="dc4c07b2ae6f5b97b9d9a49184e4a89a856c700746c44c62f9a82b91f42b2485"
print(json.dumps({"bytes":len(raw),"text_sha256":text_hash,"removed_slot":36,"removed_barrier_text_sha256":mut_hash},indent=2))
