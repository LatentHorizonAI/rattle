#!/usr/bin/env python3
"""ptx_interp_v2.py (t5v2: + %globaltimer_lo/%clock, entry directives) -- interpreter for the PTX subset emitted by kernels.py (review host-side testing only).

Purpose: run the harness end to end on a machine WITHOUT a GPU, to validate kernel logic
(addressing, parameters, loop bounds, barrier/collective usage), the host-side packing and the
checker before the single GPU window.  It is NOT a model of NVIDIA hardware and its results
are never conformance evidence: memory is sequentially consistent; warps are interleaved
round-robin (order shuffled with a seeded RNG); the threads of a warp are grouped by program
counter (lowest PC first, with a fairness rule so a lock holder eventually runs).
Collectives (shfl/vote/match/bar.warp.sync) complete when every non-exited lane of the
membermask has arrived with the same operation and mask; CTA barriers complete when the
expected number of threads has arrived.  If no thread can make progress the interpreter raises
Deadlock, and it raises InterpError on any out-of-bounds or misaligned access, uninitialised
register, unknown opcode, or undefined collective use (lane not in membermask, shfl source lane
not participating), so such kernel bugs are caught before they can reach a GPU.
"""
import bisect, re, struct, time

M32 = 0xFFFFFFFF
M64 = 0xFFFFFFFFFFFFFFFF
WMASK = {'u8': 0xFF, 'u16': 0xFFFF, 'u32': M32, 's32': M32, 'b32': M32, 'u64': M64, 's64': M64, 'b64': M64}
SREGS = {'tid.x', 'tid.y', 'tid.z', 'ntid.x', 'ntid.y', 'ntid.z', 'ctaid.x', 'ctaid.y', 'ctaid.z',
         'nctaid.x', 'nctaid.y', 'nctaid.z', 'laneid', 'warpid', 'smid', 'nwarpid', 'nsmid',
         'globaltimer_lo', 'clock'}


class _SR(dict):
    """per-thread special registers; the timer registers read the engine's instruction count"""
    def __missing__(self, k):
        if k == 'globaltimer_lo':
            return (self.eng.executed >> 12 << 12) & 0xFFFFFFFF   # coarse ticks, like the GPU's ~1 us update
        if k == 'clock':
            return self.eng.executed & 0xFFFFFFFF
        raise KeyError(k)
RUN, WAITC, WAITB, EXITED = 0, 1, 2, 3


class InterpError(Exception):
    pass


class Deadlock(InterpError):
    pass


class BudgetExceeded(InterpError):
    pass


def _s32(x):
    return x - (1 << 32) if x & 0x80000000 else x


# ------------------------------------------------------------------ global memory
class Memory(object):
    def __init__(self):
        self.bases = []
        self.bufs = []
        self.next = 0x10000000

    def alloc(self, n):
        n = max(int(n), 1)
        base = self.next
        self.next = (base + n + 4096 + 255) & ~255
        i = bisect.bisect(self.bases, base)
        self.bases.insert(i, base)
        self.bufs.insert(i, bytearray(n))
        return base

    def free(self, base):
        i = bisect.bisect(self.bases, base) - 1
        if i < 0 or self.bases[i] != base:
            raise InterpError('free of unknown pointer %#x' % base)
        del self.bases[i]
        del self.bufs[i]

    def locate(self, addr, size):
        i = bisect.bisect(self.bases, addr) - 1
        if i < 0:
            raise InterpError('global access %#x outside every allocation' % addr)
        off = addr - self.bases[i]
        buf = self.bufs[i]
        if off + size > len(buf):
            raise InterpError('global access %#x+%d beyond allocation %#x (+%d)' % (addr, size, self.bases[i], len(buf)))
        return buf, off

    def read(self, addr, n):
        buf, off = self.locate(addr, n)
        return bytes(buf[off:off + n])

    def write(self, addr, data):
        buf, off = self.locate(addr, len(data))
        buf[off:off + len(data)] = data


# ------------------------------------------------------------------ parsing
_IMM = re.compile(r'^-?(0x[0-9a-fA-F]+|\d+)$')
_ADDR = re.compile(r'^([%\w.]+)(?:\+(-?(?:0x[0-9a-fA-F]+|\d+)))?$')


