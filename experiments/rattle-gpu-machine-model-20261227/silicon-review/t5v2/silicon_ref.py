#!/usr/bin/env python3
"""silicon_ref.py -- M7 silicon conformance harness: shared deterministic definitions.

stdlib only, Python >= 3.8.  Imported by run_gpu.py (GPU host), check_results.py and
selftest.py (review host).  Contents:
  * a version-independent PRNG (splitmix64) so that every configuration is reproducible
    on any Python version;
  * test profiles ('full' for the GPU, 'mini' for the PTX interpreter);
  * per-test configuration generators (T1..T7);
  * reference semantics.  run_gpu.py uses them ONLY as the codec predictor of the compact
    transfer pack (data are stored as raw XOR prediction, and the decoded raw arrays are
    verified by sha256 on review host).  check_results.py uses its OWN independent
    re-implementations plus the proved oracles for the verdicts.
"""
import array, hashlib, json, os, re, struct, sys

M32 = 0xFFFFFFFF
M64 = 0xFFFFFFFFFFFFFFFF
SENT = 0xFFFFFFFF
HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = 'cc-gpu-machine-model.silicon.v1'
DEFAULT_SEED = 0x5111C0DE
assert array.array('I').itemsize == 4


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def u32_bytes(vals):
    a = array.array('I', vals)
    if sys.byteorder != 'little':
        a.byteswap()
    return a.tobytes()


def bytes_u32(b):
    a = array.array('I')
    a.frombytes(b)
    if sys.byteorder != 'little':
        a.byteswap()
    return a


def xor_bytes(a, b):
    if len(a) != len(b):
        raise ValueError('xor_bytes: length mismatch %d != %d' % (len(a), len(b)))
    n = len(a)
    if n == 0:
        return b''
    return (int.from_bytes(a, 'little') ^ int.from_bytes(b, 'little')).to_bytes(n, 'little')


def s32(x):
    x &= M32
    return x - (1 << 32) if x & 0x80000000 else x


