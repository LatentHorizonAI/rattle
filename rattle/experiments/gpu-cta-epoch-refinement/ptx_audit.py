"""Offline check of the exact exchange PTX using Z3. Does not invoke a driver."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import z3 as z

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "silicon" / "check_device.py"
PIN = "f1cdc498d8eb88556cca762440a94aac1792f47648bc59107128e3317f8142e1"
WORDS = 8 * 64 * 256
HEADER = """.version 7.0
.target sm_75
.address_size 64
.visible .entry exchange(.param .u64 output_ptr)
.reqntid 256, 1, 1
{
.reg .pred %keep;
.reg .u32 %a<11>;
.reg .u64 %p<3>;
.shared .align 4 .b32 words[256];""".splitlines()
# Fixed control flow and instruction kinds. Decode actual register choices and
# unsigned decimal literals before checking semantics. No ignored instructions.
A = r"%a(?:[0-9]|10)"
P = r"%p[0-2]"
V = rf"(?:{A}|0|[1-9][0-9]{{0,9}})"
M = rf"(?:{V}|%tid\.x|%ctaid\.x|words)"
PRE = [
    ("ld.param.u64", P, r"\[output_ptr\]"),
    ("mov.u32", A, M), ("mov.u32", A, M), ("mov.u32", A, M),
    ("mad.lo.u32", A, V, V, V),
    ("add.u32", A, V, V), ("and.b32", A, V, V),
    ("mad.lo.u32", A, V, V, V), ("mov.u32", A, M),
]
BODY = [
    ("mad.lo.u32", A, V, V, V), ("mad.lo.u32", A, V, V, V),
    ("st.volatile.shared.u32", rf"\[{A}\]", A),
    ("bar.sync", "0"),
    ("ld.volatile.shared.u32", A, rf"\[{A}\]"),
    ("mul.wide.u32", P, V, V), ("add.u64", P, P, P),
    ("st.global.u32", rf"\[{P}\]", A),
    ("bar.sync", "0"),
    ("add.u32", A, V, V), ("setp.lt.u32", "%keep", V, V),
    ("@%keep bra", "epoch"),
]


class Reject(ValueError):
    pass


def require(ok, why):
    if not ok:
        raise Reject(why)


def parse(ptx):
    lines = [s.strip(" \t") for s in ptx.decode("ascii").split("\n") if s.strip(" \t")]
    k, j = len(HEADER), len(HEADER) + len(PRE)
    require(lines[:k] == HEADER, "entry or declaration")
    require(len(lines) == j + len(BODY) + 3 and lines[j] == "epoch:"
            and lines[-2:] == ["ret;", "}"], "control flow or instruction count")

    def decode(seq, schema):
        for line, (op, *spec) in zip(seq, schema):
            pat = re.escape(op) + " " + ", ".join(f"({s})" for s in spec) + ";"
            m = re.fullmatch(pat, line)
            require(m, f"expected {op}, got {line}")
            yield op, [a.strip("[]") for a in m.groups()]

    return list(decode(lines[k:j], PRE)), list(decode(lines[j+1:-2], BODY))


def wide(x):
    return z.ZeroExt(32, x)


def audit(ptx):
    pre, body = parse(ptx)
    tid, bid, sm = z.BitVecs("tid bid sm", 32)
    out = z.BitVec("out", 64)
    s = z.Solver()
    s.set(timeout=5000)
    s.add(z.ULT(tid, 256), z.ULT(bid, 64), sm & 3 == 0, out & 3 == 0,
          z.ULE(sm, 2**32 - 1024), z.ULE(out, 2**64 - WORDS * 4))
    if s.check() != z.sat:
        raise RuntimeError("invalid launch domain")
    count = 0

    def prove(label, *props):
        nonlocal count
        s.push()
        s.add(z.Not(z.And(*props)))
        result = s.check()
        if result == z.unknown:
            raise RuntimeError(f"{label}: {s.reason_unknown()}")
        if result == z.sat:
            raise Reject(f"{label}: {s.model()}")
        s.pop()
        count += 1

    regs = {"%tid.x": tid, "%ctaid.x": bid, "words": sm, "output_ptr": out}

    def read(x):
        if x.isdigit():
            require(int(x) < 2**32, "literal wider than u32")
            return z.BitVecVal(int(x), 32)
        require(x in regs, "read before assignment: " + x)
        return regs[x]

    def execute(code, epoch):
        for op, (d, *args) in code:
            if op == "bar.sync":
                continue  # Both unconditional barriers and their IDs are fixed by parse().
            if op == "@%keep bra":
                prove(f"branch at epoch {epoch}", read("%keep") == (epoch < 7))
                continue
            x = [read(a) for a in args]
            if op in ("ld.param.u64", "mov.u32"):
                value = x[0]
            elif op == "mad.lo.u32":
                value = x[0] * x[1] + x[2]
            elif op in ("add.u32", "add.u64"):
                value = x[0] + x[1]
            elif op == "and.b32":
                value = x[0] & x[1]
            elif op == "mul.wide.u32":
                value = wide(x[0]) * wide(x[1])
            elif op == "setp.lt.u32":
                value = z.ULT(x[0], x[1])
            elif op == "st.volatile.shared.u32":
                prove(f"shared write {epoch}", read(d) == sm + 4 * tid,
                      z.UGE(read(d), sm), z.ULE(read(d), sm + 1020),
                      read(d) & 3 == 0, x[0] == index)
                continue
            elif op == "ld.volatile.shared.u32":
                prove(f"shared read {epoch}", x[0] == sm + 4 * peer,
                      z.UGE(x[0], sm), z.ULE(x[0], sm + 1020), x[0] & 3 == 0)
                value = loaded  # Deliberately unconstrained. No visibility axiom here.
            elif op == "st.global.u32":
                prove(f"global write {epoch}", read(d) == out + wide(index) * 4,
                      z.UGE(read(d), out), z.ULE(read(d), out + (WORDS-1)*4),
                      read(d) & 3 == 0, x[0] == loaded)
                continue
            else:
                raise Reject("unsupported instruction " + op)
            regs[d] = z.simplify(value)

    execute(pre, None)
    peer = z.URem(tid + 33, 256)
    producer = z.BitVec("producer", 32)
    prove("unique producer in another warp",
          z.ULT(peer, 256), z.LShR(peer, 5) != z.LShR(tid, 5),
          z.Implies(z.ULT(producer, 256),
                    (sm + 4 * producer == sm + 4 * peer) == (producer == peer)))
    for e in range(8):
        # 15 zero bits and three packed fields give the exact nonwrapping index.
        index = z.Concat(z.BitVecVal(0, 15), z.BitVecVal(e, 3),
                         z.Extract(5, 0, bid), z.Extract(7, 0, tid))
        loaded = z.BitVec(f"loaded_{e}", 32)
        execute(body, e)

    def location(suffix):
        fields = [z.BitVec(n + suffix, bits)
                  for n, bits in [('e', 3), ('b', 6), ('t', 8), ('byte', 2)]]
        return fields, out + z.ZeroExt(45, z.Concat(*fields))

    fs, a = location("A")
    gs, b = location("B")
    prove("global byte injectivity", z.Implies(a == b, z.And(*[x == y for x, y in zip(fs, gs)])))
    return count


# Each mutant is checked without the pinned hash. A solver timeout or script
# error is a failure of this test, never a successful rejection.
MUTANTS = {
    "partial CTA": (".reqntid 256", ".reqntid 128"),
    "missing first sync": ("bar.sync 0;", ""),
    "missing reuse sync": ("bar.sync 0;\n    add.u32", "add.u32"),
    "different barrier ID": ("bar.sync 0;", "bar.sync 1;"),
    "wrong producer": ("%a0, 33;", "%a0, 32;"),
    "load own word": ("[%a5]", "[%a3]"),
    "shared write offset": ("%a0, 4, %a2;", "%a0, 8, %a2;"),
    "aliased CTAs": ("%a6, 64, %a1;", "%a6, 64, 0;"),
    "global stride": ("%a8, 4;", "%a8, 8;"),
    "store wrong register": ("[%p2], %a9;", "[%p2], %a8;"),
    "divergent backedge": ("%keep, %a6, 8;", "%keep, %a0, 8;"),
    "ninth epoch": ("%keep, %a6, 8;", "%keep, %a6, 9;"),
}


def bind_receipt(ptx, path):
    receipt = json.loads(path.read_text())
    digest = sha256()
    for i in range(WORDS):
        block_row, t = divmod(i, 256)
        digest.update(struct.pack("<I", 256 * block_row + (t + 33) % 256))
    expected = digest.hexdigest()
    fields = dict(mode="cuda", ctas=64, threads_per_cta=256, epochs=8,
                  warp_size=32, words=WORDS, guard_words=128,
                  ptx_sha256=sha256(ptx).hexdigest(), payload_sha256=expected,
                  expected_sha256=expected, mismatches=0, guard_mismatches=0)
    fields["pass"] = True
    for key, value in fields.items():
        require(type(receipt.get(key)) is type(value) and receipt[key] == value,
                "incorrect receipt field: " + key)
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=HERE / "silicon" / "rtx2060.json")
    args = parser.parse_args()
    tree = ast.parse(SCRIPT.read_bytes())
    [ptx] = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
             and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
             and n.targets[0].id == "PTX"]
    count = audit(ptx)
    require(sha256(ptx).hexdigest() == PIN, "PTX differs from audited bytes")
    expected = bind_receipt(ptx, args.receipt)
    rejected = []
    for name, (old, new) in MUTANTS.items():
        bad = ptx.replace(old.encode(), new.encode(), 1)
        require(bad != ptx, "missing mutation site: " + name)
        try:
            audit(bad)
        except Reject:
            rejected.append(name)
        else:
            raise RuntimeError("undetected mutation: " + name)
    print(json.dumps(dict(ptx_sha256=PIN, payload_sha256=expected, solver=z.get_version_string(),
                          unsat_queries=count, rejected=rejected, receipt_bound=True), indent=2))


if __name__ == "__main__":
    main()