def split_args(s):
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch in '[{':
            depth += 1
        elif ch in ']}':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def parse_operand(s):
    s = s.strip()
    if s.startswith('['):
        m = _ADDR.match(s[1:-1].strip())
        if not m:
            raise InterpError('bad address %r' % s)
        return ('a', parse_operand(m.group(1)), int(m.group(2), 0) if m.group(2) else 0)
    if s.startswith('{'):
        return ('vec', [x.strip() for x in s[1:-1].split(',')])
    if '|' in s:
        a, b = s.split('|')
        return ('pair', a.strip(), b.strip())
    if s.startswith('!'):
        return ('np', s[1:])
    if s.startswith('%'):
        if s[1:] in SREGS:
            return ('sr', s[1:])
        return ('r', s)
    if _IMM.match(s):
        return ('i', int(s, 0))
    return ('id', s)


class Inst(object):
    __slots__ = ('text', 'op', 'parts', 'args', 'guard', 'gneg', 'kind', 'fn', 'target', 'label', 'coll')

    def __init__(self, text, op, args, guard, gneg):
        self.text = text
        self.op = op
        self.parts = op.split('.')
        self.args = args
        self.guard = guard
        self.gneg = gneg
        self.kind = None
        self.fn = None
        self.target = None
        self.label = None
        self.coll = None


class Kernel(object):
    def __init__(self, name, params, body):
        self.name = name
        self.params = params
        self.shared = {}
        self.shared_size = 0
        self.code = []
        self.labels = {}
        for raw in body:
            s = raw.split('//')[0].strip()
            if not s:
                continue
            if s.endswith(':'):
                self.labels[s[:-1]] = len(self.code)
                continue
            if not s.endswith(';'):
                raise InterpError('%s: line without ";": %r' % (name, s))
            s = s[:-1].strip()
            if s.startswith('.reg'):
                continue
            if s.startswith('.shared'):
                m = re.match(r'^\.shared \.align (\d+) \.b8 (\w+)\[(\d+)\]$', s)
                if not m:
                    raise InterpError('bad .shared %r' % s)
                al, nm, sz = int(m.group(1)), m.group(2), int(m.group(3))
                off = (self.shared_size + al - 1) // al * al
                self.shared[nm] = (off, sz)
                self.shared_size = off + sz
                continue
            guard, gneg = None, False
            if s.startswith('@'):
                g, s = s.split(None, 1)
                if g.startswith('@!'):
                    guard, gneg = g[2:], True
                else:
                    guard = g[1:]
            sp = s.split(None, 1)
            args = [parse_operand(a) for a in split_args(sp[1])] if len(sp) > 1 else []
            self.code.append(Inst(s, sp[0], args, guard, gneg))
        for ins in self.code:
            compile_inst(self, ins)
        for ins in self.code:
            if ins.kind == 'branch':
                if ins.label not in self.labels:
                    raise InterpError('%s: unknown label %s' % (name, ins.label))
                ins.target = self.labels[ins.label]


def parse_module(text):
    kernels = {}
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('.visible .entry'):
            name = re.match(r'^\.visible \.entry (\w+)\($', line).group(1)
            params = []
            i += 1
            while lines[i].strip() != ')':
                m = re.match(r'^\.param \.(\w+) (\w+),?$', lines[i].strip())
                if not m:
                    raise InterpError('bad param line %r' % lines[i])
                params.append((m.group(1), m.group(2)))
                i += 1
            i += 1
            while re.match(r'^\.(maxnreg|maxntid|minnctapersm)\b', lines[i].strip()):
                i += 1
            if lines[i].strip() != '{':
                raise InterpError('expected { after params of %s' % name)
            i += 1
            body = []
            while lines[i].strip() != '}':
                body.append(lines[i])
                i += 1
            kernels[name] = Kernel(name, params, body)
        elif line and not line.startswith('.version') and not line.startswith('.target') \
                and not line.startswith('.address_size') and not line.startswith('//'):
            raise InterpError('unexpected module-level line %r' % line)
        i += 1
    return kernels


