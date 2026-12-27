# SPDX-License-Identifier: Apache-2.0
# Writes m2-warp/README.md from extras/tools/README.v2.template.md and the receipts in receipts/v2/.
# Refuses (exit 1, README untouched) unless both extras receipts passed and every extras mutant was REJECTED,
# with at least two per targeted theorem. Keeps the pre-review README as README_v1.md (only if that is the
# exact pre-review file, sha256 below).
import hashlib, json, os, re, shutil, sys
M2 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R = os.path.join(M2, "receipts", "v2")
PRE_REVIEW_README_SHA = "43f11e38dc97087270021876131e850964fef3fa1cc9512e6006dc7392fb7b2f"
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def die(msg): sys.exit("fill_readme_v2: " + msg)
chk = open(os.path.join(R, "extras_check.txt"), encoding="utf-8").read()
dual = open(os.path.join(R, "extras_dual_kernel.txt"), encoding="utf-8").read()
if not re.search(r"^ANTT_CHECK_RC=0$", chk, re.M): die("extras check did not pass")
if not re.search(r"^ANTT_CORE_DUAL_RC=0$", dual, re.M) or not re.search(r"^passed$", dual, re.M): die("dual kernel did not pass")
th = open(os.path.join(R, "extras_theory_sha256.txt"), encoding="utf-8").read()
if "BYTE_IDENTICAL" not in th or th.count("cc96caff2ee02cd7ebe17f4cc0e2deb5bf835834045a3e19c77642afe5886581") != 2: die("theory copy differs")
def decl(f):
    m = re.search(r"^src/%s: (\d+) declaration\(s\) admitted, (\d+) rejected, (\d+) with holes" % re.escape(f), chk, re.M)
    if not m: die("no summary for " + f)
    return tuple(int(x) for x in m.groups())
gw, co = decl("GpuWarp.antt"), decl("Corollaries.antt")
lib = re.search(r"library `gpumodel`: (\d+) module\(s\), (\d+) declaration\(s\) admitted, (\d+) not", chk)
if gw[1:] != (0, 0) or co[1:] != (0, 0) or not lib or lib.group(3) != "0": die("rejections or holes in the extras check")
mods = re.findall(r"^\"[^\"]+\": (\d+) modules checked", dual, re.M)
items = re.search(r"^checked: (\d+) items", dual, re.M)
nat = re.search(r"items that took an answer from native code: (\d+)", dual)
kern = re.findall(r"^kernel: (\w+)", dual, re.M)
if kern != ["new", "proved"] or not items or not nat or len(set(mods)) != 1: die("unexpected dual-kernel output")
n_items, n_nat, n_mods = int(items.group(1)), int(nat.group(1)), int(mods[0])
mut = json.load(open(os.path.join(R, "extras_mutants.json"), encoding="utf-8"))
if mut["total"] != mut["rejected"] or not mut["every_target_has_at_least_2_rejected"]: die("not every mutant was rejected")
fmt = lambda n: "{:,}".format(n)
def cell(s, n=None):
    s = (s or "").replace("|", "\\|").replace("\n", " ")
    return (s[:n] + " …") if n and len(s) > n else s
rows = ["| id | target | kind | wrong variant | why it is false | exit | first error (abridged) |", "|---|---|---|---|---|---|---|"]
for r in mut["mutants"]:
    rows.append("| %s | `%s` | %s | %s | %s | %s (%s) | %s |" % (r["id"], r["target"], r["kind"], cell(r["what"]), cell(r["why_false"]),
                r["exit"], r["verdict"], cell(r["first_error"], 150)))
per = mut["rejected_per_target"]
sentence = ("All %d wrong variants of the corollaries are rejected, at least two for each new theorem (%s); "
            "see `receipts/v2/extras_mutants.json`." % (mut["total"], ", ".join("`%s` %d" % (k, v) for k, v in sorted(per.items()))))
sub = {
 "EXTRAS_SUMMARY": "`GpuWarp.antt` %d and `Corollaries.antt` %d declarations admitted, 0 rejected, 0 with holes, %d in the library" % (gw[0], co[0], int(lib.group(2))),
 "EXTRAS_DUAL": "both kernels (new, proved) checked %d modules and %s items, %s of them answered by the native ℕ extension, and passed" % (n_mods, fmt(n_items), fmt(n_nat)),
 "EXTRAS_NATIVE": "%s of the %s kernel items took an answer from native code" % (fmt(n_nat), fmt(n_items)),
 "EXTRAS_NATIVE_SHORT": "%s of %s kernel items" % (fmt(n_nat), fmt(n_items)),
 "EXTRAS_MUT_TOTAL": str(mut["total"]), "EXTRAS_MUT_REJ": str(mut["rejected"]),
 "EXTRAS_MUT_TABLE": "\n".join(rows), "EXTRAS_MUT_SENTENCE": sentence,
 "SHA_extras_check": "`%s`" % sha(os.path.join(R, "extras_check.txt")),
 "SHA_extras_dual": "`%s`" % sha(os.path.join(R, "extras_dual_kernel.txt")),
 "SHA_extras_theory": "`%s`" % sha(os.path.join(R, "extras_theory_sha256.txt")),
 "SHA_extras_mutants": "`%s`" % sha(os.path.join(R, "extras_mutants.json")),
 "SHA_extras_cx": "`%s`" % sha(os.path.join(R, "extras_mutant_counterexamples.json")),
 "SHA_native_v2": "`%s`" % sha(os.path.join(R, "native_test.json")),
 "SHA_native_v2_log": "`%s`" % sha(os.path.join(R, "native_test.log")),
 "SHA_corollaries": "`%s`" % sha(os.path.join(M2, "extras", "corollaries", "src", "Corollaries.antt")),
 "SHA_extras_lib": "`%s`" % sha(os.path.join(M2, "extras", "corollaries", "src", "Lib.antt")),
 "SHA_extras_proj": "`%s`" % sha(os.path.join(M2, "extras", "corollaries", "antt-project.json")),
}
t = open(os.path.join(M2, "extras", "tools", "README.v2.template.md"), encoding="utf-8").read()
for k, v in sub.items():
    t = t.replace("{{%s}}" % k, v)
left = re.findall(r"\{\{[A-Za-z0-9_]+\}\}", t)
if left: die("unfilled: %r" % left)
readme, v1 = os.path.join(M2, "README.md"), os.path.join(M2, "README_v1.md")
if not os.path.exists(v1):
    if sha(readme) != PRE_REVIEW_README_SHA: die("README.md is not the pre-review file; README_v1.md not made")
    shutil.copyfile(readme, v1)
if sha(v1) != PRE_REVIEW_README_SHA: die("README_v1.md is not the pre-review README")
with open(readme, "w", encoding="utf-8") as f: f.write(t)
print(json.dumps({k: (v if len(v) < 200 else v[:200] + "…") for k, v in sub.items() if k != "EXTRAS_MUT_TABLE"}, ensure_ascii=False, indent=1))
print("README.md written:", len(t.encode()), "bytes, sha256", sha(readme))
