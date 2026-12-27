# Quick reachability probe (no files written): fetch a page and report size + sha256.
import sys, hashlib, urllib.request
url = sys.argv[1]
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) python-urllib"})
with urllib.request.urlopen(req, timeout=60) as r:
    data = r.read()
    print(r.status, len(data), hashlib.sha256(data).hexdigest())