# ------------------------------------------------------------------ instruction compilation
def _get(kern, o, mask=M64):
    k = o[0]
    if k == 'r':
        n = o[1]
        return lambda t: t.r[n]
    if k == 'np':
        n = o[1]
        return lambda t: not t.r[n]
    if k == 'i':
        v = o[1] & mask
        return lambda t: v
    if k == 'sr':
        n = o[1]
        return lambda t: t.sr[n]
    if k == 'id':
        if o[1] not in kern.shared:
            raise InterpError('%s: unknown symbol %s' % (kern.name, o[1]))
        off = kern.shared[o[1]][0]
        return lambda t: off
    raise InterpError('unsupported source operand %r' % (o,))


def _dst(o):
    if o[0] != 'r':
        raise InterpError('destination must be a register, got %r' % (o,))
    return o[1]


def _addr(kern, o):
    if o[0] != 'a':
        raise InterpError('expected address, got %r' % (o,))
    base, off = o[1], o[2]
    if base[0] == 'r':
        n = base[1]
        return lambda t: t.r[n] + off
    if base[0] == 'id':
        if base[1] in kern.shared:
            so = kern.shared[base[1]][0] + off
            return lambda t: so
        raise InterpError('%s: unknown address symbol %s' % (kern.name, base[1]))
    raise InterpError('bad address base %r' % (base,))


ESIZE = {'u8': 1, 'u16': 2, 'u32': 4, 's32': 4, 'b32': 4, 'u64': 8, 's64': 8, 'b64': 8}
CMP = {'eq': lambda a, b: a == b, 'ne': lambda a, b: a != b, 'lt': lambda a, b: a < b,
       'le': lambda a, b: a <= b, 'gt': lambda a, b: a > b, 'ge': lambda a, b: a >= b}


def _mem_access(t, space, addr, size):
    if space == 'global':
        if addr % size:
            raise InterpError('misaligned global access %#x size %d' % (addr, size))
        return t.mem.locate(addr, size)
    sm = t.cta.smem
    if addr < 0 or addr + size > len(sm) or addr % size:
        raise InterpError('shared access %d size %d outside [0,%d) or misaligned' % (addr, size, len(sm)))
    return sm, addr


