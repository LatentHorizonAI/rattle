#!/usr/bin/env python3
"""Derive t5v2/ptx_interp_v2.py from silicon/ptx_interp.py (unchanged copy in t5v2/ptx_interp.py).
Adds: special registers %globaltimer_lo and %clock (fake monotone time = engine instruction count, so
spin-on-timer code terminates and is testable; NOT a model of real timing), and tolerance of the PTX
performance directives .maxnreg/.maxntid/.minnctapersm between an entry's parameter list and its body.
Every replacement must apply exactly once."""
import sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read()
reps = [
 ("         'nctaid.x', 'nctaid.y', 'nctaid.z', 'laneid', 'warpid', 'smid', 'nwarpid', 'nsmid'}",
  "         'nctaid.x', 'nctaid.y', 'nctaid.z', 'laneid', 'warpid', 'smid', 'nwarpid', 'nsmid',\n"
  "         'globaltimer_lo', 'clock'}\n\n\n"
  "class _SR(dict):\n"
  "    \"\"\"per-thread special registers; the timer registers read the engine's instruction count\"\"\"\n"
  "    def __missing__(self, k):\n"
  "        if k == 'globaltimer_lo':\n"
  "            return (self.eng.executed >> 12 << 12) & 0xFFFFFFFF   # coarse ticks, like the GPU's ~1 us update\n"
  "        if k == 'clock':\n"
  "            return self.eng.executed & 0xFFFFFFFF\n"
  "        raise KeyError(k)"),
 ("                                th.sr = {'tid.x': tx,",
  "                                th.sr = _SR({'tid.x': tx,"),
 ("                                         'nsmid': self.nsm}",
  "                                         'nsmid': self.nsm})\n"
  "                                th.sr.eng = self"),
 ("            i += 1\n            if lines[i].strip() != '{':",
  "            i += 1\n            while re.match(r'^\\.(maxnreg|maxntid|minnctapersm)\\b', lines[i].strip()):\n"
  "                i += 1\n            if lines[i].strip() != '{':"),
]
for a, b in reps:
    n = t.count(a)
    if n != 1:
        raise SystemExit('replacement applies %d times: %r' % (n, a[:60]))
    t = t.replace(a, b)
t = t.replace('"""ptx_interp.py -- interpreter', '"""ptx_interp_v2.py (t5v2: + %globaltimer_lo/%clock, entry directives) -- interpreter', 1)
open(dst, 'w').write(t)
print('wrote', dst)
