# Independent executable sanity check (TESTED, not proved) of the statements of the review theorems in
# src/ExitRelease.antt: a small Python re-implementation of the episode model (ep_step / ep_run) and of the control
# part of the Part C machine (c_step / c_run), written from the README's description, run on random instances.
# It cannot replace the AnTT proofs; it guards against a statement that is false for some instance.
# usage: python3 -I simulate_statements.py OUT.json
import sys, json, random
rng = random.Random(20261227)

def arrive(e, s):
    a, g = s
    return (a + 1, g) if a + 1 < e else (0, g + 1)

def ep_run(n, xc, e, beh, sched, g):
    bar, acted = (0, g), set()
    for t in sched:
        if t < n and t not in acted:
            acted.add(t)
            if beh[t] == "A" or xc:
                bar = arrive(e, bar)
    return bar, acted

def c_run(n, l1, l2, g0, sched):
    pc1, pc2, arr, bar = [0] * n, [0] * n, [False] * n, (0, g0)
    for t in sched:
        if t >= n:
            continue
        if pc1[t] < l1[t]:
            pc1[t] += 1
        elif not arr[t]:
            arr[t] = True; bar = arrive(n, bar)
        elif g0 < bar[1] and pc2[t] < l2[t]:
            pc2[t] += 1
    return bar, arr

res = {k: {"cases": 0, "violations": 0} for k in
       ["ep_release_iff", "ep_release_iff_sched", "ep_all_arrive_releases", "ep_exits_counted_releases",
        "exit_counting_decides", "ep_absent_participant_blocks", "c_release_iff_all_arrived", "c_fair_schedule_releases"]}
def rec(k, ok):
    res[k]["cases"] += 1; res[k]["violations"] += 0 if ok else 1

for _ in range(40000):
    n = rng.randrange(1, 9); g = rng.randrange(0, 5)
    beh = [rng.choice("AAAE") for _ in range(n)]
    mode = rng.random()
    if mode < 0.4:
        s = [rng.randrange(0, n + 3) for _ in range(rng.randrange(0, 3 * n + 2))]
    else:
        s = [rng.randrange(0, n + 3) for _ in range(rng.randrange(0, n))] + rng.sample(range(n), n) + [rng.randrange(0, n + 3) for _ in range(3)]
    for xc in (False, True):
        bar, acted = ep_run(n, xc, n, beh, s, g)
        rel = g < bar[1]
        allc = all(u in acted and (beh[u] == "A" or xc) for u in range(n))
        rec("ep_release_iff", (not rel or allc) and (not allc or bar == (0, g + 1)))
        alls = all(u in s and (beh[u] == "A" or xc) for u in range(n))
        rec("ep_release_iff_sched", rel == alls)
        if all(b == "A" for b in beh) and all(u in s for u in range(n)):
            rec("ep_all_arrive_releases", bar == (0, g + 1) and rel)
        if xc and all(u in s for u in range(n)):
            rec("ep_exits_counted_releases", bar == (0, g + 1) and rel)
        absent = [u for u in range(n) if u not in s]
        if absent:
            rec("ep_absent_participant_blocks", bar[1] == g and not rel)
    if "E" in beh and all(u in s for u in range(n)):
        r0 = g < ep_run(n, False, n, beh, s, g)[0][1]; r1 = g < ep_run(n, True, n, beh, s, g)[0][1]
        rec("exit_counting_decides", (not r0) and r1)

for _ in range(40000):
    n = rng.randrange(1, 7); g0 = rng.randrange(0, 5)
    l1 = [rng.randrange(0, 4) for _ in range(n)]; l2 = [rng.randrange(0, 4) for _ in range(n)]
    if rng.random() < 0.5:
        s = [rng.randrange(0, n + 2) for _ in range(rng.randrange(0, 4 * n + 4))]
    else:
        s = [t for t in range(n) for _ in range(l1[t] + 1)]; rng.shuffle(s)
        s += [rng.randrange(0, n + 2) for _ in range(rng.randrange(0, 6))]; rng.shuffle(s)
    bar, arr = c_run(n, l1, l2, g0, s)
    rec("c_release_iff_all_arrived", ((bar[1] == g0 + 1) == all(arr)) and bar[1] in (g0, g0 + 1))
    if all(s.count(t) > l1[t] for t in range(n)):
        rec("c_fair_schedule_releases", all(arr) and bar[1] == g0 + 1)

out = {"schema": "m4-barrier.exit_release_simulation.v1", "seed": 20261227, "kind": "tested, not proved", "checks": res,
       "total_cases": sum(v["cases"] for v in res.values()), "total_violations": sum(v["violations"] for v in res.values())}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(json.dumps(out))
