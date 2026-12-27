# Read-only helper: fetch a documentation page, convert it to plain text and print short windows around
# keyword matches (for the reviewer to read; nothing is saved).
import sys, re, html, urllib.request
url, pats = sys.argv[1], sys.argv[2:]
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) python-urllib"})
raw = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
txt = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
txt = re.sub(r"\s+", " ", txt)
W = int(__import__("os").environ.get("W", "700"))
for p in pats:
    for m in re.finditer(p, txt):
        s = max(0, m.start() - W); e = min(len(txt), m.end() + W)
        print(f"=== [{p}] @ {m.start()}\n{txt[s:e]}\n")
