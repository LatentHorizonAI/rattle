# Read-only helper: print N characters of a page's plain text starting at the k-th match of a pattern.
import sys, re, html, urllib.request
url, pat, k, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
off = int(sys.argv[5]) if len(sys.argv) > 5 else 0
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) python-urllib"})
raw = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw)))
ms = list(re.finditer(pat, txt))
print(len(ms), "matches")
m = ms[k]
print(txt[m.start() + off: m.start() + off + n])
