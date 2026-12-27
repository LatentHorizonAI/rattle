# SPDX-License-Identifier: Apache-2.0
# Evaluates each extras mutant's claim at its stated counterexample, with a direct Python transcription of the
# GpuWarp.antt definitions (not an independent model: it only confirms that each mutated statement is false there).
import json, sys
M32 = 4294967296
def not5(x): return x ^ 31
def max_lane(lane, seg, cv): return (lane & seg) | (cv & not5(seg))
def min_lane(lane, seg): return lane & seg
def raw_j(mode, lane, bv, seg):
    if mode == 0: return max(lane - bv, 0)            # natural subtraction
    if mode == 1: return lane + bv
    if mode == 2: return lane ^ bv
    return min_lane(lane, seg) | (bv & not5(seg))
def raw_p(mode, lane, bv, cv, seg):
    if mode == 0: return bv + max_lane(lane, seg, cv) <= lane
    return raw_j(mode, lane, bv, seg) <= max_lane(lane, seg, cv)
def pval(mode, lane, b, c): return raw_p(mode, lane, b % 32, c % 32, c // 256 % 32)
def j(mode, lane, b, c): return raw_j(mode, lane, b % 32, c // 256 % 32) if pval(mode, lane, b, c) else lane
def cuda_c(mode, w): return max(32 - w, 0) * 256 + (0 if mode == 0 else 31)
def xor_step(b, x): return lambda l: (x(l) + x(j(2, l, b, cuda_c(2, 32)))) % M32
def lit_step(b, x, op=lambda a, c: a ^ c): return lambda l: (x(l) + x(op(l, b))) % M32
def down_step(b, x): return lambda l: (x(l) + x(j(1, l, b, cuda_c(1, 32)))) % M32
def model_xor_allreduce(v):
    x = v
    for b in (16, 8, 4, 2, 1): x = xor_step(b, x)
    return x
def lit_prog(v, offs):
    x = v
    for b in offs: x = lit_step(b, x)
    return x
ind = lambda k: (lambda q: 1 if q == k else 0)
W = lambda k: 2 ** k
r = {}
r["m01"] = {"lhs": 32 % 32 % 64, "rhs": 32 % 64}
r["m02"] = {"lhs": 16 % 16 % 32, "rhs": 16 % 32}
r["m03"] = {"claim": "pval false", "pval": pval(0, 0, 32, cuda_c(0, 32)), "j": j(0, 0, 32, cuda_c(0, 32))}
r["m04"] = {"claim": "pval true", "pval": pval(0, 0, 1, cuda_c(0, 32)), "j": j(0, 0, 1, cuda_c(0, 32))}
r["m05"] = {"claim": "pval false", "pval": pval(1, 0, 32, cuda_c(1, 32)), "j": j(1, 0, 32, cuda_c(1, 32))}
r["m06"] = {"claim": "j 32, pval true", "pval": pval(1, 1, 31, cuda_c(1, 32)), "j": j(1, 1, 31, cuda_c(1, 32))}
r["m07"] = {"claim": "j 32", "j": j(2, 0, 32, cuda_c(2, 32))}
r["m08"] = {"claim": "pval false", "pval": pval(2, 0, 0, cuda_c(2, 32))}
r["m09"] = {"claim": "pval false", "pval": pval(0, 0, 32, cuda_c(0, W(5))), "j": j(0, 0, 32, cuda_c(0, W(5)))}
r["m10"] = {"claim": "j 0, pval true", "pval": pval(0, 1, 1, cuda_c(0, W(0))), "j": j(0, 1, 1, cuda_c(0, W(0)))}
r["m11"] = {"claim": "j 33", "j": j(1, 0, 33, cuda_c(1, W(5)))}
r["m12"] = {"claim": "j 2, pval true", "pval": pval(1, 0, 2, cuda_c(1, W(1))), "j": j(1, 0, 2, cuda_c(1, W(1)))}
r["m13"] = {"claim": "j 7, pval true", "pval": pval(2, 1, 6, cuda_c(2, W(2))), "j": j(2, 1, 6, cuda_c(2, W(2)))}
r["m14"] = {"claim": "j 5, pval true", "pval": pval(2, 1, 4, cuda_c(2, W(2))), "j": j(2, 1, 4, cuda_c(2, W(2)))}
r["m15"] = {"claim": "j 5", "j": j(3, 0, 5, cuda_c(3, W(2)))}
r["m16"] = {"claim": "j 0", "j": j(3, 1, 0, cuda_c(3, W(0)))}
x = ind(32); r["m17"] = {"model_stage": xor_step(32, x)(0), "literal_stage": lit_step(32, x)(0)}
x = ind(0); r["m18"] = {"model_stage": xor_step(1, x)(1), "or_stage": lit_step(1, x, lambda a, c: a | c)(1)}
r["m19"] = {"model": model_xor_allreduce(ind(1))(0), "wrong_program": lit_prog(ind(1), (16, 8, 4, 2, 2))(0)}
r["m20"] = {"model_lane32": model_xor_allreduce(ind(32))(32), "literal_lane32": lit_prog(ind(32), (16, 8, 4, 2, 1))(32)}
r["m21"] = {"program": lit_prog(ind(31), (16, 8, 4, 2, 1))(0), "lane_sum_31": sum(ind(31)(q) for q in range(31))}
c27 = lambda q: 2 ** 27
r["m22"] = {"program": lit_prog(c27, (16, 8, 4, 2, 1))(0), "lane_sum_32": sum(c27(q) for q in range(32))}
r["m23"] = {"preimages_of_7": [l for l in range(32) if j(2, l, 6, cuda_c(2, W(2))) == 7]}
r["m24"] = {"preimages_of_31": [l for l in range(32) if j(2, l, 0, cuda_c(2, W(0))) == 31]}
x = ind(1); r["m25"] = {"stage": down_step(1, x)(0), "claim": (x(0) + x(0)) % M32}
x = ind(32); r["m26"] = {"stage": down_step(1, x)(31), "claim": (x(31) + x(32)) % M32}
r["m27"] = {"j": j(2, 5, 6, cuda_c(2, W(2)))}
r["m28"] = {"pval": pval(2, 1, 6, cuda_c(2, W(2)))}
y = ind(16); r["m29"] = {"model_stage_x0": xor_step(0, lambda q: 0)(16), "literal_stage_y": lit_step(0, y)(16)}
def four(v):
    x = v
    for b in (16, 8, 4, 2): x = xor_step(b, x)
    return x
r["m30"] = {"literal": lit_prog(ind(1), (16, 8, 4, 2, 1))(0), "four_model_stages": four(ind(1))(0)}
# the corrected statements at the same points (sanity: they hold)
ok = {
 "up_full_mod(0,32)": (j(0, 0, 32, cuda_c(0, 32)), pval(0, 0, 32, cuda_c(0, 32))) == (0 - 0, True),
 "down_full_mod(0,32)": (j(1, 0, 32, cuda_c(1, 32)), pval(1, 0, 32, cuda_c(1, 32))) == (0, True),
 "bfly_full_mod(0,32)": (j(2, 0, 32, cuda_c(2, 32)), pval(2, 0, 32, cuda_c(2, 32))) == (0, True),
 "idx_closed_mod(k=2,0,5)": j(3, 0, 5, cuda_c(3, 4)) == 0 // 4 * 4 + 5 % 4,
 "lit_eq_model_all_lanes(v=ind(7))": all(lit_prog(ind(7), (16, 8, 4, 2, 1))(l) == model_xor_allreduce(ind(7))(l) for l in range(32)),
}
json.dump({"counterexamples": r, "corrected_statements_hold_at_same_points": ok}, sys.stdout, indent=1)
print()
