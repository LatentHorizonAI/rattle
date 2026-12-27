#!/usr/bin/env python3
"""t5v2_ref.py -- deterministic configuration of the T5v2 litmus variant (shared by the GPU-host
runner and the review host-side checker).  Stdlib only.

T5v2 differs from M7 T5 in how instances are run, never in what is checked:
  * warp-granular, role-homogeneous placement: every testing warp runs ONE role for 32 instances
    (lane l of the role-0 warp and lane sigma_r(l) of the role-r warp form instance g*32+l); testing
    and stressing never share a warp, so the litmus code of a warp is never serialised behind other
    roles or behind stress code (ITS);
  * two placements per test, alternating by launch: 'xcta' (the R warps of an instance in R distinct
    CTAs, mostly on distinct SMs; %smid is recorded per role so same-SM pairs can be separated) and
    'intra' (the R warps in R distinct warps of ONE CTA, i.e. the same SM);
  * K rounds per launch with fresh locations; every round starts with a grid-wide arrival counter
    and a clock-based release: the last arriving warp publishes T_go = %globaltimer + margin and
    every testing warp spins on %globaltimer until T_go (all waits bounded);
  * the x-y distance varies by launch: 32 (as M7), 64, 128 or 256 words (Sorensen & Donaldson 2016
    found weak behaviour only above a chip-specific critical distance);
  * per round class (k % 4) a programmed per-warp delay of 0..dmask cycles (dmask 0, 63, 255, 1023)
    scans the relative start skew of the roles across the race window;
  * stress patterns: random scratch RMW (as M7), targeted lines (Sorensen & Donaldson 2016,
    Kirkham et al. 2020: target count, line stride, access pattern), same-line stress of the unused
    sectors of the current round's x/y lines, none (control); optional pre-stress by testing warps;
  * per-instance timing: per role the %globaltimer value seen at release, %clock at release, cycles
    from release to the first litmus op and the duration of the litmus ops, %smid and flags.
The outcome encoding (r0..r3, final x, final y as bytes) and the checker rules (an observed outcome
the m6 model forbids is a FINDING; allowed outcomes are fine whether or not observed) are those of
M7 T5 and are applied with check_results.py's own functions.
"""
import array
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402

SCHEMA = 'cc-gpu-machine-model.silicon.t5v2.v1'
VERSION = 't5v2-1.0'
DEFAULT_SEED = 0x7552C0DE
SENT = 0xFFFFFFFF
M32 = 0xFFFFFFFF
SYNC_STRIDE = 256          # sync buffer: round k arrival counter at k*256, go word at k*256+128
PLACEMENTS = ['xcta', 'intra']
STRESS = ['rand', 'target', 'line', 'none']      # kernel p_smode = index
PATTERNS = ['ld-ld', 'ld-st', 'st-ld', 'st-st']  # bit1: first access is a store, bit0: second is a store
STAT_WORDS = ['go_poll_timeouts_warp_rounds', 'timer_spin_timeouts_warp_rounds', 'testing_threads_finished',
              'stress_iterations', 'stress_threads_finished', 'late_warp_rounds', 'unused6', 'unused7']
TIM_WORDS = 4              # per role-instance: gtimer_at_release, clock_at_release, cycles_release_to_start,
#                            (smid << 24) | (flags << 16) | min(duration_cycles, 65535)
FLAG_GO_TIMEOUT, FLAG_LATE, FLAG_TSPIN_TIMEOUT = 1, 2, 4
SKEW_BIN = 32              # cycles per skew histogram bin
SKEW_BINS = 64             # bins -64..64 (2-role skew) or 0..64 (spread for 3-4 roles); clipped

PROFILES = {
    'full': dict(ctas_per_sm=4, block=256, test_warps=4, rounds=32, launches=32,
                 margin_ns=12000, spin_max=1 << 14, tspin_max=1 << 16, delay_masks=[0, 63, 255, 1023],
                 stress_iters_max=1 << 15, scratch_words=1 << 20, pre_iters=[0, 8], xy_words=[32, 64, 128, 256],
                 timing_rounds=4, raw_key_launches=2, transfer_key_launches=2, transfer_timing_launches=2,
                 budget_s=120, launch_timeout_s=10.0, worker_timeout_s=140),
    'mini': dict(ctas_per_sm=1, block=256, test_warps=4, rounds=4, launches=8,
                 margin_ns=12000, spin_max=6000, tspin_max=20000, delay_masks=[0, 3, 7, 15],
                 stress_iters_max=6, scratch_words=8192, pre_iters=[0, 2], xy_words=[32, 64],
                 timing_rounds=4, raw_key_launches=2, transfer_key_launches=2, transfer_timing_launches=2,
                 budget_s=3000, launch_timeout_s=600.0, worker_timeout_s=3600),
}


