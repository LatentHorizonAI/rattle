from pathlib import Path
s=""".version 8.0
.target sm_75
.address_size 64
.visible .entry softmax_warp32(.param .u64 XG,.param .u64 PV)
.reqntid 32,1,1
{
 .reg .b32 %r<8>;
 .reg .b64 %rd<6>;
 .reg .f32 %f<40>;
 mov.u32 %r0,%tid.x;
 mul.wide.u32 %rd0,%r0,8;
 ld.param.u64 %rd1,[XG];
 ld.param.u64 %rd2,[PV];
 add.u64 %rd3,%rd1,%rd0;
 add.u64 %rd4,%rd2,%rd0;
 ld.global.v2.f32 {%f0,%f1},[%rd3];
 mov.f32 %f2,%f0;
"""
def reduce(start,op):
 global s
 for i,d in enumerate([16,8,4,2,1]):
  s+=f" mov.b32 %r1,%f{start+i};\n shfl.sync.bfly.b32 %r2,%r1,{d},31,0xffffffff;\n mov.b32 %f38,%r2;\n {op} %f{start+i+1},%f{start+i},%f38;\n"
reduce(2,'max.f32')
s+="""
 sub.rn.f32 %f8,%f0,%f7;
 mul.rn.f32 %f9,%f8,0f3FB8AA3B;
 ex2.approx.ftz.f32 %f10,%f9;
 mov.f32 %f11,%f10;
"""
reduce(11,'add.rn.f32')
s+="""
 rcp.approx.ftz.f32 %f17,%f16;
 mul.rn.f32 %f18,%f10,%f17;
 mul.rn.f32 %f19,%f18,%f1;
"""
reduce(19,'add.rn.f32')
s+="""
 sub.rn.f32 %f25,%f1,%f24;
 mul.rn.f32 %f26,%f18,%f25;
 st.global.v2.f32 [%rd4],{%f18,%f26};
 ret;
}
"""
Path('warp_softmax.ptx').write_text(s)
