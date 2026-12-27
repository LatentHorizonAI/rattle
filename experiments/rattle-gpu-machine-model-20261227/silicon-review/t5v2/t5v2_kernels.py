#!/usr/bin/env python3
"""t5v2_kernels.py -- PTX text (.version 7.5, .target sm_75) of the T5v2 litmus kernels.

One kernel per catalogue test (t5v2_litNN) plus t5v2_gather.  Safety by construction:
  * no CTA barrier (bar.sync / bar.arrive) and no warp collective is used at all;
  * every loop has a fixed bound: rounds (p_rounds), pre-stress (p_pre), go-word poll (p_spinmax),
    %globaltimer spin (p_tspinmax), programmed delay (<= dmask cycles, iteration cap 8192),
    stress (p_siters, and it stops early when the done flag is seen);
  * every control decision of a testing warp is uniform across its lanes (role, group, round,
    delay, go word, timer value), so no lane waits on another lane of its own warp.
The litmus memory operations are emitted exactly as in kernels._lit_role of M7 (st/ld .relaxed or
.release/.acquire at .gpu scope, fence.acq_rel.gpu / fence.sc.gpu) on x = loc + ik*bsz and
y = x + yoff (separate 128-byte lines; yoff = 128 B as in M7, or 256 B, 512 B, 1 KB per launch).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silicon_ref as R  # noqa: E402

HEADER = '.version 7.5\n.target sm_75\n.address_size 64\n\n'
REGS = ['.reg .pred %p<40>;', '.reg .b32 %r<128>;', '.reg .b64 %rd<48>;', '.reg .b32 %q<4>;']
U32P = ['p_nroles', 'p_rounds', 'p_ninst', 'p_ntw', 'p_spinmax', 'p_tspinmax', 'p_margin', 'p_seed',
        'p_dm0', 'p_dm1', 'p_dm2', 'p_dm3', 'p_smode', 'p_spat', 'p_tn', 'p_tstride', 'p_smask', 'p_siters', 'p_pre']
U64P = ['p_loc', 'p_assign', 'p_regs', 'p_tim', 'p_sync', 'p_stat', 'p_scratch']
U32X = [('p_bsz', 90), ('p_yoff', 91)]     # instance block bytes (2 * x-y distance) and y offset in bytes
PARAMS = [('u64', n) for n in U64P] + [('u32', n) for n in U32P] + [('u32', n) for n, _ in U32X]


def entry(name, params, body, maxnreg=64):
    out = ['.visible .entry %s(' % name]
    out.append(',\n'.join('\t.param .%s %s' % (t, n) for t, n in params))
    out.append(')')
    if maxnreg:
        out.append('.maxnreg %d' % maxnreg)
    out.append('{')
    for r in REGS:
        out.append('\t' + r)
    out.append('')
    for line in body:
        out.append(line if line.endswith(':') else '\t' + line)
    out.append('}')
    return '\n'.join(out) + '\n'


def role_lines(test, r):
    """litmus ops of role r; loaded values clamped to a byte; %r39 = %clock after the loaded values
    are available (the min.u32 depends on each load), then the bytes are stored."""
    out = []
    loaded = []
    for op in test['threads'][r]:
        if op[0] == 'st':
            sem = 'relaxed' if op[1] == 'rlx' else 'release'
            addr = '%rd12' if op[2] == 'x' else '%rd13'
            out += ['mov.u32 %%r30, %d;' % op[3], 'st.%s.gpu.global.u32 [%s], %%r30;' % (sem, addr)]
        elif op[0] == 'ld':
            sem = 'relaxed' if op[1] == 'rlx' else 'acquire'
            addr = '%rd12' if op[2] == 'x' else '%rd13'
            out.append('ld.%s.gpu.global.u32 %%q%d, [%s];' % (sem, op[3], addr))
            loaded.append(op[3])
        elif op[0] == 'fence':
            out.append('fence.%s.gpu;' % ('acq_rel' if op[1] == 'ar' else 'sc'))
        else:
            raise ValueError(op)
    for k in loaded:
        out.append('min.u32 %%r%d, %%q%d, 255;' % (100 + k, k))
    out.append('mov.u32 %r39, %clock;')
    for k in loaded:
        out.append('st.global.u8 [%%rd14+%d], %%r%d;' % (k, 100 + k))
    return out


def lit_kernel(test):
    tid = test['id']
    P = 'V%02d_' % tid
    nr = len(test['threads'])
    b = ['ld.param.u64 %%rd%d, [%s];' % (i + 1, n) for i, n in enumerate(U64P)]
    b += ['cvta.to.global.u64 %%rd%d, %%rd%d;' % (i, i) for i in range(1, 8)]
    b += ['ld.param.u32 %%r%d, [%s];' % (40 + i, n) for i, n in enumerate(U32P)]
    b += ['ld.param.u32 %%r%d, [%s];' % (r, n) for n, r in U32X]
    b += ['cvt.u64.u32 %rd25, %r91;']
    # r40 nroles r41 K r42 N r43 ntw r44 spinmax r45 tspinmax r46 margin r47 seed r48-51 dmask
    # r52 smode r53 pattern r54 tn r55 tstride r56 smask r57 siters r58 pre
    b += ['mov.u32 %r1, %ctaid.x;', 'mov.u32 %r2, %ntid.x;', 'mov.u32 %r3, %tid.x;',
          'mad.lo.u32 %r4, %r1, %r2, %r3;',
          'mov.u32 %r5, %laneid;', 'mov.u32 %r6, %smid;',
          'setp.eq.u32 %p10, %r5, 0;',
          'mul.wide.u32 %rd18, %r41, 256;', 'add.s64 %rd18, %rd5, %rd18;',   # finish counter
          'add.s64 %rd19, %rd18, 128;',                                       # done flag
          'add.s64 %rd20, %rd18, 256;',                                       # current round word
          'mul.lo.u32 %r12, %r4, 0x9E3779B1;', 'xor.b32 %r12, %r12, %r47;',   # per-thread LCG state
          'mul.wide.u32 %rd10, %r4, 4;', 'add.s64 %rd10, %rd2, %rd10;',
          'ld.global.u32 %r7, [%rd10];',
          'setp.eq.u32 %p1, %r7, 0xffffffff;',
          '@%p1 bra ' + P + 'STRESS;',
          'shr.u32 %r8, %r7, 2;', 'and.b32 %r9, %r7, 3;', 'shr.u32 %r10, %r8, 5;',
          'sub.u32 %r21, %r43, 1;',
          'mov.u32 %r11, 0;',
          P + 'ROUND:',
          'setp.ge.u32 %p2, %r11, %r41;', '@%p2 bra ' + P + 'FINISH;',
          'mad.lo.u32 %r13, %r11, %r42, %r8;',
          'mul.wide.u32 %rd11, %r13, %r90;', 'add.s64 %rd12, %rd1, %rd11;', 'add.s64 %rd13, %rd12, %rd25;',
          'mul.wide.u32 %rd11, %r13, 4;', 'add.s64 %rd14, %rd3, %rd11;',
          'mad.lo.u32 %r14, %r13, %r40, %r9;',
          'mul.wide.u32 %rd11, %r14, 16;', 'add.s64 %rd15, %rd4, %rd11;',
          'mul.wide.u32 %rd11, %r11, 256;', 'add.s64 %rd16, %rd5, %rd11;', 'add.s64 %rd17, %rd16, 128;',
          'mov.u32 %r15, 0;',
          P + 'PRE:',
          'setp.ge.u32 %p3, %r15, %r58;', '@%p3 bra ' + P + 'ARRIVE;',
          'mad.lo.u32 %r12, %r12, 1664525, 1013904223;', 'shr.u32 %r16, %r12, 8;', 'and.b32 %r16, %r16, %r56;',
          'mul.wide.u32 %rd21, %r16, 4;', 'add.s64 %rd21, %rd7, %rd21;',
          'ld.volatile.global.u32 %r17, [%rd21];', 'add.u32 %r17, %r17, 1;', 'st.volatile.global.u32 [%rd21], %r17;',
          'add.u32 %r15, %r15, 1;', 'bra ' + P + 'PRE;',
          P + 'ARRIVE:',
          'mov.u32 %r20, 0xffffffff;',
          '@%p10 atom.relaxed.gpu.global.add.u32 %r20, [%rd16], 1;',
          'setp.eq.u32 %p11, %r20, %r21;',
          '@%p11 mov.u32 %r22, %globaltimer_lo;',
          '@%p11 add.u32 %r22, %r22, %r46;',
          '@%p11 or.b32 %r22, %r22, 1;',
          '@%p11 st.relaxed.gpu.global.u32 [%rd20], %r11;',
          '@%p11 st.relaxed.gpu.global.u32 [%rd17], %r22;',
          'mov.u32 %r23, 0;',
          P + 'POLL:',
          'ld.relaxed.gpu.global.u32 %r24, [%rd17];',
          'setp.ne.u32 %p12, %r24, 0;', '@%p12 bra ' + P + 'GOT;',
          'add.u32 %r23, %r23, 1;', 'setp.lt.u32 %p13, %r23, %r44;', '@%p13 bra ' + P + 'POLL;',
          '@%p10 red.relaxed.gpu.global.add.u32 [%rd6], 1;',
          'mov.u32 %r25, 1;', 'mov.u32 %r26, 0;', 'mov.u32 %r27, %globaltimer_lo;',
          'bra ' + P + 'REL;',
          P + 'GOT:',
          'mov.u32 %r25, 0;', 'mov.u32 %r26, 0;',
          P + 'TSPIN:',
          'mov.u32 %r27, %globaltimer_lo;',
          'sub.u32 %r28, %r27, %r24;', 'setp.ge.s32 %p14, %r28, 0;', '@%p14 bra ' + P + 'REL;',
          'add.u32 %r26, %r26, 1;', 'setp.lt.u32 %p15, %r26, %r45;', '@%p15 bra ' + P + 'TSPIN;',
          'or.b32 %r25, %r25, 4;', '@%p10 red.relaxed.gpu.global.add.u32 [%rd6+4], 1;',
          P + 'REL:',
          'mov.u32 %r29, %clock;',
          'setp.eq.u32 %p16, %r26, 0;', '@%p16 or.b32 %r25, %r25, 2;',
          'and.pred %p17, %p16, %p10;', '@%p17 red.relaxed.gpu.global.add.u32 [%rd6+20], 1;',
          'mul.lo.u32 %r31, %r11, 0x9E3779B1;', 'xor.b32 %r31, %r31, %r47;',
          'mul.lo.u32 %r32, %r10, 0x85EBCA77;', 'xor.b32 %r31, %r31, %r32;',
          'mul.lo.u32 %r32, %r9, 0xC2B2AE3D;', 'xor.b32 %r31, %r31, %r32;',
          'shr.u32 %r32, %r31, 16;', 'xor.b32 %r31, %r31, %r32;', 'mul.lo.u32 %r31, %r31, 0x7FEB352D;',
          'shr.u32 %r32, %r31, 15;', 'xor.b32 %r31, %r31, %r32;', 'mul.lo.u32 %r31, %r31, 0x846CA68B;',
          'shr.u32 %r32, %r31, 16;', 'xor.b32 %r31, %r31, %r32;',
          'and.b32 %r33, %r11, 3;',
          'setp.eq.u32 %p18, %r33, 1;', 'selp.u32 %r34, %r49, %r48, %p18;',
          'setp.eq.u32 %p18, %r33, 2;', 'selp.u32 %r34, %r50, %r34, %p18;',
          'setp.eq.u32 %p18, %r33, 3;', 'selp.u32 %r34, %r51, %r34, %p18;',
          'and.b32 %r34, %r31, %r34;',
          'mov.u32 %r35, 0;',
          P + 'DLY:',
          'mov.u32 %r36, %clock;', 'sub.u32 %r37, %r36, %r29;', 'setp.ge.u32 %p19, %r37, %r34;',
          '@%p19 bra ' + P + 'GO;',
          'add.u32 %r35, %r35, 1;', 'setp.lt.u32 %p20, %r35, 8192;', '@%p20 bra ' + P + 'DLY;',
          P + 'GO:',
          'mov.u32 %r38, %clock;',
          'mov.u32 %r39, %r38;']
    for r in range(nr):
        b += ['setp.eq.u32 %%p4, %%r9, %d;' % r, '@%%p4 bra %sR%d;' % (P, r)]
    b.append('bra %sRDONE;' % P)
    for r in range(nr):
        b.append('%sR%d:' % (P, r))
        b += role_lines(test, r)
        b.append('bra %sRDONE;' % P)
    b += [P + 'RDONE:',
          'sub.u32 %r60, %r38, %r29;',
          'sub.u32 %r61, %r39, %r38;', 'min.u32 %r61, %r61, 65535;',
          'shl.b32 %r62, %r6, 24;',
          'and.b32 %r63, %r25, 255;', 'shl.b32 %r63, %r63, 16;',
          'or.b32 %r62, %r62, %r63;', 'or.b32 %r62, %r62, %r61;',
          'st.global.v4.u32 [%rd15], {%r27, %r29, %r60, %r62};',
          'add.u32 %r11, %r11, 1;',
          'bra ' + P + 'ROUND;',
          P + 'FINISH:',
          'mov.u32 %r20, 0xffffffff;',
          '@%p10 atom.relaxed.gpu.global.add.u32 %r20, [%rd18], 1;',
          'setp.eq.u32 %p11, %r20, %r21;',
          'mov.u32 %r64, 1;',
          '@%p11 st.relaxed.gpu.global.u32 [%rd19], %r64;',
          'red.relaxed.gpu.global.add.u32 [%rd6+8], %r64;',
          'ret;',
          P + 'STRESS:',
          'mov.u32 %r70, 0;',
          'setp.eq.u32 %p21, %r52, 3;', '@%p21 bra ' + P + 'SDONE;',
          'mov.u32 %r71, 0;',
          'shr.u32 %r72, %r4, 5;',
          'rem.u32 %r73, %r72, %r54;',
          'mul.lo.u32 %r73, %r73, %r55;',
          'add.u32 %r73, %r73, %r5;',
          'mul.wide.u32 %rd22, %r73, 4;', 'add.s64 %rd22, %rd7, %rd22;',
          'and.b32 %r74, %r5, 15;', 'shl.b32 %r74, %r74, 2;', 'add.u32 %r74, %r74, 64;',
          P + 'SLOOP:',
          'setp.ge.u32 %p22, %r70, %r57;', '@%p22 bra ' + P + 'SDONE;',
          'and.b32 %r75, %r70, 7;', 'setp.ne.u32 %p23, %r75, 0;', '@%p23 bra ' + P + 'SBODY;',
          'ld.relaxed.gpu.global.u32 %r76, [%rd19];', 'setp.ne.u32 %p24, %r76, 0;', '@%p24 bra ' + P + 'SDONE;',
          'ld.relaxed.gpu.global.u32 %r71, [%rd20];',
          'min.u32 %r71, %r71, %r41;',
          P + 'SBODY:',
          'setp.eq.u32 %p25, %r52, 1;', '@%p25 bra ' + P + 'STGT;',
          'setp.eq.u32 %p25, %r52, 2;', '@%p25 bra ' + P + 'SLINE;',
          'mad.lo.u32 %r12, %r12, 1664525, 1013904223;', 'shr.u32 %r77, %r12, 8;', 'and.b32 %r77, %r77, %r56;',
          'mul.wide.u32 %rd23, %r77, 4;', 'add.s64 %rd23, %rd7, %rd23;',
          'ld.volatile.global.u32 %r78, [%rd23];', 'add.u32 %r78, %r78, 1;', 'st.volatile.global.u32 [%rd23], %r78;',
          'bra ' + P + 'SNEXT;',
          P + 'STGT:',
          'and.b32 %r79, %r53, 2;', 'setp.ne.u32 %p26, %r79, 0;',
          '@%p26 st.volatile.global.u32 [%rd22], %r70;', '@!%p26 ld.volatile.global.u32 %r78, [%rd22];',
          'and.b32 %r79, %r53, 1;', 'setp.ne.u32 %p27, %r79, 0;',
          '@%p27 st.volatile.global.u32 [%rd22], %r70;', '@!%p27 ld.volatile.global.u32 %r78, [%rd22];',
          'bra ' + P + 'SNEXT;',
          P + 'SLINE:',
          'setp.ge.u32 %p28, %r71, %r41;', '@%p28 mov.u32 %r71, 0;',
          'mad.lo.u32 %r12, %r12, 1664525, 1013904223;', 'shr.u32 %r77, %r12, 8;', 'rem.u32 %r77, %r77, %r42;',
          'mad.lo.u32 %r77, %r71, %r42, %r77;',
          'mul.wide.u32 %rd23, %r77, %r90;', 'add.s64 %rd23, %rd1, %rd23;',
          'and.b32 %r79, %r70, 1;', 'mul.lo.u32 %r79, %r79, %r91;', 'add.u32 %r79, %r79, %r74;',
          'cvt.u64.u32 %rd24, %r79;', 'add.s64 %rd23, %rd23, %rd24;',
          'ld.volatile.global.u32 %r78, [%rd23];', 'add.u32 %r78, %r78, 1;', 'st.volatile.global.u32 [%rd23], %r78;',
          P + 'SNEXT:',
          'add.u32 %r70, %r70, 1;', 'bra ' + P + 'SLOOP;',
          P + 'SDONE:',
          'red.relaxed.gpu.global.add.u32 [%rd6+12], %r70;',
          'mov.u32 %r64, 1;', 'red.relaxed.gpu.global.add.u32 [%rd6+16], %r64;',
          'ret;']
    return entry('t5v2_lit%02d' % tid, PARAMS, b)


def gather_kernel():
    """keys[i] = {regs word (r0..r3 bytes), min(x,255) | min(y,255) << 8} for i < n, after the litmus
    kernel has finished (stream order)."""
    b = ['ld.param.u64 %rd1, [p_loc];', 'ld.param.u64 %rd2, [p_regs];', 'ld.param.u64 %rd3, [p_keys];',
         'ld.param.u32 %r9, [p_n];', 'ld.param.u32 %r13, [p_bsz];', 'ld.param.u32 %r14, [p_yoff];',
         'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;', 'cvta.to.global.u64 %rd3, %rd3;',
         'mov.u32 %r1, %ctaid.x;', 'mov.u32 %r2, %ntid.x;', 'mov.u32 %r3, %tid.x;', 'mad.lo.u32 %r4, %r1, %r2, %r3;',
         'setp.ge.u32 %p1, %r4, %r9;', '@%p1 bra G_DONE;',
         'mul.wide.u32 %rd5, %r4, %r13;', 'add.s64 %rd6, %rd1, %rd5;', 'cvt.u64.u32 %rd9, %r14;', 'add.s64 %rd9, %rd6, %rd9;',
         'ld.relaxed.gpu.global.u32 %r10, [%rd6];', 'ld.relaxed.gpu.global.u32 %r11, [%rd9];',
         'min.u32 %r10, %r10, 255;', 'min.u32 %r11, %r11, 255;', 'shl.b32 %r11, %r11, 8;', 'or.b32 %r10, %r10, %r11;',
         'mul.wide.u32 %rd7, %r4, 4;', 'add.s64 %rd7, %rd2, %rd7;', 'ld.global.u32 %r12, [%rd7];',
         'mul.wide.u32 %rd8, %r4, 8;', 'add.s64 %rd8, %rd3, %rd8;',
         'st.global.v2.u32 [%rd8], {%r12, %r10};',
         'G_DONE:',
         'ret;']
    return entry('t5v2_gather', GATHER_PARAMS, b, maxnreg=0)


GATHER_PARAMS = [('u64', 'p_loc'), ('u64', 'p_regs'), ('u64', 'p_keys'), ('u32', 'p_n'), ('u32', 'p_bsz'), ('u32', 'p_yoff')]


def module_text(catalogue_path=None):
    tests, _ = R.litmus_load(catalogue_path)
    return HEADER + '\n'.join([lit_kernel(t) for t in tests] + [gather_kernel()])


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit('refusing to overwrite ' + a.out)
    t = module_text()
    with open(a.out, 'w') as f:
        f.write(t)
    print('%s %d bytes sha256=%s' % (a.out, len(t), R.sha256(t.encode())))
