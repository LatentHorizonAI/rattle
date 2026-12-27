# Evidence for the M4 README's statements about NVIDIA's documented barrier / exit rules (2026-12-27 review).
# Fetches each page with urllib (no file but the JSON receipt is written), converts it to plain text and locates
# each rule with a short search phrase. To respect copyright it stores NO document text beyond the short
# locator phrases: for each hit it records the text offset, the length and the sha256 of the enclosing sentence
# (so anyone can re-fetch and confirm), and a paraphrase written by the reviewer.
# usage: python3 -I nvidia_docs_evidence.py OUT.json
import sys, re, html, json, hashlib, time, urllib.request

SOURCES = [
  ("ptx_isa_8.3", "https://docs.nvidia.com/cuda/archive/12.3.0/parallel-thread-execution/index.html", [
    ("exit_rule_8_3", r"exiting threads are holding up the barrier",
     "exit: as threads exit, barriers waiting on ALL threads of the CTA (or cluster) are checked; if the exiting "
     "threads are the only threads that have not reached such a barrier, the barrier is released."),
    ("exit_scope_8_3", r"barriers waiting on all threads are checked",
     "the exit rule is stated for barriers waiting on all threads (barrier{.cta} for all threads in the CTA)."),
    ("default_count", r"If no thread count is specified, all threads in the CTA participate",
     "bar/barrier: without operand b every thread of the CTA participates (the default, CTA-wide barrier)."),
    ("count_multiple", r"must be a multiple of the warp size",
     "bar/barrier: an explicit thread count b must be a multiple of the warp size (32)."),
    ("warp_marking", r"marks warps.{1,3}arrival at barrier",
     "bar/barrier: the executing thread waits for all non-exited threads of its own warp and the warp's arrival "
     "is marked (the documented counting is per warp; the M4 model counts single threads)."),
    ("sync_waits_nonexited", r"wait for non-exited threads of all other warps",
     "bar.sync / bar.red: the thread also waits for the non-exited threads of all other participating warps; "
     "bar.arrive does not wait for other warps."),
    ("aligned_divergence", r"evaluate the condition identically, otherwise behavior is undefined",
     "an aligned barrier (bar.sync = barrier.sync.aligned) in conditional code is allowed only if all threads of "
     "the CTA evaluate the condition identically; otherwise the behaviour is undefined."),
    ("bar_sync_is_aligned", r"bar\{\.cta\}\.sync is equivalent to barrier\{\.cta\}\.sync\.aligned",
     "bar{.cta}.sync is the .aligned form of barrier{.cta}.sync."),
    ("extra_arrivals", r"keep a warp from executing more barrier",
     "care is needed to keep a warp from executing more barrier instructions on the same barrier than intended "
     "before the barrier resets (the episode model allows one arrival per thread per generation)."),
  ]),
  ("ptx_isa_current", "https://docs.nvidia.com/cuda/parallel-thread-execution/index.html", [
    ("exit_rule_current", r"Barriers exclusively waiting on arrivals from exited threads",
     "exit (current PTX ISA): barriers that are exclusively waiting on arrivals from exited threads are always "
     "released. The text does not say which threads a barrier with an explicit count b is waiting on."),
    ("default_count", r"If no thread count is specified, all threads in the CTA participate",
     "unchanged: without operand b every thread of the CTA participates."),
    ("sync_waits_nonexited", r"wait for non-exited threads of all other warps",
     "unchanged: bar.sync / bar.red wait for the non-exited threads of the other participating warps."),
    ("aligned_divergence", r"evaluate the condition identically, otherwise behavior is undefined",
     "unchanged: divergent use of an aligned barrier is undefined behaviour."),
  ]),
  ("cuda_cpp_pg_11.0", "https://docs.nvidia.com/cuda/archive/11.0/cuda-c-programming-guide/index.html", [
    ("volta_per_thread", r"will not succeed until reached by all non-exited threads",
     "Compute Capability 7.x (Volta and Turing), Independent Thread Scheduling: __syncthreads() and bar.sync "
     "(and their derivatives) are enforced per thread and do not succeed until every non-exited thread of the "
     "block has reached the barrier."),
    ("its_heading", r"I\.6\.2\. Independent Thread Scheduling The Volta architecture",
     "the rule above is in section I.6.2 of the Compute Capability 7.x appendix, which covers sm_75."),
    ("syncthreads_conditional", r"only if the conditional evaluates identically across the entire thread block",
     "__syncthreads() in conditional code is allowed only if the condition evaluates identically across the "
     "whole block; otherwise the code is likely to hang or behave unexpectedly."),
  ]),
]

def plain(raw):
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw)))

def sentence(txt, i, j):
    a = txt.rfind(". ", 0, i); a = 0 if a < 0 else a + 2
    b = txt.find(". ", j); b = len(txt) if b < 0 else b + 1
    return txt[a:b]

out = {"schema": "m4-barrier.nvidia_docs_evidence.v1", "generated_by": "extras/docs-evidence/nvidia_docs_evidence.py",
       "note": "No document text is stored except the short locator patterns; sentence_sha256 is the sha256 of the "
               "UTF-8 sentence that contains the match, after the plain-text normalisation in this script.",
       "sources": []}
for name, url, locs in SOURCES:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) python-urllib"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=90) as r:
        status, data = r.status, r.read()
    txt = plain(data.decode("utf-8", "replace"))
    title = re.search(r"(?is)<title>(.*?)</title>", data.decode("utf-8", "replace"))
    src = {"name": name, "url": url, "fetched_at_unix": round(t0, 1), "http_status": status, "bytes": len(data),
           "sha256": hashlib.sha256(data).hexdigest(), "title": html.unescape(title.group(1).strip()) if title else None,
           "text_chars": len(txt), "locators": []}
    for key, pat, para in locs:
        m = re.search(pat, txt)
        ent = {"key": key, "pattern": pat, "found": bool(m), "paraphrase": para}
        if m:
            s = sentence(txt, m.start(), m.end())
            ent.update({"text_offset": m.start(), "sentence_chars": len(s),
                        "sentence_sha256": hashlib.sha256(s.encode("utf-8")).hexdigest()})
        src["locators"].append(ent)
    out["sources"].append(src)
out["all_found"] = all(l["found"] for s in out["sources"] for l in s["locators"])
json.dump(out, open(sys.argv[1], "w"), indent=1)
print("all_found", out["all_found"], [(s["name"], s["http_status"], s["bytes"], [l["key"] for l in s["locators"] if not l["found"]]) for s in out["sources"]])
