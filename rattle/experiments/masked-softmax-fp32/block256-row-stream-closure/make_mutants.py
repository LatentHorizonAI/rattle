from pathlib import Path
import sys
D=Path(sys.argv[1]); s=(D/'Attention.antt').read_text()
mutants=[["omit-final-mass","(state_sl (stream_scan state_zero xs) ≡ SL) ×\n    (state_su (stream_scan state_zero xs) ≡ SU) ×","(SL ≡ SL) ×\n    (SU ≡ SU) ×"],["omit-final-mean","(ML ≡ computed_ML (stream_scan state_zero xs)) ×\n    (MU ≡ computed_MU (stream_scan state_zero xs))","(ML ≡ ML) ×\n    (MU ≡ MU)"],["accept-255-lanes","(bytes ≡ frame_bytes xs) × (lane_count xs ≡ 256) ×","(bytes ≡ frame_bytes xs) × (lane_count xs ≡ 255) ×"],["omit-negative-sign","lane_contrib (minus,l,u,b,lo,hi) = (l,u,b,zero,zero,lo,hi)","lane_contrib (minus,l,u,b,lo,hi) = (l,u,b,lo,hi,zero,zero)"],["omit-seven-claim-equality","AllClaims ((supplied,recomputed) ∷ xs) = (supplied ≡ recomputed) × AllClaims xs","AllClaims ((supplied,recomputed) ∷ xs) = (supplied ≡ supplied) × AllClaims xs"]]
for n,a,b in mutants:
 assert s.count(a)==1,(n,s.count(a))
 f=D/n; f.mkdir(); (f/'Attention.antt').write_text(s.replace(a,b,1))

