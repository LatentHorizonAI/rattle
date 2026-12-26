# SPDX-License-Identifier: Apache-2.0
# Fixed one-CTA, 256-thread masked softmax; balanced adjacent tree.
from pathlib import Path
s=['''.version 8.0
.target sm_75
.address_size 64
.visible .entry masked_softmax_tree256(
 .param .u64 X, .param .u64 G, .param .u64 M,
 .param .u64 P, .param .u64 V, .param .u64 STATUS)
.reqntid 256,1,1
{
 .reg .pred %p<12>;
 .reg .b32 %r<20>;
 .reg .b64 %rd<12>;
 .reg .f32 %f<20>;
 .shared .align 4 .b8 buf[1024];
 mov.u32 %r0,%tid.x;
 mul.wide.u32 %rd0,%r0,4;
 ld.param.u64 %rd1,[X];
 ld.param.u64 %rd2,[G];
 ld.param.u64 %rd3,[M];
 ld.param.u64 %rd4,[P];
 ld.param.u64 %rd5,[V];
 ld.param.u64 %rd6,[STATUS];
 add.u64 %rd1,%rd1,%rd0;
 add.u64 %rd2,%rd2,%rd0;
 add.u64 %rd3,%rd3,%rd0;
 add.u64 %rd4,%rd4,%rd0;
 add.u64 %rd5,%rd5,%rd0;
 mov.u64 %rd7,buf;
 add.u64 %rd8,%rd7,%rd0;
 ld.global.u32 %r1,[%rd1];
 ld.global.u32 %r2,[%rd2];
 ld.global.u32 %r3,[%rd3];
 and.b32 %r4,%r1,2147483647;
 and.b32 %r5,%r2,2147483647;
 setp.eq.u32 %p0,%r3,1;
 setp.gt.u32 %p1,%r3,1;
 setp.ge.u32 %p2,%r4,2139095040;
 setp.gt.u32 %p3,%r5,1233125376;
 or.pred %p4,%p2,%p3;
 and.pred %p4,%p4,%p0;
 or.pred %p4,%p4,%p1;
 selp.u32 %r6,1,0,%p4;
 st.shared.u32 [%rd8],%r6;
 bar.sync 0;
''']
def reduce(name,typ,op):
 for k in range(8):
  d=1<<k
  s.append(f''' and.b32 %r7,%r0,{2*d-1};
 setp.ne.u32 %p5,%r7,0;
 @%p5 bra {name}_{k};
 ld.shared.{typ} %{'r8' if typ=='u32' else 'f8'},[%rd8];
 ld.shared.{typ} %{'r9' if typ=='u32' else 'f9'},[%rd8+{4*d}];
 {op} %{'r8' if typ=='u32' else 'f8'},%{'r8' if typ=='u32' else 'f8'},%{'r9' if typ=='u32' else 'f9'};
 st.shared.{typ} [%rd8],%{'r8' if typ=='u32' else 'f8'};
{name}_{k}:
 bar.sync 0;
''')
reduce('BAD','u32','or.b32')
s.append(''' ld.shared.u32 %r6,[%rd7];
 bar.sync 0;
 setp.ne.u32 %p6,%r6,0;
 @%p6 bra INVALID;
 mov.b32 %f0,%r1;
 selp.f32 %f1,%f0,0fFF800000,%p0;
 st.shared.f32 [%rd8],%f1;
 bar.sync 0;
''')
reduce('MAX','f32','max.f32')
s.append(''' ld.shared.f32 %f2,[%rd7];
 bar.sync 0;
 setp.eq.f32 %p6,%f2,0fFF800000;
 @%p6 bra INVALID;
 mov.f32 %f3,0f00000000;
 @!%p0 bra MASK_EXP;
 sub.rn.f32 %f3,%f0,%f2;
 mul.rn.f32 %f3,%f3,0f3FB8AA3B;
 ex2.approx.f32 %f3,%f3;
MASK_EXP:
 st.shared.f32 [%rd8],%f3;
 bar.sync 0;
''')
reduce('SUM','f32','add.rn.f32')
s.append(''' ld.shared.f32 %f4,[%rd7];
 bar.sync 0;
 rcp.approx.f32 %f4,%f4;
 mul.rn.f32 %f5,%f3,%f4;
 mov.f32 %f6,0f00000000;
 mov.b32 %f7,%r2;
 @%p0 mul.rn.f32 %f6,%f5,%f7;
 st.shared.f32 [%rd8],%f6;
 bar.sync 0;
''')
reduce('DOT','f32','add.rn.f32')
s.append(''' ld.shared.f32 %f10,[%rd7];
 mov.f32 %f11,0f00000000;
 @!%p0 bra MASK_VJP;
 sub.rn.f32 %f11,%f7,%f10;
 mul.rn.f32 %f11,%f11,%f5;
MASK_VJP:
 st.global.f32 [%rd4],%f5;
 st.global.f32 [%rd5],%f11;
 setp.eq.u32 %p7,%r0,0;
 @%p7 st.global.u32 [%rd6],1;
 ret;
INVALID:
 setp.eq.u32 %p7,%r0,0;
 mov.u32 %r10,0;
 @%p7 st.global.u32 [%rd6],%r10;
 ret;
}
'''.replace('st.global.u32 [%rd6],1;', 'mov.u32 %r10,1;\n @%p7 st.global.u32 [%rd6],%r10;'))
Path(__file__).with_name('tree256.ptx').write_text(''.join(s))

