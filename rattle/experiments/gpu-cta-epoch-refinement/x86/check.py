"""Symbolically evaluate the two pinned Rattle x86-64 leaf functions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
import z3 as z

HERE = Path(__file__).resolve().parent
LEAF = 'e1d8b1318314a710103a67d2dbed8f2eb8dbeccfcbb84f205a54fa19b5b6efda'
SOURCE = '87b22b81375514fbde853d8f68fe5f00b9910317514b1a7c30dc799b7c913c92'
ELF = '7e8094e679cc5c4f05d605c2a5297516550ec6ed54aef5c0c6117c5fd1efc176'
WORD, STATE, END = 0x9010, 0x9060, 0x90c0


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def decode(data):
    with tempfile.NamedTemporaryFile() as f:
        f.write(data)
        f.flush()
        lines = subprocess.check_output([
            'objdump', '-D', '-b', 'binary', '-m', 'i386:x86-64', '-M', 'intel',
            '--no-show-raw-insn', '--adjust-vma=0x9010', f.name], text=True)
    code = {}
    for line in lines.splitlines():
        if ':' not in line or not line.startswith(' '):
            continue
        address, text = line.strip().split(':', 1)
        op, *args = text.strip().split()
        require(len(args) <= 1, 'unsupported disassembly')
        code[int(address, 16)] = op, (args[0].split(',') if args else [])
    return code


def bv(x):
    return z.BitVecVal(x, 64)


def paths(code, start, end, inputs):
    """Fork both outgoing edges. Never discard an edge based on feasibility."""
    next_pc = dict(zip(sorted(code), sorted(code)[1:] + [END]))
    todo = [(start, dict(zip(('rdi','rsi','rdx'), inputs)), None, z.BoolVal(True), set())]
    while todo:
        pc, regs, flags, path, seen = todo.pop()
        while True:
            require(start <= pc < end and pc not in seen, 'cycle or escaped leaf')
            seen.add(pc)
            op, args = code[pc]
            pc = next_pc[pc]

            def read(src):
                return bv(int(src, 16)) if src.startswith('0x') else regs[src]

            if op == 'ret':
                yield path, regs['rax']
                break
            dst = args[0]
            if op == 'cmp':
                flags = read(dst), read(args[1])
            elif op in ('ja', 'jb', 'jbe', 'je', 'jl', 'cmovae', 'setne'):
                a, b = flags
                cond = {'ja': z.UGT(a,b), 'jb': z.ULT(a,b), 'jbe': z.ULE(a,b),
                        'je': a == b, 'jl': a < b, 'cmovae': z.UGE(a,b),
                        'setne': a != b}[op]
                if op.startswith('j'):
                    todo.append((int(dst, 16), regs.copy(), flags, z.And(path, cond), seen.copy()))
                    path = z.And(path, z.Not(cond))
                elif op == 'cmovae':
                    regs[dst] = z.If(cond, read(args[1]), read(dst))
                else:
                    require(dst == 'al', 'unsupported setne')
                    regs['rax'] = z.Concat(z.Extract(63, 8, read('rax')),
                                           z.If(cond, z.BitVecVal(1,8), z.BitVecVal(0,8)))
            elif op == 'mov':
                value = read(args[1])
                if dst == 'eax':
                    regs['rax'] = z.ZeroExt(32, z.Extract(31,0,value))
                else:
                    regs[dst] = value
            elif op == 'lea':
                match = re.fullmatch(r'\[(r\w+)([+-])(0x[0-9a-f]+|r\w+)(?:\*1)?\]', args[1])
                require(match is not None, 'unsupported address')
                base, sign, offset = match.groups()
                regs[dst] = read(base) + (read(offset) if sign == '+' else -read(offset))
            elif op in ('shl','add'):
                a, b = read(dst), read(args[1])
                regs[dst] = a + b if op == 'add' else a << (b & 63)
                flags = None  # These flags must be dead before a conditional operation.
            else:
                raise ValueError(f'unmodelled instruction {op}')


# Independent signed input guards and exact postconditions, by hand from exchange.rt.
# Within the guards all expressions fit a signed 64-bit result.
def word(b, e, t):
    valid = z.And(b >= 0, b < 64, e >= 0, e < 8, t >= 0, t < 256)
    return z.If(valid, (e * 64 + b) * 256 + z.URem(t + 33, 256), bv(-1))


def state(q, w, r):
    valid = z.And(q >= 0, q <= 16, r >= 0, r <= w, w <= 8,
                  w <= r + 1, q <= w + r, w + r <= q + 1)
    return z.If(valid, z.If(q == 16, bv(3), z.If(w + r == q + 1, bv(2),
                                                z.If(w == r, bv(0), bv(1)))), bv(-1))


def solve(query):
    solver = z.Solver()
    solver.set(timeout=5000)
    solver.add(query)
    result = solver.check()
    require(result != z.unknown, solver.reason_unknown())
    return solver.model() if result == z.sat else None


def check(data, start, counterexample=False):
    end, contract = (STATE, word) if start == WORD else (END, state)
    args = z.BitVecs('rdi rsi rdx', 64)
    expected = contract(*args)
    exits = list(paths(decode(data), start, end, args))
    require(exits and solve(z.Not(z.Or(*[p for p,_ in exits]))) is None, 'uncovered inputs')
    bad = solve(z.Or(*[z.And(p, ret != expected) for p,ret in exits]))
    if counterexample:
        require(bad is not None, 'mutant did not produce a counterexample')
        return [bad.eval(x, model_completion=True).as_signed_long() for x in args]
    require(bad is None, f'counterexample {bad}')
    return dict(return_paths=len(exits), uncovered='unsat', mismatch='unsat')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, help='Also require the original ELF file and slice')
    opts = parser.parse_args()
    data = bytes.fromhex((HERE/'leaf.hex').read_text())
    source = (HERE.parent/'rattle'/'exchange.rt').read_bytes()
    require(sha256(source).hexdigest() == SOURCE, 'source changed')
    require(sha256(data).hexdigest() == LEAF and len(data) == END-WORD, 'fixture changed')
    if opts.image:
        elf = opts.image.read_bytes()
        require(sha256(elf).hexdigest() == ELF and elf[WORD:END] == data, 'image differs')
    report = dict(z3=z.get_version_string(), source_sha256=SOURCE,
                  original_elf_sha256=ELF, elf_rechecked=bool(opts.image),
                  leaf_sha256=LEAF, exchange_word=check(data, WORD),
                  exchange_state=check(data, STATE), mutant_witnesses={})
    # Change machine bytes, redisassemble, and require a real value mismatch.
    for name, start, address, old, new in [
            ('block bound', WORD, 0x9013, 63, 62),
            ('offset', WORD, 0x9045, 33, 32),
            ('wrap threshold', WORD, 0x9049, 223, 222),
            ('phase bound', STATE, 0x9063, 16, 15),
            ('arrival code', STATE, 0x90b8, 2, 1),
            ('completion code', STATE, 0x90b2, 3, 2)]:
        altered = bytearray(data)
        require(altered[address-WORD] == old, 'incorrect mutation site')
        altered[address-WORD] = new
        report['mutant_witnesses'][name] = check(altered, start, counterexample=True)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
