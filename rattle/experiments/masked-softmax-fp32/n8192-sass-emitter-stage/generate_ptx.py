from pathlib import Path
# SPDX-License-Identifier: Apache-2.0
# Generates a single fixed-width sm75 PTX reference. This is not the
# Rattle emitter; the vendor assembler is the independent encoding oracle.
def make_ptx():
 a=[]
 def emit(s):a.append(s)
 emit(".version 7.5\n.target sm_75\n.address_size 64")
 emit(".visible .entry fwd_r6_blk256_v8_8192(\n    .param .u64 arg_x, .param .u64 arg_y,\n    .param .u32 arg_B, .param .u32 arg_N, .param .u32 arg_causal\n)\n.reqntid 256, 1, 1\n{")
 emit("    .reg .pred %p<8>;\n    .reg .b32 %r<24>;\n    .reg .b64 %rd<8>;\n    .reg .f32 %v<32>;\n    .reg .f32 %m, %tmp, %sum, %inv;\n    .shared .align 4 .b8 partial[32];")
 emit("    ld.param.u64 %rd0, [arg_x];\n    ld.param.u64 %rd1, [arg_y];\n    ld.param.u32 %r0, [arg_B];\n    ld.param.u32 %r1, [arg_N];\n    ld.param.u32 %r2, [arg_causal];")
 emit("    mov.u32 %r3, %ctaid.x;\n    mov.u32 %r4, %tid.x;\n    setp.ge.u32 %p0, %r3, %r0;\n    @%p0 bra DONE;\n    setp.ne.u32 %p0, %r1, 8192;\n    @%p0 bra DONE;")
 emit("    mul.wide.u32 %rd2, %r3, 32768;\n    mul.wide.u32 %rd3, %r4, 16;\n    add.u64 %rd4, %rd2, %rd3;\n    add.u64 %rd5, %rd0, %rd4;\n    add.u64 %rd6, %rd1, %rd4;")
 for group in range(8):
  regs=", ".join(f"%v{4*group+k}" for k in range(4))
  emit(f"    ld.global.v4.f32 {{{regs}}}, [%rd5+{4096*group}];")
 # The common causal==0 path bypasses the per-element mask code.
 emit("    setp.eq.u32 %p1, %r2, 0;\n    @%p1 bra MASK_DONE;\n    rem.u32 %r5, %r3, %r2;\n    add.u32 %r5, %r5, 1;\n    min.u32 %r5, %r5, 8192;\n    shl.b32 %r6, %r4, 2;")
 for i in range(32):
  group,k=divmod(i,4);off=1024*group+k
  emit(f"    add.u32 %r7, %r6, {off};\n    setp.ge.u32 %p2, %r7, %r5;\n    @%p2 mov.f32 %v{i}, 0fFF800000;")
 emit("MASK_DONE:")
 emit("    mov.f32 %m, %v0;")
 for i in range(1,32):emit(f"    max.f32 %m, %m, %v{i};")
 def warp_reduce(dst,op,ds):
  for d in ds:emit(f"    shfl.sync.bfly.b32 %tmp, {dst}, {d}, 31, 0xffffffff;\n    {op} {dst}, {dst}, %tmp;")
 # All eight warps participate at every CTA barrier, read all 8 partials.
 # The shared region is retired before reusing it.
 emit("    and.b32 %r8, %r4, 31;\n    setp.eq.u32 %p3, %r8, 0;\n    shr.u32 %r9, %r4, 5;\n    shl.b32 %r9, %r9, 2;\n    mov.u32 %r10, partial;\n    add.u32 %r11, %r10, %r9;\n    and.b32 %r12, %r4, 7;\n    shl.b32 %r12, %r12, 2;\n    add.u32 %r13, %r10, %r12;")
 warp_reduce("%m","max.f32",[16,8,4,2,1])
 emit("    @%p3 st.shared.f32 [%r11], %m;\n    bar.sync 0;\n    ld.shared.f32 %m, [%r13];\n    bar.sync 0;")
 warp_reduce("%m","max.f32",[4,2,1])
 # Uniform all-masked policy avoids -inf - -inf or 0/0.
 emit("    setp.eq.f32 %p4, %m, 0fFF800000;\n    @%p4 bra ALL_MASKED;")
 for i in range(32):
  emit(f"    sub.rn.f32 %v{i}, %v{i}, %m;\n    mul.rn.f32 %v{i}, %v{i}, 0f3FB8AA3B;\n    ex2.approx.ftz.f32 %v{i}, %v{i};")
 emit("    mov.f32 %sum, %v0;")
 for i in range(1,32):emit(f"    add.rn.f32 %sum, %sum, %v{i};")
 warp_reduce("%sum","add.rn.f32",[16,8,4,2,1])
 emit("    @%p3 st.shared.f32 [%r11], %sum;\n    bar.sync 0;\n    ld.shared.f32 %sum, [%r13];\n    bar.sync 0;")
 warp_reduce("%sum","add.rn.f32",[4,2,1])
 emit("    rcp.approx.ftz.f32 %inv, %sum;")
 for i in range(32):emit(f"    mul.rn.f32 %v{i}, %v{i}, %inv;")
 emit("    bra STORE;\nALL_MASKED:")
 for i in range(32):emit(f"    mov.f32 %v{i}, 0f00000000;")
 emit("STORE:")
 for group in range(8):
  regs=", ".join(f"%v{4*group+k}" for k in range(4))
  emit(f"    st.global.v4.f32 [%rd6+{4096*group}], {{{regs}}};")
 emit("DONE:\n    ret;\n}")
 return "\n".join(a)+"\n"
if __name__=="__main__":
 Path("candidate.ptx").write_text(make_ptx())