class Rng(object):
    """splitmix64 -- deterministic across Python versions (no use of the random module)."""

    def __init__(self, seed):
        self.s = seed & M64

    def u64(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & M64
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def u32(self):
        return self.u64() >> 32

    def below(self, n):
        if n <= 0:
            raise ValueError('below(%r)' % n)
        lim = (1 << 64) - ((1 << 64) % n)
        while True:
            x = self.u64()
            if x < lim:
                return x % n

    def shuffle(self, lst):
        for i in range(len(lst) - 1, 0, -1):
            j = self.below(i + 1)
            lst[i], lst[j] = lst[j], lst[i]
        return lst


# ----------------------------------------------------------------------------------------
# Profiles
# ----------------------------------------------------------------------------------------
PROFILES = {
    'full': dict(
        t1_main='all', t1_main_n=32768, t1_extra_x=64, t1_extra_v=64, t1_block=256,
        t2_warps_a=1536, t2_warps_b=512, t2_block=256,
        t3_ctas=32, t3_rounds=64, t3_nchk=512, t3_named_iters=64, t3_loop_iters=32,
        t3_loop_ctas_big=8, t3_launches=3,
        t4_block=256, t4_add_ctas=64, t4_chain_n=2048, t4_minmax_ctas=16, t4_cas_ctas=64,
        t4_cas_words=64, t4_lock_ctas=64, t4_lock_iters=16, t4_lock_maxtry=1 << 18,
        t4_lockall_ctas=8, t4_lockall_block=64, t4_lockall_iters=4, t4_lockall_maxtry=1 << 18,
        t4_launches=3,
        t5_ctas_per_sm=4, t5_block=256, t5_slots=128, t5_launches=128, t5_stress_iters=512,
        t5_spin_max=4096, t5_scratch_words=1 << 20, t5_raw_launches=4, t5_transfer_raw_launches=1,
        t6_random_programs=16, t6_ctas=8, t6_block=256,
        t7_configs='full'),
    'mini': dict(
        t1_main='sample', t1_main_n=40, t1_extra_x=3, t1_extra_v=3, t1_block=64,
        t2_warps_a=36, t2_warps_b=12, t2_block=64,
        t3_ctas=2, t3_rounds=3, t3_nchk=8, t3_named_iters=3, t3_loop_iters=3,
        t3_loop_ctas_big=1, t3_launches=2,
        t4_block=64, t4_add_ctas=4, t4_chain_n=96, t4_minmax_ctas=2, t4_cas_ctas=4,
        t4_cas_words=8, t4_lock_ctas=2, t4_lock_iters=2, t4_lock_maxtry=3000,
        t4_lockall_ctas=1, t4_lockall_block=64, t4_lockall_iters=2, t4_lockall_maxtry=40000,
        t4_launches=2,
        t5_ctas_per_sm=2, t5_block=64, t5_slots=8, t5_launches=2, t5_stress_iters=3,
        t5_spin_max=48, t5_scratch_words=1024, t5_raw_launches=2, t5_transfer_raw_launches=1,
        t6_random_programs=4, t6_ctas=1, t6_block=64,
        t7_configs='mini'),
}
TESTS = ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']


def profile(name):
    return dict(PROFILES[name])


def subseed(seed, tag):
    return Rng((seed * 0x100000001B3) ^ tag).u64()


# ----------------------------------------------------------------------------------------
# T1 shfl.sync
# ----------------------------------------------------------------------------------------
SHFL_MODES = ['up', 'down', 'bfly', 'idx']


def shfl_src(mode, lane, b, c):
    """shared/SHFL_SPEC.md: returns j | pval << 5."""
    bval = b & 31
    cval = c & 31
    seg = (c >> 8) & 31
    nseg = (~seg) & 31
    maxl = (lane & seg) | (cval & nseg)
    minl = lane & seg
    if mode == 0:
        j = lane - bval
        p = j >= maxl
    elif mode == 1:
        j = lane + bval
        p = j <= maxl
    elif mode == 2:
        j = lane ^ bval
        p = j <= maxl
    elif mode == 3:
        j = minl | (bval & nseg)
        p = j <= maxl
    else:
        raise ValueError(mode)
    if not p:
        j = lane
    return j | (int(p) << 5)


def t1_salt(mode):
    return (0xA5 << 24) | (mode << 21)


T1_EDGE = [(0, 0, 0), (0, 31, 0), (1, 31, 0), (31, 31, 0), (1, 15, 16), (5, 31, 24), (3, 7, 24),
           (16, 31, 0), (2, 0, 0), (31, 0, 31), (7, 3, 28), (1, 31, 31), (1, 0, 16), (8, 31, 30)]


def t1_main_ws(prof):
    if prof['t1_main'] == 'all':
        return list(range(32768))
    rng = Rng(0x7115A3)
    ws = [(b << 10) | (cv << 5) | sg for (b, cv, sg) in T1_EDGE]
    seen = set(ws)
    while len(ws) < prof['t1_main_n']:
        w = rng.below(32768)
        if w not in seen:
            seen.add(w)
            ws.append(w)
    return ws


def t1_warps(prof, mode, seed):
    """Per-warp descriptors: ('m', w, b, c) main sweep (b, c uniform), ('x', e, b, c) random
    uniform 32-bit b and c (unused bits set), ('v', e, [b per lane], c) per-lane random b."""
    out = []
    for w in t1_main_ws(prof):
        out.append(('m', w, w >> 10, ((w >> 5) & 31) | ((w & 31) << 8)))
    rng = Rng(subseed(seed, 0x1100 + mode))
    for e in range(prof['t1_extra_x']):
        out.append(('x', e, rng.u32(), rng.u32()))
    for e in range(prof['t1_extra_v']):
        bl = [rng.u32() for _ in range(32)]
        out.append(('v', e, bl, rng.u32()))
    return out


def t1_lane_b(wd, lane):
    return wd[2][lane] if wd[0] == 'v' else wd[2]


def t1_params_bytes(warps):
    parts = []
    for wd in warps:
        if wd[0] == 'v':
            parts.append(b''.join(struct.pack('<II', bl, wd[3]) for bl in wd[2]))
        else:
            parts.append(struct.pack('<II', wd[2], wd[3]) * 32)
    return b''.join(parts)


def t1_predict(warps, mode):
    """Codec predictor: raw d (u32/lane) and p (u8/lane) predicted by the SHFL_SPEC rule."""
    salt = t1_salt(mode)
    d = array.array('I')
    p = bytearray()
    for wi, wd in enumerate(warps):
        base = salt ^ (wi << 5)
        c = wd[3]
        if wd[0] == 'v':
            codes = [shfl_src(mode, lane, wd[2][lane], c) for lane in range(32)]
        else:
            b = wd[2]
            codes = [shfl_src(mode, lane, b, c) for lane in range(32)]
        d.extend([base ^ (k & 31) for k in codes])
        p.extend([k >> 5 for k in codes])
    if sys.byteorder != 'little':
        d.byteswap()
    return d.tobytes(), bytes(p)


# ----------------------------------------------------------------------------------------
# T2 vote / ballot / activemask / match under divergence
# ----------------------------------------------------------------------------------------
# Per-warp configuration (8 u32): at, ae, ex, mt, me, P, flags, 0
#   at: lanes that run the THEN block (vote/match with membermask mt)
#   ae: lanes that run the ELSE block (membermask me)
#   ex: lanes that execute `exit` at the start (they write a marker first)
#   other lanes: idle (write a marker, return)
#   A_then subset mt subset (at | ex); A_else subset me subset (ae | ex)
#   P: per-lane predicate bits; flags bit0/bit1: bar.warp.sync mt/me before activemask
#      (only allowed when the mask contains no exited lane)
# Per-lane record (8 u32): ballot(p), ballot(!p), activemask, match.any(v), match.all(v).d,
#   predicate flags (any | all<<1 | uni<<2 | any(!p)<<3 | all(!p)<<4 | match.all.p<<5),
#   %laneid, path marker (0x100 then, 0x200 else, 0xD00 idle, 0xE00 exited).
T2_STRUCT_MASKS = [0x55555555, 0xAAAAAAAA, 0x0000FFFF, 0xFFFF0000, 0x00FF00FF, 0xFF00FF00,
                   0x0F0F0F0F, 0xF0F0F0F0, 0x80000001, 0x7FFFFFFE, 0x00000001, 0x80000000,
                   0x11111111, 0x88888888, 0xFFFFFFFE, 0x7FFFFFFF, 0x00010000, 0x0000F000]
MARK_THEN, MARK_ELSE, MARK_IDLE, MARK_EXIT = 0x100, 0x200, 0xD00, 0xE00


def _t2_mask(rng, kind):
    if kind == 0:
        return rng.u32()
    if kind == 1:
        m = 0
        for _ in range(1 + rng.below(3)):
            m |= 1 << rng.below(32)
        return m
    if kind == 2:
        m = M32
        for _ in range(1 + rng.below(3)):
            m &= ~(1 << rng.below(32))
        return m & M32
    return T2_STRUCT_MASKS[rng.below(len(T2_STRUCT_MASKS))]


def _t2_values(rng, vk):
    if vk == 0:
        v = rng.u32()
        return [v] * 32
    if vk == 1:
        s = rng.u32()
        return [(s ^ (l * 0x9E3779B1)) & M32 for l in range(32)]
    if vk == 2:
        a = rng.u32()
        b = a ^ (1 + rng.below(M32))
        return [a if l % 2 else b for l in range(32)]
    if vk == 3:
        base = rng.u32()
        return [(base + l % 3) & M32 for l in range(32)]
    if vk == 4:
        base = rng.u32()
        return [base ^ (l >> 3) for l in range(32)]
    if vk == 5:
        a = rng.u32()
        return [a if rng.below(2) else a ^ 0x80000000 for _ in range(32)]
    if vk == 6:
        al = [rng.u32() for _ in range(4)]
        return [al[rng.below(4)] for _ in range(32)]
    v = rng.u32()
    o = rng.below(32)
    bit = 1 << rng.below(32)
    return [v ^ bit if l == o else v for l in range(32)]


def t2_warps(prof, seed):
    rng = Rng(subseed(seed, 0x7200))
    cfgs = []
    for w in range(prof['t2_warps_a']):
        fam = w % 6
        if fam == 0:
            at, ae = M32, 0
        elif fam == 1:
            at = _t2_mask(rng, rng.below(4))
            ae = ~at & M32
        elif fam == 2:
            at = _t2_mask(rng, rng.below(4))
            ae = 0
        elif fam == 3:
            at = 1 << rng.below(32)
            ae = M32 ^ at
        elif fam == 4:
            at = T2_STRUCT_MASKS[(w // 6) % len(T2_STRUCT_MASKS)]
            ae = ~at & M32 & _t2_mask(rng, 0)
        else:
            ae = _t2_mask(rng, rng.below(4))
            at = ~ae & M32 & _t2_mask(rng, 2)
        P = [rng.u32(), 0, M32, at, ~at & M32, ae, _t2_mask(rng, 1), _t2_mask(rng, 2)][rng.below(8)]
        cfgs.append(dict(at=at, ae=ae, ex=0, mt=at, me=ae, P=P, flags=rng.below(4), vk=w % 8))
    for w in range(prof['t2_warps_b']):
        k = w % 4
        if k == 0:
            ex = _t2_mask(rng, rng.below(4))
            if ex == M32:
                ex = M32 ^ 1
            at, ae, mt, me = ~ex & M32, 0, M32, 0
        elif k == 1:
            at = 1 << rng.below(32)
            ex, ae, mt, me = M32 ^ at, 0, M32, 0
        else:
            ex = at = ae = 0
            for lane in range(32):
                r = rng.below(4)
                if r == 0:
                    ex |= 1 << lane
                elif r == 1:
                    at |= 1 << lane
                elif r == 2:
                    ae |= 1 << lane
            mt = at | (ex & rng.u32())
            me = ae | (ex & rng.u32())
        P = rng.u32() if rng.below(2) else [0, M32, at][rng.below(3)]
        flags = 0
        if (mt & ex) == 0 and rng.below(2):
            flags |= 1
        if (me & ex) == 0 and rng.below(2):
            flags |= 2
        cfgs.append(dict(at=at, ae=ae, ex=ex, mt=mt, me=me, P=P, flags=flags, vk=w % 8))
    vals = [_t2_values(rng, c['vk']) for c in cfgs]
    for c in cfgs:   # structural invariants (also re-checked by the checker)
        assert c['at'] & c['ae'] == 0 and c['at'] & c['ex'] == 0 and c['ae'] & c['ex'] == 0
        assert c['at'] & ~c['mt'] & M32 == 0 and c['mt'] & ~(c['at'] | c['ex']) & M32 == 0
        assert c['ae'] & ~c['me'] & M32 == 0 and c['me'] & ~(c['ae'] | c['ex']) & M32 == 0
        assert not (c['flags'] & 1) or c['mt'] & c['ex'] == 0
        assert not (c['flags'] & 2) or c['me'] & c['ex'] == 0
    return cfgs, vals


def t2_cfg_bytes(cfgs):
    return b''.join(struct.pack('<8I', c['at'], c['ae'], c['ex'], c['mt'], c['me'], c['P'], c['flags'], 0)
                    for c in cfgs)


def t2_val_bytes(vals):
    return b''.join(u32_bytes(v) for v in vals)


def t2_predict(cfgs, vals):
    """Codec predictor for the raw 8-word-per-lane records (activemask predicted = S)."""
    out = array.array('I')
    for c, V in zip(cfgs, vals):
        for lane in range(32):
            bit = 1 << lane
            if c['ex'] & bit:
                out.extend([SENT] * 6 + [lane, MARK_EXIT])
                continue
            if c['at'] & bit:
                S, mark = c['mt'] & ~c['ex'] & M32, MARK_THEN
            elif c['ae'] & bit:
                S, mark = c['me'] & ~c['ex'] & M32, MARK_ELSE
            else:
                out.extend([SENT] * 6 + [lane, MARK_IDLE])
                continue
            P = c['P']
            bal = P & S
            nbal = ~P & S & M32
            lanes = [k for k in range(32) if S >> k & 1]
            mine = V[lane]
            many = 0
            for k in lanes:
                if V[k] == mine:
                    many |= 1 << k
            alleq = all(V[k] == mine for k in lanes)
            fl = (int(bal != 0) | int(bal == S) << 1 | int(bal == 0 or bal == S) << 2
                  | int(nbal != 0) << 3 | int(nbal == S) << 4 | int(alleq) << 5)
            out.extend([bal, nbal, S, many, S if alleq else 0, fl, lane, mark])
    if sys.byteorder != 'little':
        out.byteswap()
    return out.tobytes()


# ----------------------------------------------------------------------------------------
# T3 barriers
# ----------------------------------------------------------------------------------------
def t3_hash(seed, a, b, c):
    x = (seed ^ ((a * 0x9E3779B1) & M32) ^ ((b * 0x85EBCA77) & M32) ^ ((c * 0xC2B2AE3D) & M32)) & M32
    x ^= x >> 16
    x = (x * 0x7FEB352D) & M32
    x ^= x >> 15
    x = (x * 0x846CA68B) & M32
    x ^= x >> 16
    return x


def t3_plan(prof, seed):
    return dict(
        ctas=prof['t3_ctas'], rounds=prof['t3_rounds'], nchk=prof['t3_nchk'],
        named_iters=prof['t3_named_iters'], loop_iters=prof['t3_loop_iters'],
        loop_ctas_big=prof['t3_loop_ctas_big'], launches=prof['t3_launches'],
        seed_pc=subseed(seed, 0x7301) & M32, seed_nm=subseed(seed, 0x7302) & M32,
        seed_lp=subseed(seed, 0x7303) & M32, seed_scan=subseed(seed, 0x7304) & M32)


def t3_scan_inputs(plan):
    rng = Rng(plan['seed_scan'])
    return [rng.u32() for _ in range(plan['ctas'] * 256)]


def t3_predict_pc(plan):
    """t3_prodcons: 256 threads/CTA; producers (tid<128): [0,0,R,1]; consumers: [0,sum,R,2]."""
    R, nchk, seed = plan['rounds'], plan['nchk'], plan['seed_pc']
    out = array.array('I')
    for cta in range(plan['ctas']):
        table = [[t3_hash(seed, cta, r, idx) for idx in range(512)] for r in range(R)]
        full_sum = sum(sum(row) for row in table) & M32
        for tid in range(256):
            if tid < 128:
                out.extend([0, 0, R, 1])
            else:
                q = tid - 128
                if nchk == 512:
                    cs = full_sum
                else:
                    cs = 0
                    for r in range(R):
                        row = table[r]
                        for i in range(nchk):
                            cs += row[(q + 13 * i) & 511]
                    cs &= M32
                out.extend([0, cs, R, 2])
    return out.tobytes()


def t3_predict_named(plan):
    iters, seed = plan['named_iters'], plan['seed_nm']
    out = array.array('I')
    for cta in range(plan['ctas']):
        table = [[t3_hash(seed, cta, it, i) for i in range(256)] for it in range(iters)]
        for tid in range(256):
            g = tid >> 7
            local = tid & 127
            cs = 0
            for it in range(iters):
                cs += table[it][(g << 7) + ((local + 1 + 7 * it) & 127)]
            out.extend([0, cs & M32, iters, g])
    return out.tobytes()


def t3_predict_loop(plan, ntid, ctas):
    iters, seed = plan['loop_iters'], plan['seed_lp']
    out = array.array('I')
    for cta in range(ctas):
        table = [[t3_hash(seed, cta, it, i) for i in range(ntid)] for it in range(iters)]
        for tid in range(ntid):
            cs = 0
            for it in range(iters):
                cs += table[it][(tid + 1 + 97 * it) % ntid]
            out.extend([0, cs & M32, iters, 0])
    return out.tobytes()


def t3_predict_scan(plan):
    xs = t3_scan_inputs(plan)
    scan = array.array('I')
    tot = array.array('I')
    for cta in range(plan['ctas']):
        acc = 0
        for tid in range(256):
            acc = (acc + xs[cta * 256 + tid]) & M32
            scan.append(acc)
        tot.append(acc)
    return scan.tobytes(), tot.tobytes()


# ----------------------------------------------------------------------------------------
# T4 atomics
# ----------------------------------------------------------------------------------------
T4_CHAIN_INIT = 0xE0000000


def t4_plan(prof, seed):
    B = prof['t4_block']
    p = dict(block=B, add_n=prof['t4_add_ctas'] * B, chain_n=prof['t4_chain_n'],
             minmax_n=prof['t4_minmax_ctas'] * B, cas_n=prof['t4_cas_ctas'] * B,
             cas_words=prof['t4_cas_words'], lock_ctas=prof['t4_lock_ctas'],
             lock_iters=prof['t4_lock_iters'], lock_maxtry=prof['t4_lock_maxtry'],
             lockall_ctas=prof['t4_lockall_ctas'], lockall_block=prof['t4_lockall_block'],
             lockall_iters=prof['t4_lockall_iters'], lockall_maxtry=prof['t4_lockall_maxtry'],
             launches=prof['t4_launches'])
    assert p['chain_n'] <= p['add_n']
    rng = Rng(subseed(seed, 0x7400))
    p['chain_v'] = [(rng.u32() & 0xFFFF) | 1 for _ in range(p['chain_n'])]
    p['mm_v'] = [rng.u32() for _ in range(p['minmax_n'])]
    return p


T4_MM_INIT = [0x00000000, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF]   # max.u32, min.u32, max.s32, min.s32


# ----------------------------------------------------------------------------------------
# T5 litmus
# ----------------------------------------------------------------------------------------
_LIT_ST = re.compile(r'st\.(rlx|rel)\s+([xy])=(\d+)$')
_LIT_LD = re.compile(r'(r[0-3])=ld\.(rlx|acq)\s+([xy])$')
_LIT_F = re.compile(r'F\.(ar|sc)$')
_LIT_OREG = re.compile(r'(r[0-3])==(\d+)$')
_LIT_OFIN = re.compile(r'final ([xy])==(\d+)$')


def litmus_parse_thread(s):
    ops = []
    for part in s.split(';'):
        part = part.strip()
        if not part:
            continue
        m = _LIT_ST.match(part)
        if m:
            ops.append(('st', m.group(1), m.group(2), int(m.group(3))))
            continue
        m = _LIT_LD.match(part)
        if m:
            ops.append(('ld', m.group(2), m.group(3), int(m.group(1)[1])))
            continue
        m = _LIT_F.match(part)
        if m:
            ops.append(('fence', m.group(1)))
            continue
        raise ValueError('cannot parse litmus op %r' % part)
    return ops


def litmus_parse_obs(s):
    m = _LIT_OREG.match(s.strip())
    if m:
        return ('reg', int(m.group(1)[1]), int(m.group(2)))
    m = _LIT_OFIN.match(s.strip())
    if m:
        return ('final', m.group(1), int(m.group(2)))
    raise ValueError('cannot parse observable %r' % s)


def litmus_load(path=None):
    path = path or os.path.join(HERE, 'litmus_catalogue.json')
    with open(path, 'rb') as f:
        raw = f.read()
    cat = json.loads(raw.decode('utf-8'))
    tests = []
    for t in cat['tests']:
        threads = [litmus_parse_thread(s) for s in t['threads']]
        obs = [litmus_parse_obs(o) for o in t['observables']]
        tests.append(dict(id=int(t['id']), name=t['name'], threads=threads, obs=obs,
                          weak_code=int(t['weak_code']), expected=t['expected_weak_verdict'],
                          src=t))
    return tests, sha256(raw)


def t5_layout(prof, nsm, R):
    G = nsm * prof['t5_ctas_per_sm']
    T = prof['t5_block']
    S = prof['t5_slots']
    assert T & (T - 1) == 0 and S <= T and R >= 1
    gsz = G // R
    assert gsz >= 1, 'not enough CTAs for an inter-CTA litmus test'
    return dict(G=G, T=T, S=S, R=R, gsz=gsz, Gt=gsz * R, N=S * gsz)


def t5_launch_seed(seed, test_id, launch):
    return subseed(seed, 0x75000000 + test_id * 65536 + launch)


def t5_assign(lay, seed):
    """Randomized inter-CTA placement: role r of instance i runs in CTA pi[(r*gsz+q+rot_s) % Gt]
    at thread (a_c*s + b_c) % T; the R roles of an instance are always in R distinct CTAs."""
    G, T, S, R, gsz, Gt = lay['G'], lay['T'], lay['S'], lay['R'], lay['gsz'], lay['Gt']
    rng = Rng(seed)
    pi = rng.shuffle(list(range(Gt)))
    rot = [rng.below(Gt) for _ in range(S)]
    a = [2 * rng.below(T // 2) + 1 for _ in range(G)]
    b = [rng.below(T) for _ in range(G)]
    assign = array.array('I', [SENT]) * (G * T)
    for s in range(S):
        rs = rot[s]
        for q in range(gsz):
            i = s * gsz + q
            for r in range(R):
                c = pi[(r * gsz + q + rs) % Gt]
                assign[c * T + (a[c] * s + b[c]) % T] = (i << 2) | r
    return assign


def litmus_written(test):
    w = {'x': set(), 'y': set()}
    for th in test['threads']:
        for op in th:
            if op[0] == 'st':
                w[op[2]].add(op[3])
    return w


def litmus_regs(test):
    regs = set()
    for th in test['threads']:
        for op in th:
            if op[0] == 'ld':
                regs.add(op[3])
    return regs


def litmus_key_code(test, key):
    """key = (r0, r1, r2, r3, final x, final y) as small ints (255 = missing/clamped).
    Returns the outcome code, or None if the instance is invalid."""
    w = litmus_written(test)
    regs = litmus_regs(test)
    for th in test['threads']:
        for op in th:
            if op[0] == 'ld':
                v = key[op[3]]
                if v != 0 and v not in w[op[2]]:
                    return None
    for k in range(4):
        if k not in regs and key[k] != 0xFF:
            return None
    for loc, idx in (('x', 4), ('y', 5)):
        v = key[idx]
        if w[loc]:
            if v not in w[loc]:
                return None
        elif v != 0:
            return None
    code = 0
    for i, o in enumerate(test['obs']):
        val = key[o[1]] if o[0] == 'reg' else key[4 if o[1] == 'x' else 5]
        if val == o[2]:
            code |= 1 << i
    return code


# ----------------------------------------------------------------------------------------
# T6 structured divergent programs (AST, reference interpreter, generator)
# ----------------------------------------------------------------------------------------
T6_NV = 6
T6_BINOPS = ['add', 'sub', 'mul', 'xor', 'and', 'or']
T6_SHOPS = ['shl', 'shr', 'rotl']
T6_CMPOPS = ['eq', 'ne', 'ltu', 'leu', 'gtu', 'lts']
T6_MARK = 0xC0DE


def t6_init(x, lane):
    return [x & M32, lane, (x ^ 0x9E3779B9) & M32, 0, (lane * 0x01000193) & M32, 0x12345678]


def t6_eval(e, v, x, lane):
    k = e[0]
    if k == 'v':
        return v[e[1]]
    if k == 'c':
        return e[1]
    if k == 'x':
        return x
    if k == 'lane':
        return lane
    if k == 'bin':
        a = t6_eval(e[2], v, x, lane)
        b = t6_eval(e[3], v, x, lane)
        op = e[1]
        if op == 'add':
            return (a + b) & M32
        if op == 'sub':
            return (a - b) & M32
        if op == 'mul':
            return (a * b) & M32
        if op == 'xor':
            return a ^ b
        if op == 'and':
            return a & b
        if op == 'or':
            return a | b
    if k == 'sh':
        a = t6_eval(e[2], v, x, lane)
        s = e[3]
        if e[1] == 'shl':
            return (a << s) & M32
        if e[1] == 'shr':
            return a >> s
        if e[1] == 'rotl':
            return ((a << s) | (a >> (32 - s))) & M32
    raise ValueError('bad expr %r' % (e,))


def t6_cond(c, v, x, lane):
    k = c[0]
    if k == 'bit':
        return (t6_eval(c[1], v, x, lane) >> c[2]) & 1 == 1
    if k == 'not':
        return not t6_cond(c[1], v, x, lane)
    if k == 'cmp':
        a = t6_eval(c[2], v, x, lane)
        b = t6_eval(c[3], v, x, lane)
        op = c[1]
        if op == 'eq':
            return a == b
        if op == 'ne':
            return a != b
        if op == 'ltu':
            return a < b
        if op == 'leu':
            return a <= b
        if op == 'gtu':
            return a > b
        if op == 'lts':
            return s32(a) < s32(b)
    raise ValueError('bad cond %r' % (c,))


def t6_exec(stmts, v, x, lane):
    for s in stmts:
        k = s[0]
        if k == 'set':
            v[s[1]] = t6_eval(s[2], v, x, lane)
        elif k == 'if':
            r = t6_exec(s[2] if t6_cond(s[1], v, x, lane) else s[3], v, x, lane)
            if r is not None:
                return r
        elif k == 'while':
            g = 0
            while True:
                if not t6_cond(s[1], v, x, lane):
                    break
                if g >= s[3]:
                    break
                r = t6_exec(s[2], v, x, lane)
                if r == 'break':
                    break
                g += 1
        elif k == 'break':
            return 'break'
        elif k == 'continue':
            return 'continue'
        else:
            raise ValueError('bad stmt %r' % (s,))
    return None


def t6_run_thread(prog, x, lane):
    v = t6_init(x, lane)
    r = t6_exec(prog, v, x, lane)
    if r is not None:
        raise ValueError('break/continue outside a loop')
    return v


def _t6_expr(rng, d):
    k = rng.below(10) if d > 0 else rng.below(4)
    if k == 0:
        return ('x',)
    if k == 1:
        return ('lane',)
    if k == 2:
        return ('c', rng.u32() if rng.below(2) else rng.below(16))
    if k <= 4:
        return ('v', rng.below(T6_NV))
    if k <= 7:
        return ('bin', T6_BINOPS[rng.below(6)], _t6_expr(rng, d - 1), _t6_expr(rng, d - 1))
    return ('sh', T6_SHOPS[rng.below(3)], _t6_expr(rng, d - 1), 1 + rng.below(31))


def _t6_cond(rng):
    k = rng.below(5)
    if k == 0:
        return ('bit', _t6_expr(rng, 1), rng.below(32))
    if k == 1:
        return ('cmp', T6_CMPOPS[rng.below(6)], _t6_expr(rng, 1), _t6_expr(rng, 1))
    if k == 2:
        return ('not', ('bit', ('v', rng.below(T6_NV)), rng.below(8)))
    if k == 3:
        return ('bit', ('lane',), rng.below(5))
    return ('cmp', 'ltu', ('bin', 'and', ('v', rng.below(T6_NV)), ('c', 15)), ('c', rng.below(16)))


def _t6_block(rng, depth, loops, in_loop, n):
    out = []
    for _ in range(n):
        k = rng.below(12)
        if depth > 0 and k < 3:
            out.append(('if', _t6_cond(rng), _t6_block(rng, depth - 1, loops, in_loop, 1 + rng.below(3)),
                        _t6_block(rng, depth - 1, loops, in_loop, rng.below(3))))
        elif depth > 0 and loops > 0 and k < 5:
            out.append(('while', _t6_cond(rng), _t6_block(rng, depth - 1, loops - 1, True, 1 + rng.below(3)),
                        1 + rng.below(6)))
        elif in_loop and k == 5:
            out.append(('if', _t6_cond(rng), [('break',) if rng.below(2) else ('continue',)], []))
        else:
            out.append(('set', rng.below(T6_NV), _t6_expr(rng, 2)))
    return out


def _V(i):
    return ('v', i)


def _C(c):
    return ('c', c)


def _B(op, a, b):
    return ('bin', op, a, b)


T6_HAND = [
    ('h1_nested_if', [
        ('if', ('bit', ('x',), 0),
         [('set', 2, _B('add', _V(2), _C(0x1111))),
          ('if', ('bit', ('x',), 1),
           [('set', 3, _B('xor', _V(3), ('x',))),
            ('if', ('bit', ('lane',), 2),
             [('set', 0, ('sh', 'rotl', _V(0), 5))],
             [('set', 0, _B('mul', _V(0), _C(0x2545F491)))])],
           [('set', 3, _B('sub', _V(3), ('lane',)))])],
         [('if', ('cmp', 'ltu', _B('and', ('x',), _C(255)), _C(100)),
           [('set', 1, _B('or', _V(1), _C(0x80000000)))],
           [('set', 1, _B('and', _V(1), ('x',)))])]),
        ('set', 0, _B('add', _V(0), _V(1)))]),
    ('h2_while_break', [
        ('set', 3, _B('and', ('x',), _C(15))),
        ('while', ('cmp', 'ne', _V(3), _C(0)),
         [('set', 0, _B('add', _B('mul', _V(0), _C(3)), _V(3))),
          ('if', ('bit', _V(0), 4),
           [('set', 2, _B('xor', _V(2), ('sh', 'shr', ('x',), 3)))],
           [('set', 2, _B('add', _V(2), _C(7)))]),
          ('if', ('cmp', 'eq', _B('and', _V(0), _C(7)), _C(5)), [('break',)], []),
          ('set', 3, _B('sub', _V(3), _C(1)))], 16)]),
    ('h3_continue', [
        ('set', 3, _C(0)),
        ('while', ('cmp', 'ltu', _V(3), _C(12)),
         [('set', 3, _B('add', _V(3), _C(1))),
          ('if', ('bit', _B('xor', ('x',), _V(3)), 0), [('continue',)], []),
          ('set', 0, _B('xor', ('sh', 'rotl', _V(0), 3), _V(3))),
          ('if', ('cmp', 'gtu', _V(3), ('lane',)), [('break',)], [])], 12)]),
    ('h4_nested_loops', [
        ('set', 3, _C(0)),
        ('while', ('cmp', 'ltu', _V(3), _B('and', ('lane',), _C(7))),
         [('set', 4, _C(0)),
          ('while', ('cmp', 'ltu', _V(4), _B('and', ('x',), _C(3))),
           [('set', 0, _B('add', _V(0), _B('mul', _V(3), _V(4)))),
            ('set', 4, _B('add', _V(4), _C(1)))], 4),
          ('set', 2, _B('xor', _V(2), ('sh', 'shl', _V(0), 1))),
          ('set', 3, _B('add', _V(3), _C(1)))], 8)]),
]


def _t6_trace(stmts, v, x, lane, path):
    for s in stmts:
        k = s[0]
        if k == 'set':
            v[s[1]] = t6_eval(s[2], v, x, lane)
        elif k == 'if':
            c = t6_cond(s[1], v, x, lane)
            path.append(int(c))
            r = _t6_trace(s[2] if c else s[3], v, x, lane, path)
            if r is not None:
                return r
        elif k == 'while':
            g = 0
            while t6_cond(s[1], v, x, lane) and g < s[3]:
                r = _t6_trace(s[2], v, x, lane, path)
                if r == 'break':
                    break
                g += 1
            path.append(100 + g)
        else:
            return s[0]
    return None


def t6_divergent_warp_fraction(prog, nwarps=8):
    """Fraction of probe warps (same input distribution as t6_inputs) whose lanes take different paths."""
    rng = Rng(0x76D1)
    div = 0
    for w in range(nwarps):
        sigs = set()
        for lane in range(32):
            x = rng.u32() if w % 2 == 0 else ((lane * 0x11111111) ^ (w * 0x01010101)) & M32
            path = []
            _t6_trace(prog, t6_init(x, lane), x, lane, path)
            sigs.add(tuple(path))
        div += len(sigs) > 1
    return div / float(nwarps)


def t6_programs(prof, seed):
    """4 hand-written programs + random structured programs; a random candidate is kept only if its lanes
    take different control paths in at least half of the probe warps (so every program really diverges)."""
    progs = list(T6_HAND)
    rng = Rng(subseed(seed, 0x7660))
    cand = 0
    while len(progs) < len(T6_HAND) + prof['t6_random_programs']:
        cand += 1
        if cand > 500:
            raise RuntimeError('T6 program generator: not enough divergent candidates')
        body = _t6_block(rng, 3, 2, False, 3 + rng.below(4))
        body.append(('set', 0, _B('xor', _V(0), ('sh', 'rotl', _V(5), 7))))
        body.append(('set', 1, _B('add', _V(1), _B('mul', _V(4), _C(0x9E3779B1)))))
        if t6_divergent_warp_fraction(body) >= 0.5:
            progs.append(('rand%02d' % (len(progs) - len(T6_HAND)), body))
    return progs


def t6_inputs(prof, seed, pi):
    rng = Rng(subseed(seed, 0x7600 + pi))
    n = prof['t6_ctas'] * prof['t6_block']
    xs = []
    for g in range(n):
        w = g >> 5
        lane = g & 31
        if w % 2 == 0:
            xs.append(rng.u32())
        else:
            xs.append(((lane * 0x11111111) ^ (w * 0x01010101) ^ (pi * 0x1F)) & M32)
    return xs


def t6_predict(prog, xs):
    """Per thread 8 u32: v0 v1 v2 v3 ballot v4 v5 0xC0DE (ballot = warp ballot of parity bit)."""
    out = array.array('I')
    n = len(xs)
    assert n % 32 == 0
    for w0 in range(0, n, 32):
        res = [t6_run_thread(prog, xs[w0 + l], l) for l in range(32)]
        bal = 0
        for l, v in enumerate(res):
            if (v[0] ^ v[1] ^ v[2] ^ v[3] ^ v[4] ^ v[5]) & 1:
                bal |= 1 << l
        for v in res:
            out.extend([v[0], v[1], v[2], v[3], bal, v[4], v[5], T6_MARK])
    return out.tobytes()


# ----------------------------------------------------------------------------------------
# T7 special registers
# ----------------------------------------------------------------------------------------
T7_FULL = [((3, 5, 7), (5, 7, 3)), ((1, 1, 1), (1, 1, 1)), ((2, 3, 1), (33, 1, 1)),
           ((7, 1, 3), (1, 9, 7)), ((1, 2, 65), (3, 3, 3)), ((5, 3, 2), (31, 1, 33)),
           ((1, 300, 1), (1, 1, 1)), ((37, 1, 1), (1, 1, 64)), ((2, 2, 2), (32, 32, 1)),
           ((1, 1, 1000), (1, 1, 1)), ((70000, 1, 1), (1, 1, 1)), ((3, 1, 1), (1024, 1, 1)),
           ((2, 7, 3), (7, 1, 5))]
T7_MINI = [((2, 3, 1), (5, 7, 3)), ((1, 1, 1), (1, 1, 1)), ((2, 1, 1), (33, 1, 1)),
           ((1, 2, 3), (3, 3, 3)), ((3, 1, 1), (1, 9, 7))]
T7_WORDS = 16


def t7_configs(prof):
    return T7_FULL if prof['t7_configs'] == 'full' else T7_MINI


def t7_total(cfg):
    (gx, gy, gz), (bx, by, bz) = cfg
    return gx * gy * gz * bx * by * bz


def t7_predict(cfg):
    """16 u32 per slot; words 13..15 (warpid, smid, nsmid<<16|nwarpid) predicted 0."""
    (gx, gy, gz), (bx, by, bz) = cfg
    tpc = bx * by * bz
    out = array.array('I')
    for c in range(gx * gy * gz):
        cx, cy, cz = c % gx, (c // gx) % gy, c // (gx * gy)
        for t in range(tpc):
            out.extend([t % bx, (t // bx) % by, t // (bx * by), bx, by, bz, cx, cy, cz, gx, gy, gz,
                        t % 32, 0, 0, 0])
    return out.tobytes(), u32_bytes([0, gx * gy * gz * tpc, 0, 0])


# ----------------------------------------------------------------------------------------
# codec predictor dispatch (used by run_gpu.py --pack and by check_results.py to decode)
# ----------------------------------------------------------------------------------------
_PRED_CACHE = {}


def predict(spec, prof_name, seed):
    """Deterministic predicted raw bytes for a raw array described by spec (see run_gpu.py)."""
    key = (json.dumps(spec, sort_keys=True), prof_name, seed)
    if key in _PRED_CACHE:
        return _PRED_CACHE[key]
    prof = profile(prof_name)
    k = spec['kind']
    if k in ('t1_d', 't1_p'):
        m = spec['mode']
        d, p = t1_predict(t1_warps(prof, m, seed), m)
        _PRED_CACHE[(json.dumps({'kind': 't1_d', 'mode': m}, sort_keys=True), prof_name, seed)] = d
        _PRED_CACHE[(json.dumps({'kind': 't1_p', 'mode': m}, sort_keys=True), prof_name, seed)] = p
        return _PRED_CACHE[key]
    if k == 't2':
        cfgs, vals = t2_warps(prof, seed)
        na = prof['t2_warps_a']
        if spec['part'] == 'a':
            out = t2_predict(cfgs[:na], vals[:na])
        else:
            out = t2_predict(cfgs[na:], vals[na:])
    elif k in ('t3_pc', 't3_nm', 't3_lp', 't3_scan', 't3_tot'):
        plan = t3_plan(prof, seed)
        if k == 't3_pc':
            out = t3_predict_pc(plan)
        elif k == 't3_nm':
            out = t3_predict_named(plan)
        elif k == 't3_lp':
            out = t3_predict_loop(plan, spec['ntid'], spec['ctas'])
        else:
            sc, tot = t3_predict_scan(plan)
            out = sc if k == 't3_scan' else tot
    elif k == 't6':
        progs = t6_programs(prof, seed)
        out = t6_predict(progs[spec['prog']][1], t6_inputs(prof, seed, spec['prog']))
    elif k in ('t7', 't7_ctr'):
        rec, ctr = t7_predict(t7_configs(prof)[spec['cfg']])
        out = rec if k == 't7' else ctr
    else:
        raise ValueError('unknown predictor %r' % (spec,))
    _PRED_CACHE[key] = out
    return out
