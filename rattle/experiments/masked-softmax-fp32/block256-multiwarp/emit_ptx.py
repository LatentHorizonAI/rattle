from pathlib import Path
s=[""".version 8.0
.target sm_75
.address_size 64
.visible .entry softmax_block256(.param .u64 XG,.param .u64 PV)
.reqntid 256,1,1
{
 .reg .pred %p<3>;
 .reg .b32 %r<8>;
 .reg .b64 %rd<10>;
 .reg .f32 %f<24>;
 .shared .align 4 .b8 partial[32];
 mov.u32 %r0,%tid.x;
 and.b32 %r1,%r0,31;
 shr.u32 %r2,%r0,5;
 and.b32 %r3,%r1,7;
 setp.eq.u32 %p0,%r1,0;
 mul.wide.u32 %rd0,%r0,8;
 ld.param.u64 %rd1,[XG];
 ld.param.u64 %rd2,[PV];
 add.u64 %rd3,%rd1,%rd0;
 add.u64 %rd4,%rd2,%rd0;
 mov.u64 %rd5,partial;
 mul.wide.u32 %rd6,%r2,4;
 mul.wide.u32 %rd7,%r3,4;
 add.u64 %rd8,%rd5,%rd6;
 add.u64 %rd9,%rd5,%rd7;
 ld.global.v2.f32 {%f0,%f1},[%rd3];
 mov.f32 %f2,%f0;
"""]
def shfl(f,ds,op):
 for d in ds:
  s.append(f" mov.b32 %r4,%f{f};\n shfl.sync.bfly.b32 %r5,%r4,{d},31,0xffffffff;\n mov.b32 %f23,%r5;\n {op} %f{f},%f{f},%f23;\n")
def reduce(f,op):
 shfl(f,[16,8,4,2,1],op)
 s.append(f""" @%p0 st.shared.f32 [%rd8],%f{f};
 bar.sync 0;
 ld.shared.f32 %f{f},[%rd9];
 bar.sync 0;
""")
 shfl(f,[4,2,1],op)
reduce(2,'max.f32')
s.append("""
 sub.rn.f32 %f3,%f0,%f2;
 mul.rn.f32 %f3,%f3,0f3FB8AA3B;
 ex2.approx.ftz.f32 %f4,%f3;
 mov.f32 %f5,%f4;
""")
reduce(5,'add.rn.f32')
s.append("""
 rcp.approx.ftz.f32 %f6,%f5;
 mul.rn.f32 %f7,%f4,%f6;
 mul.rn.f32 %f8,%f7,%f1;
""")
reduce(8,'add.rn.f32')
s.append("""
 sub.rn.f32 %f9,%f1,%f8;
 mul.rn.f32 %f10,%f7,%f9;
 st.global.v2.f32 [%rd4],{%f7,%f10};
 ret;
}
""")
Path('block_softmax.ptx').write_text(''.join(s))
