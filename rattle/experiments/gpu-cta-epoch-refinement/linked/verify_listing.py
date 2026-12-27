"""Offline consistency check, using the recorded disassembly and linked run."""
from pathlib import Path
import re
import json
from run_linked import PTX, sha, oracle, compare, text_section

ROOT = Path(__file__).resolve().parent
listing = (ROOT / "exchange.sass").read_bytes().replace(b"\r\n", b"\n")
receipt = json.loads((ROOT / "rtx2060_linked.json").read_text())
if sha(listing) != "71326abfdf707b6faa5924d67da2d2f9ab7ad4ed0b28f7bc530d8088d36648a4":
    raise ValueError("listing changed")
words = re.findall(rb"/\* 0x([0-9a-f]{16}) \*/", listing)
code = b"".join(int(s, 16).to_bytes(8, "little") for s in words)
lines = (ROOT / "exchange.cubin.hex").read_text(encoding="ascii").splitlines()
if len(lines) != 137 or any(not re.fullmatch("[0-9a-f]{64}", line) for line in lines):
    raise ValueError("expected 137 rows of 32 hexadecimal bytes")
image = bytes.fromhex("".join(lines))
if len(image) != receipt["cubin_bytes"] or sha(image) != receipt["cubin_sha256"]:
    raise ValueError("full cubin mismatch")
if text_section(image) != code:
    raise ValueError("ELF code and disassembly encodings differ")
rows = re.findall(rb"/\*([0-9a-f]{4})\*/\s+(\S+)", listing)
if [int(addr, 16) for addr, _ in rows] != list(range(0, 1152, 16)):
    raise ValueError("noncontiguous addresses")
effects = [op for _, op in rows if op.startswith((b"STS", b"LDS", b"STG", b"BAR", b"EXIT", b"BRA"))]
if effects != [b"STS", b"BAR.SYNC", b"LDS.U", b"STG.E.SYS", b"BAR.SYNC"] * 8 + [b"EXIT", b"BRA"]:
    raise ValueError("unexpected memory/barrier order")
ref = oracle()
expected = compare(ref, ref)["payload_sha256"]
required = dict(mode="cuda-linked", text_exchange_bytes=1152, text_exchange_sha256=sha(code),
                cubin_bytes=4384, cubin_sha256="5c1cc6e52e0eba5d7856acfdf627ce49231a02e897c8dd6f37c9f8344aaef15f",
                ptx_sha256=sha(PTX), expected_sha256=expected, payload_sha256=expected,
                exit_code=0, guard_words=128, words=131072, mismatches=0, guard_mismatches=0)
if len(code) != 1152 or receipt["pass"] is not True or any(receipt[k] != v for k, v in required.items()):
    raise ValueError("receipt mismatch")
print("Linked run consistent, 4,384-byte ELF, 72 slots, 16 static BAR.SYNC, .text.exchange SHA-256", sha(code))
