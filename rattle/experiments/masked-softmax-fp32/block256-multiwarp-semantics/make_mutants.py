from pathlib import Path
import sys
d=Path(__file__).parent
src=(d/'Butterfly.antt').read_text()
mutants={
 'writer':('writer w = 32 * w','writer w = 16 * w'),
 'reader':('read_offset t = 4 * (t % 8)','read_offset t = 8 * (t % 8)'),
 'reuse':('retire_bar zero = 36','retire_bar zero = 44'),
 'missing-thread':('FullParticipation arrived = (e t : ℕ) → e < 6 → t < 256','FullParticipation arrived = (e t : ℕ) → e < 6 → t < 255'),
 'omitted-delta':('c2 op f = step 2 op (c4 op f)','c2 op f = c4 op f'),
}
for n,(a,b) in mutants.items():
 assert src.count(a)==1,n
 (d/f'mutant-{n}.antt').write_text(src.replace(a,b))