def profile(name):
    return dict(PROFILES[name])


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def mix32(x):
    """finalizer used on the device for the programmed delay (same as the T3 hash tail)"""
    x &= M32
    x ^= x >> 16
    x = (x * 0x7FEB352D) & M32
    x ^= x >> 15
    x = (x * 0x846CA68B) & M32
    x ^= x >> 16
    return x


def delay_cycles(lseed, k, grp, role, dmasks):
    h = lseed ^ ((k * 0x9E3779B1) & M32) ^ ((grp * 0x85EBCA77) & M32) ^ ((role * 0xC2B2AE3D) & M32)
    return mix32(h) & dmasks[k & 3]


def launch_cfg(prof, seed, test_id, L):
    """per-launch settings; placement and stress follow a fixed schedule so every combination is covered"""
    rng = R.Rng(R.subseed(seed, 0x75F20000 + test_id * 4096 + L))
    xy = prof['xy_words'][((L >> 3) + (L >> 1)) % len(prof['xy_words'])]   # Latin square over stress modes
    cfg = dict(launch=L, placement=PLACEMENTS[L % 2], stress=STRESS[(L // 2) % 4], xy_words=xy,
               target_n=[2, 4, 8, 16][rng.below(4)], target_stride_words=[32, 64, 256][rng.below(3)],
               pattern=rng.below(4), seed=rng.u32(), assign_seed=rng.u64())
    cfg['pre_iters'] = prof['pre_iters'][rng.below(2)]
    cfg['bsz'] = 8 * xy          # instance block: x line at 0, y line at 4*xy bytes
    cfg['yoff'] = 4 * xy
    return cfg


def layout(prof, nsm):
    G = nsm * prof['ctas_per_sm']
    T = prof['block']
    assert T % 32 == 0 and T <= 1024 and 1 <= prof['test_warps'] <= T // 32
    return dict(G=G, T=T, W=T // 32, Wt=prof['test_warps'], K=prof['rounds'])


def assign(prof, nsm, nroles, cfg):
    """Returns (assign array of G*T u32, groups).  assign[c*T + w*32 + lane] = (inst << 2) | role for
    testing threads (inst = g*32 + l), SENT for stressing threads.  groups[g] = [(cta, warp)] * nroles."""
    lay = layout(prof, nsm)
    G, T, W, Wt = lay['G'], lay['T'], lay['W'], lay['Wt']
    rng = R.Rng(cfg['assign_seed'])
    slots = []
    for c in range(G):
        slots.append(rng.shuffle(list(range(W)))[:Wt])
    groups = []
    if cfg['placement'] == 'xcta':
        gsz = G // nroles
        for s in range(Wt):
            pi = rng.shuffle(list(range(G)))
            for q in range(gsz):
                groups.append([(pi[r * gsz + q], slots[pi[r * gsz + q]][s]) for r in range(nroles)])
    else:
        per = Wt // nroles
        for c in range(G):
            for q in range(per):
                groups.append([(c, slots[c][q * nroles + r]) for r in range(nroles)])
    rng.shuffle(groups)
    a = array.array('I', [SENT]) * (G * T)
    for g, grp in enumerate(groups):
        perms = [list(range(32))] + [rng.shuffle(list(range(32))) for _ in range(nroles - 1)]
        for r, (c, w) in enumerate(grp):
            for l in range(32):
                a[c * T + w * 32 + perms[r][l]] = ((g * 32 + l) << 2) | r
    return a, groups


def assign_bytes(a):
    b = array.array('I', a)
    if sys.byteorder != 'little':
        b.byteswap()
    return b.tobytes()


def max_dims(prof, nsm, tests):
    """largest N and N*R over every test and placement (buffer sizes)"""
    lay = layout(prof, nsm)
    mn = mnr = 0
    for t in tests:
        nr = len(t['threads'])
        for pl in PLACEMENTS:
            ng = lay['Wt'] * (lay['G'] // nr) if pl == 'xcta' else lay['G'] * (lay['Wt'] // nr)
            mn = max(mn, ng * 32)
            mnr = max(mnr, ng * 32 * nr)
    return mn, mnr


def skew_bin(v):
    b = v // SKEW_BIN if v >= 0 else -((-v + SKEW_BIN - 1) // SKEW_BIN)
    return max(-SKEW_BINS, min(SKEW_BINS, b))


def s32(x):
    x &= M32
    return x - (1 << 32) if x & 0x80000000 else x


def timing_summary(tim_u32, keys_q, N, nroles, rounds):
    """Summary of the per-instance timing records of rounds [0, rounds) of one launch.
    tim_u32: sequence of u32, 4 per (instance, role), instance-major; keys_q: sequence of u64 keys (8 bytes
    per instance: r0..r3, final x, final y, 0, 0).  An instance is 'aligned' when all its roles saw the same
    %globaltimer value at release, no flag is set and every record is present.  For aligned instances the
    start of role r is the number of cycles from its own release to its first litmus op; 2-role tests bin
    the skew start1 - start0, 3/4-role tests the spread max - min (SKEW_BIN cycles per bin).  'overlap'
    means the [start, start + duration] intervals of all roles intersect."""
    n = rounds * N
    st = nroles * TIM_WORDS
    lim = n * st
    G = [tim_u32[r * TIM_WORDS + 0:lim:st] for r in range(nroles)]
    S = [tim_u32[r * TIM_WORDS + 2:lim:st] for r in range(nroles)]
    W = [tim_u32[r * TIM_WORDS + 3:lim:st] for r in range(nroles)]
    cnt = {}
    flags_c = {}
    inst = aligned = same_sm = overlap = 0
    dsum = [0] * nroles
    ssum = 0
    if nroles == 2:
        for key, g0, g1, s0, s1, w0, w1 in zip(keys_q[:n], G[0], G[1], S[0], S[1], W[0], W[1]):
            key &= 0xFFFFFFFFFFFF
            fany = ((w0 | w1) >> 16) & 0xFF
            dsum[0] += w0 & 0xFFFF
            dsum[1] += w1 & 0xFFFF
            if (w0 >> 24) == (w1 >> 24):
                same_sm += 1
            if fany:
                flags_c[fany] = flags_c.get(fany, 0) + 1
            if fany or g0 != g1 or s0 == M32 or s1 == M32 or w0 == M32 or w1 == M32:
                b = 'unaligned'
            else:
                aligned += 1
                a0 = s0 - 4294967296 if s0 & 0x80000000 else s0
                a1 = s1 - 4294967296 if s1 & 0x80000000 else s1
                ssum += a0 + a1
                d = a1 - a0
                b = d // SKEW_BIN if d >= 0 else -((-d + SKEW_BIN - 1) // SKEW_BIN)
                b = SKEW_BINS if b > SKEW_BINS else (-SKEW_BINS if b < -SKEW_BINS else b)
                if max(a0, a1) <= min(a0 + (w0 & 0xFFFF), a1 + (w1 & 0xFFFF)):
                    overlap += 1
            k2 = (key, b)
            cnt[k2] = cnt.get(k2, 0) + 1
        inst = n
    for i in (range(n) if nroles != 2 else ()):
        key = keys_q[i] & 0xFFFFFFFFFFFF
        g = [G[r][i] for r in range(nroles)]
        s = [S[r][i] for r in range(nroles)]
        w = [W[r][i] for r in range(nroles)]
        inst += 1
        fany = 0
        sm0 = w[0] >> 24
        ssm = True
        for r in range(nroles):
            fany |= (w[r] >> 16) & 0xFF
            dsum[r] += w[r] & 0xFFFF
            if (w[r] >> 24) != sm0:
                ssm = False
        if ssm:
            same_sm += 1
        if fany:
            flags_c[fany] = flags_c.get(fany, 0) + 1
        if fany or min(g) != max(g) or M32 in s or M32 in w:
            b = 'unaligned'
        else:
            aligned += 1
            ss = [s32(x) for x in s]
            ssum += sum(ss)
            b = skew_bin(ss[1] - ss[0]) if nroles == 2 else skew_bin(max(ss) - min(ss))
            if max(ss) <= min(x + (y & 0xFFFF) for x, y in zip(ss, w)):
                overlap += 1
        k2 = (key, b)
        cnt[k2] = cnt.get(k2, 0) + 1
    skew = {}
    for (key, b), v in cnt.items():
        skew.setdefault(key.to_bytes(6, 'little').hex(), {})[str(b)] = v
    return {'instances': inst, 'aligned': aligned, 'same_sm': same_sm, 'overlap_aligned': overlap,
            'flags': {str(k): v for k, v in sorted(flags_c.items())}, 'skew_by_key': skew,
            'dur_sum_by_role': dsum, 'start_sum_aligned': ssum}


def merge_summary(acc, s):
    """add summary s into acc (both as returned by timing_summary)"""
    for k in ('instances', 'aligned', 'same_sm', 'overlap_aligned', 'start_sum_aligned'):
        acc[k] = acc.get(k, 0) + s[k]
    acc['dur_sum_by_role'] = [a + b for a, b in zip(acc.get('dur_sum_by_role', [0] * len(s['dur_sum_by_role'])),
                                                    s['dur_sum_by_role'])]
    f = acc.setdefault('flags', {})
    for k, v in s['flags'].items():
        f[k] = f.get(k, 0) + v
    sk = acc.setdefault('skew_by_key', {})
    for key, d in s['skew_by_key'].items():
        t = sk.setdefault(key, {})
        for b, v in d.items():
            t[b] = t.get(b, 0) + v
    return acc
