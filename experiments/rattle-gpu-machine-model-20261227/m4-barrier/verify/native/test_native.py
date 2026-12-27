#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Native test for module M4 (gpu_mm_barrier). Run with:  python3 -I test_native.py

Loads runs/final/gpu_mm_barrier_proved.so with ctypes and compares every export with an independent
Python reference written from the PTX ISA description of bar.sync / bar.arrive (an arrival counter per
barrier; the barrier completes when the count of arrived threads reaches the expected count, the waiting
threads are released and the barrier is reinitialized for reuse; a thread count must be a multiple of
the warp size; 16 barriers per CTA), and from the module's informal race definition (two threads race on
an address when one writes it and the other reads or writes it). It does not translate the Rattle code.

It also runs an independent shared-memory phase simulator under many random schedules: race-free
phases (single and multi-phase) must be schedule independent, the racy witness must disagree, and a
barrier episode with a thread that exits must never release when exits are not counted.
Exhaustive where the domain is small, otherwise randomized with edge cases. Results:
receipts/native_test.json. This executes only on the CPU; it does not touch a GPU.
"""
import ctypes, hashlib, json, platform, random, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SO = HERE / "runs" / "final" / "gpu_mm_barrier_proved.so"
SEED = 20261227
rng = random.Random(SEED)
M32 = 0xFFFFFFFF

lib = ctypes.CDLL(str(SO))
U32, U64 = ctypes.c_uint32, ctypes.c_uint64


def bind(name, args, res):
    f = getattr(lib, name)
    f.argtypes, f.restype = args, res
    return f


c_arrive = bind("gpu_mm_barrier_arrive", [U32, U32, U32], U64)
c_released = bind("gpu_mm_barrier_released", [U32, U32], U32)
c_valid_count = bind("gpu_mm_barrier_valid_count", [U32, U32], U32)
c_valid_id = bind("gpu_mm_barrier_valid_id", [U32], U32)
c_blocks = bind("gpu_mm_barrier_blocks", [U32, U32, U32], U32)
c_pair_race = bind("gpu_mm_barrier_pair_race", [U32, U32, U32, U32], U32)

report = {"schema": "cc-gpu-machine-model.native_test.v1", "module": "m4-barrier",
          "library": str(SO), "library_sha256": hashlib.sha256(SO.read_bytes()).hexdigest(),
          "python": sys.version.split()[0], "platform": platform.platform(), "seed": SEED, "checks": {}}
failures = []


def record(name, cases, mismatches, note, examples):
    report["checks"][name] = {"cases": cases, "mismatches": mismatches, "how": note, "first_mismatches": examples[:5]}
    if mismatches:
        failures.append(name)
    print(f"{name}: cases={cases} mismatches={mismatches}", flush=True)


# ---------------------------------------------------------------- reference barrier (PTX description)
class RefBarrier:
    """One CTA barrier: counts arrivals; completes when the count reaches `expected`."""
    def __init__(self, expected, arrived=0, generation=0):
        self.expected, self.arrived, self.generation = expected, arrived, generation

    def arrive(self):
        self.arrived += 1
        if self.arrived >= self.expected:      # count reached: complete, reinitialize for reuse
            self.arrived = 0
            self.generation += 1
            return True
        return False


def ref_pack(arrived, generation):
    return ((generation & M32) << 32) | arrived


EDGE = [0, 1, 2, 30, 31, 32, 33, 63, 64, 65, 127, 128, 255, 256, 511, 512, 1023, 1024, 1025,
        2**31 - 1, 2**31, 2**32 - 33, 2**32 - 32, 2**32 - 3, 2**32 - 2, 2**32 - 1]


def u32s(k):
    out = []
    for _ in range(k):
        r = rng.random()
        out.append(rng.choice(EDGE) if r < 0.3 else (rng.randrange(0, 2048) if r < 0.6 else rng.randrange(0, 2**32)))
    return out


# 1. gpu_mm_barrier_arrive: one arrival from an arbitrary state (exhaustive small box + random/edge)
cases = mism = 0; ex = []
def check_arrive(a, e, g):
    global cases, mism
    b = RefBarrier(e, a, g); b.arrive()
    want = ref_pack(b.arrived, b.generation)
    got = c_arrive(a, e, g)
    cases += 1
    if got != want:
        mism += 1; ex.append({"arrived": a, "expected": e, "generation": g, "got": got, "want": want})
for a in range(0, 70):
    for e in range(0, 70):
        for g in (0, 1, 7, 2**32 - 1):
            check_arrive(a, e, g)
for _ in range(200000):
    a, e, g = u32s(3)
    check_arrive(a, e, g)
record("arrive_single_step", cases, mism, "exhaustive arrived,expected<70 x 4 generations (incl. 2^32-1 wrap) + 200000 random/edge u32 triples", ex)

# 2. gpu_mm_barrier_arrive driven over long random arrival sequences (state fed back through the export)
cases = mism = 0; ex = []
for trial in range(400):
    e = rng.choice([32, 64, 96, 128, 256, 512, 1024]) if trial % 3 else rng.randrange(1, 200)
    g0 = rng.choice([0, 5, 2**32 - 3, rng.randrange(0, 2**32)])
    ref = RefBarrier(e, 0, g0)
    a, g = 0, g0
    for step in range(rng.randrange(1, 4000)):
        packed = c_arrive(a, e, g & M32)
        rel = c_released(a, e)
        blk = c_blocks(0, a, e)
        arr_blk = c_blocks(1 + rng.randrange(0, 5), a, e)
        done = ref.arrive()
        a, g = packed & M32, packed >> 32
        cases += 1
        ok = (a == ref.arrived and g == (ref.generation & M32) and rel == (1 if done else 0)
              and blk == (0 if done else 1) and arr_blk == 0 and a < e)
        if not ok:
            mism += 1
            if len(ex) < 5:
                ex.append({"trial": trial, "step": step, "expected": e, "got": [a, g, rel, blk, arr_blk],
                           "want": [ref.arrived, ref.generation & M32, int(done), int(not done), 0]})
record("arrive_sequences", cases, mism, "400 random expected counts, up to 4000 arrivals each; checks arrive/released/blocks(sync)/blocks(arrive) and arrived < expected at every step", ex)

# 3. gpu_mm_barrier_released (exhaustive small box + random)
cases = mism = 0; ex = []
def ref_released(a, e):
    return 1 if a + 1 >= e else 0
for a in range(0, 300):
    for e in range(0, 300):
        cases += 1
        if c_released(a, e) != ref_released(a, e):
            mism += 1; ex.append([a, e])
for _ in range(200000):
    a, e = u32s(2); cases += 1
    if c_released(a, e) != ref_released(a, e):
        mism += 1; ex.append([a, e])
record("released", cases, mism, "exhaustive a,e<300 + 200000 random/edge pairs", ex)

# 4. gpu_mm_barrier_valid_count (exhaustive over b<2112, cta<=1056 + random/edge)
cases = mism = 0; ex = []
def ref_valid_count(b, cta):
    warps = -(-cta // 32)                    # CTA size rounded up to whole warps
    return 1 if (b > 0 and b % 32 == 0 and b <= warps * 32) else 0
for b in range(0, 2112):
    for cta in range(0, 1057):
        cases += 1
        if c_valid_count(b, cta) != ref_valid_count(b, cta):
            mism += 1
            if len(ex) < 5: ex.append([b, cta])
for _ in range(200000):
    b, cta = u32s(2); cases += 1
    if c_valid_count(b, cta) != ref_valid_count(b, cta):
        mism += 1; ex.append([b, cta])
record("valid_count", cases, mism, "exhaustive b<2112 x cta<=1056 + 200000 random/edge pairs (incl. values near 2^32)", ex)

# 5. gpu_mm_barrier_valid_id
cases = mism = 0; ex = []
for i in list(range(0, 4096)) + EDGE + [rng.randrange(0, 2**32) for _ in range(20000)]:
    cases += 1
    if c_valid_id(i) != (1 if 0 <= i < 16 else 0):
        mism += 1; ex.append(i)
record("valid_id", cases, mism, "exhaustive 0..4095 + edge + 20000 random", ex)

# 6. gpu_mm_barrier_blocks (bar.sync waits unless its arrival completes; bar.arrive never waits)
cases = mism = 0; ex = []
for kind in range(0, 6):
    for a in range(0, 80):
        for e in range(0, 80):
            want = (1 if a + 1 < e else 0) if kind == 0 else 0
            cases += 1
            if c_blocks(kind, a, e) != want:
                mism += 1; ex.append([kind, a, e])
for _ in range(100000):
    kind = rng.choice([0, 0, 1, 2, rng.randrange(0, 2**32)]); a, e = u32s(2)
    want = (1 if a + 1 < e else 0) if kind == 0 else 0
    cases += 1
    if c_blocks(kind, a, e) != want:
        mism += 1; ex.append([kind, a, e])
record("blocks", cases, mism, "exhaustive kind<6, a,e<80 + 100000 random", ex)

# 7. gpu_mm_barrier_pair_race vs. footprint reference (kind 0 = Ld, 1 = St, other = Comp)
def footprint(kind, addr):
    if kind == 0: return set(), {addr}          # reads
    if kind == 1: return {addr}, set()          # writes
    return set(), set()
def ref_race(k0, a0, k1, a1):
    w0, r0 = footprint(k0, a0); w1, r1 = footprint(k1, a1)
    return 1 if (w0 & (r1 | w1)) or (w1 & (r0 | w0)) else 0
cases = mism = 0; ex = []
for k0 in range(0, 5):
    for a0 in range(0, 6):
        for k1 in range(0, 5):
            for a1 in range(0, 6):
                cases += 1
                if c_pair_race(k0, a0, k1, a1) != ref_race(k0, a0, k1, a1):
                    mism += 1; ex.append([k0, a0, k1, a1])
for _ in range(100000):
    k0 = rng.choice([0, 1, 2, rng.randrange(0, 2**32)]); k1 = rng.choice([0, 1, 2, rng.randrange(0, 2**32)])
    a0 = rng.choice(EDGE + [rng.randrange(0, 2**32)]); a1 = a0 if rng.random() < 0.5 else rng.choice(EDGE)
    cases += 1
    if c_pair_race(k0, a0, k1, a1) != ref_race(k0, a0, k1, a1):
        mism += 1; ex.append([k0, a0, k1, a1])
record("pair_race", cases, mism, "exhaustive kinds<5 x addresses<6 per thread + 100000 random", ex)

# 8. named barriers: 16 independent barriers driven through the export, random interleaving
cases = mism = 0; ex = []
for trial in range(200):
    exp = [rng.choice([32, 64, 128, 256, 1024, rng.randrange(1, 100)]) for _ in range(16)]
    refs = [RefBarrier(exp[i]) for i in range(16)]
    st = [(0, 0)] * 16
    for step in range(3000):
        i = rng.randrange(0, 16)
        p = c_arrive(st[i][0], exp[i], st[i][1])
        st[i] = (p & M32, p >> 32)
        refs[i].arrive()
        cases += 1
        if any(st[j] != (refs[j].arrived, refs[j].generation & M32) for j in range(16)):
            mism += 1
            if len(ex) < 5: ex.append({"trial": trial, "step": step, "id": i})
            break
record("named_barriers", cases, mism, "200 runs x 3000 arrivals over 16 barrier ids with their own expected counts; all 16 states compared after every arrival", ex)

# ---------------------------------------------------------------- independent phase simulator
def ev(e, tid, regs):
    tag = e[0]
    if tag == "lit": return e[1] & M32
    if tag == "reg": return regs.get(e[1], 0)
    if tag == "tid": return tid
    if tag == "add": return (ev(e[1], tid, regs) + ev(e[2], tid, regs)) & M32
    if tag == "mul": return (ev(e[1], tid, regs) * ev(e[2], tid, regs)) & M32
    raise ValueError(tag)

def run_phase(progs, schedule, mem, regs):
    """progs[t] = list of ('ld', r, a) | ('st', a, e) | ('comp', r, e); finished / non-participant ids do nothing."""
    n = len(progs)
    mem = dict(mem); regs = [dict(r) for r in regs]; pc = [0] * n
    for t in schedule:
        if t >= n or pc[t] >= len(progs[t]):
            continue
        op = progs[t][pc[t]]; pc[t] += 1
        if op[0] == "ld":
            regs[t][op[1]] = mem.get(op[2], 0)
        elif op[0] == "st":
            mem[op[1]] = ev(op[2], t, regs[t])
        else:
            regs[t][op[1]] = ev(op[2], t, regs[t])
    return mem, regs, pc

def race_free(progs):
    W = [{op[1] for op in p if op[0] == "st"} for p in progs]
    R = [{op[2] for op in p if op[0] == "ld"} for p in progs]
    for t in range(len(progs)):
        for u in range(len(progs)):
            if t != u and (W[t] & (W[u] | R[u])):
                return False
    return True

def rand_expr(d):
    r = rng.random()
    if d == 0 or r < 0.35:
        return rng.choice([("lit", rng.randrange(0, 2**32)), ("reg", rng.randrange(0, 4)), ("tid",)])
    return (rng.choice(["add", "mul"]), rand_expr(d - 1), rand_expr(d - 1))

def rand_racefree(n, A=8, maxlen=8):
    owner = {a: rng.choice([None] + list(range(n))) for a in range(A)}
    progs = []
    for t in range(n):
        own = [a for a in range(A) if owner[a] == t]
        readable = [a for a in range(A) if owner[a] in (None, t)]
        p = []
        for _ in range(rng.randrange(0, maxlen + 1)):
            c = rng.random()
            if c < 0.35 and own:
                p.append(("st", rng.choice(own), rand_expr(2)))
            elif c < 0.7 and readable:
                p.append(("ld", rng.randrange(0, 4), rng.choice(readable)))
            else:
                p.append(("comp", rng.randrange(0, 4), rand_expr(2)))
        progs.append(p)
    return progs

def rand_schedule(progs, extra=6):
    n = len(progs)
    s = [t for t in range(n) for _ in range(len(progs[t]) + rng.randrange(0, 2))]
    s += [rng.randrange(0, n + 3) for _ in range(rng.randrange(0, extra))]
    rng.shuffle(s)
    return s

def sequential(progs):
    return [t for t in range(len(progs)) for _ in range(len(progs[t]))]

def rand_init(n, A=8):
    mem = {a: rng.randrange(0, 2**32) for a in range(A) if rng.random() < 0.7}
    regs = [{r: rng.randrange(0, 2**32) for r in range(4) if rng.random() < 0.5} for _ in range(n)]
    return mem, regs

def norm(mem, regs, A=8):
    return tuple(mem.get(a, 0) for a in range(A)), tuple(tuple(r.get(k, 0) for k in range(4)) for r in regs)

# 7b. dynamic cross-check of pair_race with the phase simulator: no reported race => both schedules agree
cases = mism = 0; ex = []
def pair_op(k, a, v):
    if k == 0: return ("ld", 0, a)
    if k == 1: return ("st", a, ("lit", v))
    return ("comp", 0, ("lit", v))
for k0 in range(0, 3):
    for a0 in range(0, 3):
        for k1 in range(0, 3):
            for a1 in range(0, 3):
                for init in (0, 7):
                    progs = [[pair_op(k0, a0, 11)], [pair_op(k1, a1, 13)]]
                    m0 = {a: init for a in range(3)}
                    outs = {norm(*run_phase(progs, s, m0, [{}, {}])[:2], A=3) for s in ([0, 1], [1, 0])}
                    rep = c_pair_race(k0, a0, k1, a1)
                    cases += 1
                    if rep == 0 and len(outs) != 1:
                        mism += 1; ex.append([k0, a0, k1, a1, init])
record("pair_race_dynamic", cases, mism, "for every 2-thread one-op phase (kinds Ld/St/Comp, addresses 0..2, two initial memories) that the export reports race-free, the schedules [0,1] and [1,0] give identical memory and registers", ex)

# 9. single race-free phases: every complete schedule gives the sequential schedule's result
cases = mism = 0; ex = []; programs = 0
for _ in range(3000):
    n = rng.randrange(1, 7)
    progs = rand_racefree(n)
    assert race_free(progs)
    mem0, regs0 = rand_init(n)
    m, r, pc = run_phase(progs, sequential(progs), mem0, regs0)
    assert pc == [len(p) for p in progs]
    want = norm(m, r); programs += 1
    for _ in range(20):
        s = rand_schedule(progs)
        m2, r2, pc2 = run_phase(progs, s, mem0, regs0)
        assert pc2 == [len(p) for p in progs]          # complete
        cases += 1
        if norm(m2, r2) != want:
            mism += 1
            if len(ex) < 5: ex.append({"progs": repr(progs), "schedule": s})
record("drf_phase_determinism", cases, mism, f"{programs} random race-free phases (1..6 threads, <=8 ops, 8 addresses, random initial memory/registers) x 20 random complete schedules (with no-op entries for finished threads and non-participant ids), compared with the sequential schedule", ex)

# 10. multi-phase programs: barrier-separated race-free phases, independent schedules per phase
cases = mism = 0; ex = []
for _ in range(800):
    n = rng.randrange(1, 6)
    phases = [rand_racefree(n) for _ in range(rng.randrange(1, 5))]
    mem0, regs0 = rand_init(n)
    def run_all(choose):
        m, r = mem0, regs0
        for p in phases:
            m, r, pc = run_phase(p, choose(p), m, r)
            assert pc == [len(x) for x in p]
        return norm(m, r)
    want = run_all(sequential)
    for _ in range(10):
        cases += 1
        if run_all(rand_schedule) != want:
            mism += 1
            if len(ex) < 5: ex.append(repr(phases))
record("phases_compose", cases, mism, "800 random programs of 1..4 race-free phases x 10 independent random schedule choices per phase", ex)

# 11. the racy witness of Theorem 5: t0: St 0 1, t1: Ld r0 0
w = [[("st", 0, ("lit", 1))], [("ld", 0, 0)]]
ma, ra, pa = run_phase(w, [0, 1], {}, [{}, {}])
mb, rb, pb = run_phase(w, [1, 0], {}, [{}, {}])
ok = (not race_free(w)) and pa == [1, 1] and pb == [1, 1] and ra[1].get(0, 0) == 1 and rb[1].get(0, 0) == 0
record("race_witness", 1, 0 if ok else 1, "both schedules complete; thread 1 register 0 is 1 after [0,1] and 0 after [1,0]; the phase is not race-free", [] if ok else [[ra, rb]])

# 12. random racy phases (informational): how often do two random complete schedules disagree?
racy = disagree = 0
for _ in range(2000):
    n = rng.randrange(2, 5)
    progs = [[(rng.choice(["st", "ld"]),) for _ in range(rng.randrange(1, 4))] for _ in range(n)]
    progs = [[("st", rng.randrange(0, 2), ("lit", rng.randrange(1, 9))) if o[0] == "st" else ("ld", rng.randrange(0, 2), rng.randrange(0, 2)) for o in p] for p in progs]
    if race_free(progs):
        continue
    racy += 1
    outs = {norm(*run_phase(progs, rand_schedule(progs), {}, [{} for _ in range(n)])[:2], A=2) for _ in range(20)}
    disagree += 1 if len(outs) > 1 else 0
report["checks"]["racy_phases_informational"] = {"racy_programs": racy, "programs_with_disagreeing_schedules": disagree,
    "how": "informational only: random racy phases often (not always) give schedule-dependent results"}
print(f"racy_phases_informational: racy={racy} disagreeing={disagree}")

# 13. divergent barrier: a participant exits; exits not counted -> never releases (driven through the export)
cases = mism = 0; ex = []; released_when_counted = 0; counted_runs = 0
for trial in range(3000):
    n = rng.randrange(1, 65)
    beh = ["arrive" if rng.random() < 0.8 else "exit" for _ in range(n)]
    if "exit" not in beh:
        beh[rng.randrange(0, n)] = "exit"
    for xc in (False, True):
        g0 = rng.randrange(0, 2**32)
        a, g = 0, g0
        acted = [False] * n
        sched = [rng.randrange(0, n + 4) for _ in range(rng.randrange(0, 3 * n + 5))]
        if xc:
            sched += list(range(n))          # every participant gets to act
        released_any = False
        for t in sched:
            if t >= n or acted[t]:
                continue
            acted[t] = True
            if beh[t] == "arrive" or xc:
                p = c_arrive(a, n, g)
                a, g = p & M32, p >> 32
                released_any = released_any or g != g0
        cases += 1
        if not xc:
            if g != g0 or a >= n:
                mism += 1
                if len(ex) < 5: ex.append({"n": n, "beh": beh, "sched": sched})
        else:
            counted_runs += 1
            released_when_counted += 1 if released_any else 0
            if not released_any:
                mism += 1
                if len(ex) < 5: ex.append({"n": n, "beh": beh, "sched": sched, "xc": True})
record("divergent_barrier", cases, mism, f"3000 random episodes (1..64 threads, >=1 exiting thread, random schedules with repeats and non-participants), expected count = n: with exits not counted the generation never advances; with exits counted and every participant acting it releases ({released_when_counted}/{counted_runs})", ex)

# 14. barrier separation (no exits, E = n): at the moment of release every participant has arrived
cases = mism = 0; ex = []
for trial in range(3000):
    n = rng.randrange(1, 65)
    g0 = rng.randrange(0, 2**32 - 1)
    a, g = 0, g0
    acted = [False] * n
    sched = [rng.randrange(0, n + 4) for _ in range(rng.randrange(0, 4 * n + 5))] + rng.sample(range(n), n)
    for t in sched:
        if t >= n or acted[t]:
            continue
        acted[t] = True
        p = c_arrive(a, n, g)
        a, g = p & M32, p >> 32
        if g != g0:
            cases += 1
            if not all(acted):
                mism += 1
                if len(ex) < 5: ex.append({"n": n, "sched": sched})
            break
record("barrier_separation", cases, mism, "3000 random episodes (1..64 threads, no exits, E = n, arrivals driven through the export): whenever the generation advances, every participant has already arrived", ex)

# 15. two phases separated by a counted barrier (independent machine): any interleaving gives the phase composition
def run_barrier_machine(p1, p2, sched, mem, regs, wait=True):
    n = len(p1)
    mem = dict(mem); regs = [dict(r) for r in regs]
    pc1 = [0] * n; pc2 = [0] * n; arrived = [False] * n
    cnt, gen = 0, 0
    def do(op, t):
        if op[0] == "ld": regs[t][op[1]] = mem.get(op[2], 0)
        elif op[0] == "st": mem[op[1]] = ev(op[2], t, regs[t])
        else: regs[t][op[1]] = ev(op[2], t, regs[t])
    for t in sched:
        if t >= n:
            continue
        if pc1[t] < len(p1[t]):
            do(p1[t][pc1[t]], t); pc1[t] += 1
        elif not arrived[t]:
            arrived[t] = True; cnt += 1
            if cnt == n:                        # the n-th arrival completes the barrier
                cnt = 0; gen += 1
        elif (gen > 0 or not wait) and pc2[t] < len(p2[t]):
            do(p2[t][pc2[t]], t); pc2[t] += 1
    complete = gen == 1 and all(pc2[t] == len(p2[t]) for t in range(n))
    return mem, regs, complete

def rand_interleaving(p1, p2):
    n = len(p1)
    s = [t for t in range(n) for _ in range(len(p1[t]) + 1 + len(p2[t]) + rng.randrange(0, 3))]
    rng.shuffle(s)
    s += [t for t in range(n) for _ in range(len(p2[t]))]     # stragglers may still need their phase-2 events
    s += [rng.randrange(0, n + 3) for _ in range(rng.randrange(0, 5))]
    return s

cases = mism = 0; ex = []; incomplete = 0
for _ in range(1500):
    n = rng.randrange(1, 6)
    p1, p2 = rand_racefree(n), rand_racefree(n)
    mem0, regs0 = rand_init(n)
    m1, r1, _ = run_phase(p1, sequential(p1), mem0, regs0)
    m2, r2, _ = run_phase(p2, sequential(p2), m1, r1)
    want = norm(m2, r2)
    for _ in range(10):
        s = rand_interleaving(p1, p2)
        m, r, complete = run_barrier_machine(p1, p2, s, mem0, regs0)
        if not complete:
            incomplete += 1
            continue
        cases += 1
        if norm(m, r) != want:
            mism += 1
            if len(ex) < 5: ex.append({"p1": repr(p1), "p2": repr(p2), "sched": s})
record("barrier_phases_machine", cases, mism, f"1500 random pairs of race-free phases x 10 random interleavings of a machine with a real counted barrier (E = n; fast threads arrive early and wait); every complete run equals phase 1 then phase 2 run sequentially ({incomplete} incomplete runs skipped)", ex)

# 16. the exchange demo of the theory (exchange_demo), and the same program without waiting at the barrier
xp1 = [[("st", 0, ("add", ("tid",), ("lit", 5)))], [("st", 1, ("add", ("tid",), ("lit", 5)))]]
xp2 = [[("ld", 1, 1)], [("ld", 1, 0)]]
m, r, complete = run_barrier_machine(xp1, xp2, [0, 0, 0, 1, 1, 0, 1], {}, [{}, {}])
ok = complete and r[0].get(1) == 6 and r[1].get(1) == 5
m, r, _ = run_barrier_machine(xp1, xp2, [0, 0, 0, 1, 1, 1], {}, [{}, {}], wait=False)
nowait_differs = r[0].get(1, 0) != 6
record("exchange_demo", 1, 0 if ok else 1, f"thread 0 reads 6 and thread 1 reads 5 after the barrier; without waiting thread 0 would read {r[0].get(1, 0)} (differs: {nowait_differs})", [] if ok else ["exchange failed"])

report["total_cases"] = sum(v.get("cases", 0) for v in report["checks"].values())
report["total_mismatches"] = sum(v.get("mismatches", 0) for v in report["checks"].values())
report["passed"] = not failures
report["finished_at_unix"] = time.time()
(HERE / "receipts" / "native_test.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({"total_cases": report["total_cases"], "total_mismatches": report["total_mismatches"], "passed": report["passed"]}))
sys.exit(0 if not failures else 1)