def compile_inst(kern, ins):
    p, a = ins.parts, ins.args
    op = p[0]
    typ = p[-1]
    if op in ('bra',):
        ins.kind = 'branch'
        ins.label = a[0][1]
        return
    if op in ('exit', 'ret'):
        ins.kind = 'exit'
        return
    if op in ('fence', 'membar', 'nanosleep'):
        ins.kind = 'nop'
        return
    if op == 'activemask':
        ins.kind = 'act'
        ins.coll = _dst(a[0])
        return
    if op == 'mov':
        d = _dst(a[0])
        if typ == 'pred':
            g = _get(kern, a[1])

            def fn(t):
                t.r[d] = bool(g(t))
        else:
            m = WMASK[typ]
            g = _get(kern, a[1], m)

            def fn(t):
                t.r[d] = g(t) & m
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'cvta':
        d = _dst(a[0])
        g = _get(kern, a[1])

        def fn(t):
            t.r[d] = g(t)
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'cvt':
        d = _dst(a[0])
        m = WMASK[p[1]]
        g = _get(kern, a[1])

        def fn(t):
            t.r[d] = g(t) & m
        ins.kind, ins.fn = 'alu', fn
        return
    if op in ('add', 'sub', 'and', 'or', 'xor', 'rem', 'min', 'max', 'shl', 'shr'):
        d = _dst(a[0])
        if typ == 'pred' and op in ('and', 'or', 'xor'):
            ga, gb = _get(kern, a[1]), _get(kern, a[2])
            f = {'and': lambda x, y: x and y, 'or': lambda x, y: x or y, 'xor': lambda x, y: x != y}[op]

            def fn(t):
                t.r[d] = bool(f(ga(t), gb(t)))
            ins.kind, ins.fn = 'alu', fn
            return
        m = WMASK[typ]
        ga, gb = _get(kern, a[1], m), _get(kern, a[2], m)
        signed = typ in ('s32', 's64')
        if op == 'add':
            def fn(t):
                t.r[d] = (ga(t) + gb(t)) & m
        elif op == 'sub':
            def fn(t):
                t.r[d] = (ga(t) - gb(t)) & m
        elif op == 'and':
            def fn(t):
                t.r[d] = ga(t) & gb(t)
        elif op == 'or':
            def fn(t):
                t.r[d] = ga(t) | gb(t)
        elif op == 'xor':
            def fn(t):
                t.r[d] = ga(t) ^ gb(t)
        elif op == 'rem':
            if signed:
                raise InterpError('rem.s* unsupported')

            def fn(t):
                b = gb(t)
                if b == 0:
                    raise InterpError('rem by zero')
                t.r[d] = ga(t) % b
        elif op in ('min', 'max'):
            pick = min if op == 'min' else max
            if signed:
                def fn(t):
                    t.r[d] = pick(_s32(ga(t)), _s32(gb(t))) & m
            else:
                def fn(t):
                    t.r[d] = pick(ga(t), gb(t))
        elif op == 'shl':
            w = 32 if m == M32 else 64

            def fn(t):
                s = gb(t)
                t.r[d] = (ga(t) << s) & m if s < w else 0
        else:
            w = 32 if m == M32 else 64
            if signed:
                def fn(t):
                    s = gb(t)
                    t.r[d] = (_s32(ga(t)) >> (s if s < 32 else 31)) & m
            else:
                def fn(t):
                    s = gb(t)
                    t.r[d] = ga(t) >> s if s < w else 0
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'not':
        d = _dst(a[0])
        if typ == 'pred':
            g = _get(kern, a[1])

            def fn(t):
                t.r[d] = not g(t)
        else:
            m = WMASK[typ]
            g = _get(kern, a[1], m)

            def fn(t):
                t.r[d] = ~g(t) & m
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'mul':
        d = _dst(a[0])
        mode = p[1]
        ga, gb = _get(kern, a[1], M32), _get(kern, a[2], M32)
        if mode == 'lo':
            m = WMASK[typ]

            def fn(t):
                t.r[d] = (ga(t) * gb(t)) & m
        elif mode == 'wide' and typ == 'u32':
            def fn(t):
                t.r[d] = (ga(t) * gb(t)) & M64
        else:
            raise InterpError('unsupported %s' % ins.op)
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'mad':
        if p[1] != 'lo':
            raise InterpError('unsupported %s' % ins.op)
        d = _dst(a[0])
        m = WMASK[typ]
        ga, gb, gc = _get(kern, a[1], m), _get(kern, a[2], m), _get(kern, a[3], m)

        def fn(t):
            t.r[d] = (ga(t) * gb(t) + gc(t)) & m
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'setp':
        d = _dst(a[0])
        c = CMP[p[1]]
        m = WMASK[typ]
        ga, gb = _get(kern, a[1], m), _get(kern, a[2], m)
        if typ in ('s32', 's64'):
            def fn(t):
                t.r[d] = c(_s32(ga(t)), _s32(gb(t)))
        else:
            def fn(t):
                t.r[d] = c(ga(t), gb(t))
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'selp':
        d = _dst(a[0])
        m = WMASK[typ]
        ga, gb, gp = _get(kern, a[1], m), _get(kern, a[2], m), _get(kern, a[3])

        def fn(t):
            t.r[d] = ga(t) if gp(t) else gb(t)
        ins.kind, ins.fn = 'alu', fn
        return
    if op == 'ld' and 'param' in p:
        d = _dst(a[0])
        m = WMASK[typ]
        pname = a[1][1][1]
        if pname not in [n for _, n in kern.params]:
            raise InterpError('%s: ld.param of unknown param %s' % (kern.name, pname))

        def fn(t):
            t.r[d] = t.L[pname] & m
        ins.kind, ins.fn = 'alu', fn
        return
    if op in ('ld', 'st'):
        space = 'global' if 'global' in p else ('shared' if 'shared' in p else None)
        if space is None:
            raise InterpError('%s: generic addressing unsupported: %s' % (kern.name, ins.text))
        vec = 4 if 'v4' in p else (2 if 'v2' in p else 1)
        es = ESIZE[typ]
        size = es * vec
        fmt = '<' + {1: 'B', 2: 'H', 4: 'I', 8: 'Q'}[es] * vec
        if op == 'ld':
            ga = _addr(kern, a[1])
            dst = a[0]
            if vec == 1:
                d = _dst(dst)

                def fn(t):
                    buf, off = _mem_access(t, space, ga(t), size)
                    t.r[d] = struct.unpack_from(fmt, buf, off)[0]
            else:
                ds = dst[1]

                def fn(t):
                    buf, off = _mem_access(t, space, ga(t), size)
                    vals = struct.unpack_from(fmt, buf, off)
                    for n, v in zip(ds, vals):
                        t.r[n] = v
        else:
            ga = _addr(kern, a[0])
            src = a[1]
            em = WMASK[typ]
            if vec == 1:
                gs = _get(kern, src, em)

                def fn(t):
                    buf, off = _mem_access(t, space, ga(t), size)
                    struct.pack_into(fmt, buf, off, gs(t) & em)
            else:
                ss = src[1]

                def fn(t):
                    buf, off = _mem_access(t, space, ga(t), size)
                    struct.pack_into(fmt, buf, off, *[t.r[n] & em for n in ss])
        ins.kind, ins.fn = 'mem', fn
        return
    if op in ('atom', 'red'):
        if 'global' not in p:
            raise InterpError('atom/red must be .global here: %s' % ins.text)
        aop = [x for x in p if x in ('add', 'max', 'min', 'cas', 'exch')]
        if len(aop) != 1:
            raise InterpError('unsupported atomic %s' % ins.op)
        aop = aop[0]
        signed = typ == 's32'
        if op == 'atom':
            d = _dst(a[0])
            ga = _addr(kern, a[1])
            gb = _get(kern, a[2], M32)
            gc = _get(kern, a[3], M32) if aop == 'cas' else None
        else:
            d = None
            ga = _addr(kern, a[0])
            gb = _get(kern, a[1], M32)
            gc = None

        def fn(t):
            buf, off = _mem_access(t, 'global', ga(t), 4)
            old = struct.unpack_from('<I', buf, off)[0]
            b = gb(t)
            if aop == 'add':
                new = (old + b) & M32
            elif aop == 'exch':
                new = b
            elif aop == 'cas':
                new = gc(t) if old == b else old
            elif signed:
                new = (max if aop == 'max' else min)(_s32(old), _s32(b)) & M32
            else:
                new = (max if aop == 'max' else min)(old, b)
            struct.pack_into('<I', buf, off, new)
            if d is not None:
                t.r[d] = old
        ins.kind, ins.fn = 'mem', fn
        return
    if op == 'shfl':
        mode = ['up', 'down', 'bfly', 'idx'].index(p[2])
        dpair = a[0]
        if dpair[0] == 'pair':
            dn, pn = dpair[1], dpair[2]
        else:
            dn, pn = _dst(dpair), None
        g = [_get(kern, x, M32) for x in a[1:5]]
        ins.kind = 'coll'
        ins.coll = ('shfl', mode, dn, pn, g)
        return
    if op == 'vote':
        mode = p[2]
        dn = _dst(a[0])
        ins.kind = 'coll'
        ins.coll = ('vote', mode, dn, None, [_get(kern, a[1]), _get(kern, a[2], M32)])
        return
    if op == 'match':
        mode = p[1]
        dpair = a[0]
        if dpair[0] == 'pair':
            dn, pn = dpair[1], dpair[2]
        else:
            dn, pn = _dst(dpair), None
        ins.kind = 'coll'
        ins.coll = ('match', mode, dn, pn, [_get(kern, a[1], M32), _get(kern, a[2], M32)])
        return
    if op == 'bar' and p[1] == 'warp':
        ins.kind = 'coll'
        ins.coll = ('warpsync', None, None, None, [_get(kern, a[0], M32)])
        return
    if op == 'bar' and p[1] in ('sync', 'arrive'):
        gid = _get(kern, a[0], M32)
        gcnt = _get(kern, a[1], M32) if len(a) > 1 else None
        if p[1] == 'arrive' and gcnt is None:
            raise InterpError('bar.arrive requires a thread count')
        ins.kind = 'bar'
        ins.coll = (p[1], gid, gcnt)
        return
    raise InterpError('%s: unsupported instruction %r' % (kern.name, ins.text))


def shfl_rule(mode, lane, b, c):
    bval, cval, seg = b & 31, c & 31, (c >> 8) & 31
    maxl = (lane & seg) | (cval & ~seg & 31)
    minl = lane & seg
    if mode == 0:
        j = lane - bval
        ok = j >= maxl
    elif mode == 1:
        j = lane + bval
        ok = j <= maxl
    elif mode == 2:
        j = lane ^ bval
        ok = j <= maxl
    else:
        j = minl | (bval & ~seg & 31)
        ok = j <= maxl
    return (j if ok else lane), ok


# ------------------------------------------------------------------ execution engine
class Thread(object):
    __slots__ = ('r', 'pc', 'st', 'lane', 'sr', 'cta', 'warp', 'coll', 'L', 'mem')


class Warp(object):
    __slots__ = ('threads', 'cta', 'nlive', 'exited', 'present', 'fair', 'wid')


class CTA(object):
    __slots__ = ('smem', 'bars', 'nthreads', 'cid')


class _Rng(object):
    def __init__(self, seed):
        self.s = seed & M64 or 1

    def below(self, n):
        self.s ^= (self.s << 13) & M64
        self.s ^= self.s >> 7
        self.s ^= (self.s << 17) & M64
        return self.s % n

    def shuffle(self, lst):
        for i in range(len(lst) - 1, 0, -1):
            j = self.below(i + 1)
            lst[i], lst[j] = lst[j], lst[i]


FAIR_PERIOD = 16


class Engine(object):
    def __init__(self, mem, nsm=4, seed=12345, budget=400000000):
        self.mem = mem
        self.nsm = nsm
        self.rng = _Rng(seed)
        self.budget = budget
        self.executed = 0

    def launch(self, kern, grid, block, argvals):
        if len(argvals) != len(kern.params):
            raise InterpError('%s expects %d params, got %d' % (kern.name, len(kern.params), len(argvals)))
        L = {}
        for (ty, nm), v in zip(kern.params, argvals):
            L[nm] = v & WMASK[ty]
        gx, gy, gz = grid
        bx, by, bz = block
        nth = bx * by * bz
        if nth < 1 or nth > 1024:
            raise InterpError('bad block size %r' % (block,))
        warps = []
        for cz in range(gz):
            for cy in range(gy):
                for cx in range(gx):
                    cid = cx + gx * (cy + gy * cz)
                    cta = CTA()
                    cta.smem = bytearray(kern.shared_size)
                    cta.bars = {}
                    cta.nthreads = nth
                    cta.cid = cid
                    cur = None
                    for tz in range(bz):
                        for ty in range(by):
                            for tx in range(bx):
                                lin = tx + bx * (ty + by * tz)
                                th = Thread()
                                th.r = {}
                                th.pc = 0
                                th.st = RUN
                                th.lane = lin & 31
                                th.cta = cta
                                th.coll = None
                                th.L = L
                                th.mem = self.mem
                                th.sr = _SR({'tid.x': tx, 'tid.y': ty, 'tid.z': tz, 'ntid.x': bx, 'ntid.y': by,
                                         'ntid.z': bz, 'ctaid.x': cx, 'ctaid.y': cy, 'ctaid.z': cz,
                                         'nctaid.x': gx, 'nctaid.y': gy, 'nctaid.z': gz, 'laneid': lin & 31,
                                         'warpid': lin >> 5, 'smid': cid % self.nsm, 'nwarpid': 64,
                                         'nsmid': self.nsm})
                                th.sr.eng = self
                                if lin & 31 == 0:
                                    cur = Warp()
                                    cur.threads = []
                                    cur.cta = cta
                                    cur.exited = 0
                                    cur.present = 0
                                    cur.fair = 0
                                    cur.wid = len(warps)
                                    warps.append(cur)
                                th.warp = cur
                                cur.threads.append(th)
                                cur.present |= 1 << th.lane
        for w in warps:
            w.nlive = len(w.threads)
        code = kern.code
        live = list(warps)
        t0 = self.executed
        while live:
            progressed = False
            self.rng.shuffle(live)
            for w in live:
                if w.nlive and self._step(w, code, kern):
                    progressed = True
            live = [w for w in live if w.nlive]
            if live and not progressed:
                raise Deadlock(self._describe(kern, live))
            if self.executed - t0 > self.budget:
                raise BudgetExceeded('%s: more than %d thread-instructions' % (kern.name, self.budget))
        return self.executed - t0

    def _describe(self, kern, live):
        out = ['deadlock in %s:' % kern.name]
        for w in live[:6]:
            st = ['lane%d:%s@%d' % (t.lane, 'RUN WAITC WAITB EXIT'.split()[t.st], t.pc) for t in w.threads[:8]]
            out.append(' warp %d cta %d: %s' % (w.wid, w.cta.cid, ' '.join(st)))
            for t in w.threads:
                if t.st in (WAITC, WAITB) and t.pc < len(kern.code):
                    out.append('   waiting at: %s' % kern.code[t.pc].text)
                    break
        return '\n'.join(out)

    def _step(self, w, code, kern):
        run = [t for t in w.threads if t.st == RUN]
        if not run:
            return False
        pc = run[0].pc
        multi = False
        for t in run:
            if t.pc != pc:
                multi = True
                if t.pc < pc:
                    pc = t.pc
        if multi:
            w.fair += 1
            if w.fair >= FAIR_PERIOD:
                w.fair = 0
                pcs = sorted(set(t.pc for t in run))
                cand = [x for x in pcs if x != pc and code[x].kind not in ('bar', 'act')]
                if cand:
                    pc = cand[self.rng.below(len(cand))]
        group = [t for t in run if t.pc == pc]
        ins = code[pc]
        try:
            self._exec(w, ins, group, kern)
        except KeyError as e:
            raise InterpError('%s pc %d (%s): read of uninitialised register %s' % (kern.name, pc, ins.text, e))
        except InterpError as e:
            raise InterpError('%s pc %d (%s) cta %d lane %d: %s' % (kern.name, pc, ins.text, w.cta.cid,
                                                                    group[0].lane, e))
        self.executed += len(group)
        return True

    def _exec(self, w, ins, group, kern):
        if ins.guard is not None:
            act = []
            gname, gneg = ins.guard, ins.gneg
            for t in group:
                v = t.r[gname]
                if (not v) if gneg else v:
                    act.append(t)
                else:
                    t.pc += 1
            if ins.kind in ('coll', 'bar', 'act') and len(act) != len(group):
                raise InterpError('guarded collective/barrier with a divergent guard')
            group = act
            if not group:
                return
        k = ins.kind
        if k == 'alu' or k == 'mem':
            fn = ins.fn
            for t in group:
                fn(t)
                t.pc += 1
        elif k == 'branch':
            tg = ins.target
            for t in group:
                t.pc = tg
        elif k == 'nop':
            for t in group:
                t.pc += 1
        elif k == 'exit':
            for t in group:
                t.st = EXITED
                w.nlive -= 1
                w.exited |= 1 << t.lane
            self._check_coll(w)
        elif k == 'act':
            m = 0
            for t in group:
                m |= 1 << t.lane
            d = ins.coll
            for t in group:
                t.r[d] = m
                t.pc += 1
        elif k == 'coll':
            kind, mode, dn, pn, gs = ins.coll
            for t in group:
                vals = [g(t) for g in gs]
                mask = vals[-1]
                t.coll = ((kind, mode, mask), ins, vals)
                t.st = WAITC
            self._check_coll(w)
        elif k == 'bar':
            live = [t for t in w.threads if t.st != EXITED]
            if len(live) != len(group):
                raise InterpError('divergent barrier: %d of %d live threads of the warp arrived' % (len(group), len(live)))
            which, gid, gcnt = ins.coll
            cta = w.cta
            for t in group:
                bid = gid(t)
                cnt = gcnt(t) if gcnt is not None else cta.nthreads
                if bid > 15:
                    raise InterpError('barrier id %d > 15' % bid)
                b = cta.bars.get(bid)
                if b is None:
                    b = cta.bars[bid] = [0, cnt, []]
                if b[1] != cnt:
                    raise InterpError('barrier %d used with thread counts %d and %d' % (bid, b[1], cnt))
                b[0] += 1
                if which == 'sync':
                    t.st = WAITB
                    b[2].append(t)
                else:
                    t.pc += 1
                if b[0] == b[1]:
                    for x in b[2]:
                        x.st = RUN
                        x.pc += 1
                    del cta.bars[bid]
                elif b[0] > b[1]:
                    raise InterpError('barrier %d over-arrived' % bid)
        else:
            raise InterpError('unknown kind %r' % k)

    def _check_coll(self, w):
        waiting = [t for t in w.threads if t.st == WAITC]
        if not waiting:
            return
        groups = {}
        for t in waiting:
            groups.setdefault(t.coll[0], []).append(t)
        for key, ts in groups.items():
            mask = key[2]
            have = 0
            for t in ts:
                if not (mask >> t.lane) & 1:
                    raise InterpError('lane %d executes %s but is not in membermask %#x' % (t.lane, key[0], mask))
                have |= 1 << t.lane
            need = mask & w.present & ~w.exited & M32
            if need & ~have:
                continue
            self._complete(key, ts, have)

    def _complete(self, key, ts, have):
        kind, mode = key[0], key[1]
        if kind == 'shfl':
            avals = {t.lane: t.coll[2][0] for t in ts}
            res = []
            for t in ts:
                a_, b_, c_ = t.coll[2][0], t.coll[2][1], t.coll[2][2]
                j, ok = shfl_rule(mode, t.lane, b_, c_)
                if j not in avals:
                    raise InterpError('shfl: source lane %d of lane %d is not participating' % (j, t.lane))
                res.append((avals[j], ok))
            for t, (d, ok) in zip(ts, res):
                ins = t.coll[1]
                t.r[ins.coll[2]] = d
                if ins.coll[3] is not None:
                    t.r[ins.coll[3]] = ok
        elif kind == 'vote':
            bal = 0
            for t in ts:
                if t.coll[2][0]:
                    bal |= 1 << t.lane
            for t in ts:
                ins = t.coll[1]
                if mode == 'ballot':
                    v = bal
                elif mode == 'any':
                    v = bal != 0
                elif mode == 'all':
                    v = bal == have
                elif mode == 'uni':
                    v = bal == 0 or bal == have
                else:
                    raise InterpError('vote mode %s' % mode)
                t.r[ins.coll[2]] = v
        elif kind == 'match':
            vals = {t.lane: t.coll[2][0] for t in ts}
            alleq = len(set(vals.values())) == 1
            for t in ts:
                ins = t.coll[1]
                if mode == 'any':
                    mine = vals[t.lane]
                    d = 0
                    for ln, v in vals.items():
                        if v == mine:
                            d |= 1 << ln
                    t.r[ins.coll[2]] = d
                else:
                    t.r[ins.coll[2]] = have if alleq else 0
                    if ins.coll[3] is not None:
                        t.r[ins.coll[3]] = alleq
        elif kind != 'warpsync':
            raise InterpError('collective %s' % kind)
        for t in ts:
            t.coll = None
            t.st = RUN
            t.pc += 1


# ------------------------------------------------------------------ device facade used by run_gpu.py
class InterpDevice(object):
    backend = 'interp'

    def __init__(self, nsm=4, seed=12345, budget=400000000):
        self.mem = Memory()
        self.engine = Engine(self.mem, nsm=nsm, seed=seed, budget=budget)
        self.nsm = nsm
        self.info = {'name': 'PTX-subset interpreter (no GPU; NOT conformance evidence)',
                     'compute_capability': [7, 5], 'sm_count': nsm, 'backend': 'interp'}

    def alloc(self, n):
        return self.mem.alloc(n)

    def free(self, ptr):
        self.mem.free(ptr)

    def h2d(self, ptr, data):
        self.mem.write(ptr, bytes(data))

    def d2h(self, ptr, n):
        return self.mem.read(ptr, n)

    def memset32(self, ptr, value, count):
        self.mem.write(ptr, struct.pack('<I', value & M32) * count)

    def memset8(self, ptr, value, count):
        self.mem.write(ptr, bytes([value & 0xFF]) * count)

    def load_module(self, name, text):
        t0 = time.time()
        kernels = parse_module(text)
        return kernels, {'info_log': 'interp: parsed %d kernels' % len(kernels), 'error_log': '',
                         'wall_ms': (time.time() - t0) * 1000.0}

    def function(self, mod, name):
        if name not in mod:
            raise InterpError('no kernel %s' % name)
        k = mod[name]
        return k, {'num_regs': None, 'local_bytes': 0, 'shared_bytes': k.shared_size, 'max_threads': 1024}

    def launch(self, fn, grid, block, args, label='', timeout_s=None):
        t0 = time.time()
        n = self.engine.launch(fn, grid, block, [v for _, v in args])
        return {'host_ms': (time.time() - t0) * 1000.0, 'gpu_ms': None, 'thread_instructions': n}

    def sync(self, label='', timeout_s=None):
        return None

    def close(self):
        return None
