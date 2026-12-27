#!/usr/bin/env python3
"""kernels.py -- PTX text for every kernel of the M7 silicon harness (.version 7.5, sm_75).

Every kernel is generated here as plain PTX text (no CUDA C, no NVRTC); run_gpu.py loads the
text with cuModuleLoadDataEx (driver JIT) and records its sha256.  Safety rules enforced by
construction: barriers (bar.sync/bar.arrive) are only executed by whole warps with
consistent thread counts; warp-level collectives use a membermask equal to the set of lanes
that execute them (plus, in T2 part B only, lanes that have already exited, which PTX
defines as non-blocking); every wait/spin loop has a fixed iteration bound.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import silicon_ref as R  # noqa: E402

HEADER = '.version 7.5\n.target sm_75\n.address_size 64\n\n'


def entry(name, params, regs, body, shared=()):
    out = ['.visible .entry %s(' % name]
    out.append(',\n'.join('\t.param .%s %s' % (t, n) for t, n in params))
    out.append(')')
    out.append('{')
    for r in regs:
        out.append('\t' + r)
    for s in shared:
        out.append('\t' + s)
    out.append('')
    for line in body:
        if line.endswith(':'):
            out.append(line)
        else:
            out.append('\t' + line)
    out.append('}')
    return '\n'.join(out) + '\n'


def gtid_lines(dst='%r4'):
    return ['mov.u32 %r1, %ctaid.x;', 'mov.u32 %r2, %ntid.x;', 'mov.u32 %r3, %tid.x;',
            'mad.lo.u32 %s, %%r1, %%r2, %%r3;' % dst]


def hash_lines(dst, tmp, seed, a, b, c):
    """dst = silicon_ref.t3_hash(seed, a, b, c); all operands are distinct registers."""
    return ['mul.lo.u32 %s, %s, 0x9E3779B1;' % (dst, a),
            'xor.b32 %s, %s, %s;' % (dst, dst, seed),
            'mul.lo.u32 %s, %s, 0x85EBCA77;' % (tmp, b),
            'xor.b32 %s, %s, %s;' % (dst, dst, tmp),
            'mul.lo.u32 %s, %s, 0xC2B2AE3D;' % (tmp, c),
            'xor.b32 %s, %s, %s;' % (dst, dst, tmp),
            'shr.u32 %s, %s, 16;' % (tmp, dst), 'xor.b32 %s, %s, %s;' % (dst, dst, tmp),
            'mul.lo.u32 %s, %s, 0x7FEB352D;' % (dst, dst),
            'shr.u32 %s, %s, 15;' % (tmp, dst), 'xor.b32 %s, %s, %s;' % (dst, dst, tmp),
            'mul.lo.u32 %s, %s, 0x846CA68B;' % (dst, dst),
            'shr.u32 %s, %s, 16;' % (tmp, dst), 'xor.b32 %s, %s, %s;' % (dst, dst, tmp)]


STD_REGS = ['.reg .pred %p<32>;', '.reg .b32 %r<96>;', '.reg .b64 %rd<40>;']


# ---------------------------------------------------------------------------- T1
def t1_kernel(mode):
    m = R.SHFL_MODES[mode]
    L = 'T1%s_DONE' % m.upper()
    body = ['ld.param.u64 %rd1, [p_bc];', 'ld.param.u64 %rd2, [p_d];', 'ld.param.u64 %rd3, [p_p];',
            'ld.param.u32 %r10, [p_salt];', 'ld.param.u32 %r11, [p_nwarps];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;',
            'cvta.to.global.u64 %rd3, %rd3;'] + gtid_lines() + [
            'shr.u32 %r5, %r4, 5;',
            'setp.ge.u32 %p1, %r5, %r11;',
            '@%p1 bra ' + L + ';',
            'mov.u32 %r6, %laneid;',
            'shl.b32 %r7, %r5, 5;',
            'or.b32 %r7, %r7, %r6;',
            'xor.b32 %r7, %r7, %r10;',
            'mul.wide.u32 %rd4, %r4, 8;',
            'add.s64 %rd4, %rd1, %rd4;',
            'ld.global.v2.u32 {%r12, %r13}, [%rd4];',
            'shfl.sync.%s.b32 %%r14|%%p2, %%r7, %%r12, %%r13, 0xffffffff;' % m,
            'selp.u32 %r15, 1, 0, %p2;',
            'mul.wide.u32 %rd5, %r4, 4;',
            'add.s64 %rd5, %rd2, %rd5;',
            'st.global.u32 [%rd5], %r14;',
            'cvt.u64.u32 %rd6, %r4;',
            'add.s64 %rd6, %rd3, %rd6;',
            'st.global.u8 [%rd6], %r15;',
            L + ':',
            'ret;']
    return entry('t1_shfl_' + m, [('u64', 'p_bc'), ('u64', 'p_d'), ('u64', 'p_p'), ('u32', 'p_salt'),
                                  ('u32', 'p_nwarps')], STD_REGS, body)


def t1_module():
    return HEADER + '\n'.join(t1_kernel(m) for m in range(4))


# ---------------------------------------------------------------------------- T2
def _t2_block(tag, mask, syncbit, marker):
    """Collective block executed by exactly the lanes of A_then (or A_else)."""
    L = 'T2_%s_NOSYNC' % tag
    return [
        'vote.sync.ballot.b32 %%r23, %%p2, %s;' % mask,
        'vote.sync.ballot.b32 %%r24, !%%p2, %s;' % mask,
        'vote.sync.any.pred %%p6, %%p2, %s;' % mask,
        'vote.sync.all.pred %%p7, %%p2, %s;' % mask,
        'vote.sync.uni.pred %%p8, %%p2, %s;' % mask,
        'vote.sync.any.pred %%p9, !%%p2, %s;' % mask,
        'vote.sync.all.pred %%p10, !%%p2, %s;' % mask,
        'and.b32 %%r25, %%r16, %d;' % syncbit,
        'setp.ne.u32 %p11, %r25, 0;',
        '@!%p11 bra ' + L + ';',
        'bar.warp.sync %s;' % mask,
        L + ':',
        'activemask.b32 %r26;',
        'match.any.sync.b32 %%r27, %%r18, %s;' % mask,
        'match.all.sync.b32 %%r28|%%p12, %%r18, %s;' % mask,
        'selp.u32 %r29, 1, 0, %p6;',
        'selp.u32 %r30, 2, 0, %p7;', 'or.b32 %r29, %r29, %r30;',
        'selp.u32 %r30, 4, 0, %p8;', 'or.b32 %r29, %r29, %r30;',
        'selp.u32 %r30, 8, 0, %p9;', 'or.b32 %r29, %r29, %r30;',
        'selp.u32 %r30, 16, 0, %p10;', 'or.b32 %r29, %r29, %r30;',
        'selp.u32 %r30, 32, 0, %p12;', 'or.b32 %r29, %r29, %r30;',
        'mov.u32 %%r31, %d;' % marker,
        'st.global.v4.u32 [%rd6], {%r23, %r24, %r26, %r27};',
        'st.global.v4.u32 [%rd6+16], {%r28, %r29, %r7, %r31};',
    ]


def t2_module():
    body = ['ld.param.u64 %rd1, [p_cfg];', 'ld.param.u64 %rd2, [p_val];', 'ld.param.u64 %rd3, [p_out];',
            'ld.param.u32 %r9, [p_nwarps];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;',
            'cvta.to.global.u64 %rd3, %rd3;'] + gtid_lines() + [
            'shr.u32 %r5, %r4, 5;',
            'setp.ge.u32 %p1, %r5, %r9;',
            '@%p1 bra T2_RET;',
            'mov.u32 %r7, %laneid;',
            'mul.wide.u32 %rd4, %r5, 32;',
            'add.s64 %rd4, %rd1, %rd4;',
            'ld.global.v4.u32 {%r10, %r11, %r12, %r13}, [%rd4];',
            'ld.global.v4.u32 {%r14, %r15, %r16, %r17}, [%rd4+16];',
            'mul.wide.u32 %rd5, %r4, 4;',
            'add.s64 %rd5, %rd2, %rd5;',
            'ld.global.u32 %r18, [%rd5];',
            'mul.wide.u32 %rd6, %r4, 32;',
            'add.s64 %rd6, %rd3, %rd6;',
            'mov.u32 %r19, 1;',
            'shl.b32 %r19, %r19, %r7;',
            'and.b32 %r20, %r15, %r19;',
            'setp.ne.u32 %p2, %r20, 0;',
            'and.b32 %r21, %r12, %r19;',
            'setp.ne.u32 %p3, %r21, 0;',
            '@%p3 bra T2_EXITED;',
            'and.b32 %r21, %r10, %r19;',
            'setp.ne.u32 %p4, %r21, 0;',
            '@%p4 bra T2_THEN;',
            'and.b32 %r21, %r11, %r19;',
            'setp.ne.u32 %p5, %r21, 0;',
            '@%p5 bra T2_ELSE;',
            'mov.u32 %%r22, %d;' % R.MARK_IDLE,
            'st.global.u32 [%rd6+24], %r7;',
            'st.global.u32 [%rd6+28], %r22;',
            'bra T2_RET;',
            'T2_EXITED:',
            'mov.u32 %%r22, %d;' % R.MARK_EXIT,
            'st.global.u32 [%rd6+24], %r7;',
            'st.global.u32 [%rd6+28], %r22;',
            'exit;',
            'T2_THEN:'] + _t2_block('THEN', '%r13', 1, R.MARK_THEN) + [
            'bra T2_RET;',
            'T2_ELSE:'] + _t2_block('ELSE', '%r14', 2, R.MARK_ELSE) + [
            'T2_RET:',
            'ret;']
    return HEADER + entry('t2_vote', [('u64', 'p_cfg'), ('u64', 'p_val'), ('u64', 'p_out'), ('u32', 'p_nwarps')],
                          STD_REGS, body)


# ---------------------------------------------------------------------------- T3
def t3_prodcons():
    """256 threads: warps 0-3 producers, 4-7 consumers; FULL = barrier 1, EMPTY = barrier 2, both
    with thread count 256 (128 bar.arrive + 128 bar.sync per phase)."""
    prod_write = []
    for k in range(4):
        prod_write += ['shl.b32 %r15, %r3, 2;', 'add.u32 %%r15, %%r15, %d;' % k] + \
            hash_lines('%r18', '%r19', '%r33', '%r1', '%r10', '%r15') + \
            ['shl.b32 %r16, %r15, 2;', 'add.u32 %r16, %r8, %r16;', 'st.shared.u32 [%r16], %r18;']
    body = ['ld.param.u64 %rd1, [p_out];', 'cvta.to.global.u64 %rd1, %rd1;',
            'ld.param.u32 %r31, [p_rounds];', 'ld.param.u32 %r32, [p_nchk];', 'ld.param.u32 %r33, [p_seed];'] + \
        gtid_lines() + [
        'mov.u32 %r8, t3pc_buf;',
        'shr.u32 %r9, %r3, 5;',
        'mov.u32 %r10, 0;', 'mov.u32 %r11, 0;', 'mov.u32 %r12, 0;',
        'mul.wide.u32 %rd2, %r4, 16;', 'add.s64 %rd2, %rd1, %rd2;',
        'setp.ge.u32 %p1, %r9, 4;',
        '@%p1 bra PC_CONS;',
        'PC_PLOOP:',
        'setp.ge.u32 %p2, %r10, %r31;',
        '@%p2 bra PC_PDONE;',
        'setp.eq.u32 %p3, %r10, 0;',
        '@%p3 bra PC_PWRITE;',
        'bar.sync 2, 256;',
        'PC_PWRITE:'] + prod_write + [
        'bar.arrive 1, 256;',
        'add.u32 %r10, %r10, 1;',
        'bra PC_PLOOP;',
        'PC_PDONE:',
        'mov.u32 %r20, 1;',
        'st.global.v4.u32 [%rd2], {%r11, %r12, %r10, %r20};',
        'ret;',
        'PC_CONS:',
        'sub.u32 %r13, %r3, 128;',
        'PC_CLOOP:',
        'setp.ge.u32 %p2, %r10, %r31;',
        '@%p2 bra PC_CDONE;',
        'bar.sync 1, 256;',
        'mov.u32 %r20, 0;',
        'PC_CHK:',
        'setp.ge.u32 %p5, %r20, %r32;',
        '@%p5 bra PC_CHKDONE;',
        'mul.lo.u32 %r15, %r20, 13;',
        'add.u32 %r15, %r15, %r13;',
        'and.b32 %r15, %r15, 511;',
        'shl.b32 %r16, %r15, 2;',
        'add.u32 %r16, %r8, %r16;',
        'ld.shared.u32 %r17, [%r16];'] + hash_lines('%r18', '%r19', '%r33', '%r1', '%r10', '%r15') + [
        'setp.ne.u32 %p6, %r17, %r18;',
        'selp.u32 %r21, 1, 0, %p6;',
        'add.u32 %r11, %r11, %r21;',
        'add.u32 %r12, %r12, %r17;',
        'add.u32 %r20, %r20, 1;',
        'bra PC_CHK;',
        'PC_CHKDONE:',
        'add.u32 %r10, %r10, 1;',
        'setp.ge.u32 %p4, %r10, %r31;',
        '@%p4 bra PC_CLOOP;',
        'bar.arrive 2, 256;',
        'bra PC_CLOOP;',
        'PC_CDONE:',
        'mov.u32 %r20, 2;',
        'st.global.v4.u32 [%rd2], {%r11, %r12, %r10, %r20};',
        'ret;']
    return entry('t3_prodcons', [('u64', 'p_out'), ('u32', 'p_rounds'), ('u32', 'p_nchk'), ('u32', 'p_seed')],
                 STD_REGS, body, ['.shared .align 16 .b8 t3pc_buf[2048];'])


def t3_named():
    """256 threads = 2 groups of 4 warps; group g uses named barrier 3+g with thread count 128."""
    body = ['ld.param.u64 %rd1, [p_out];', 'cvta.to.global.u64 %rd1, %rd1;',
            'ld.param.u32 %r31, [p_iters];', 'ld.param.u32 %r33, [p_seed];'] + gtid_lines() + [
        'mov.u32 %r8, t3nm_buf;',
        'shr.u32 %r9, %r3, 7;',
        'add.u32 %r22, %r9, 3;',
        'shl.b32 %r14, %r9, 7;',
        'and.b32 %r13, %r3, 127;',
        'mov.u32 %r10, 0;', 'mov.u32 %r11, 0;', 'mov.u32 %r12, 0;',
        'NM_LOOP:',
        'setp.ge.u32 %p1, %r10, %r31;',
        '@%p1 bra NM_DONE;'] + hash_lines('%r18', '%r19', '%r33', '%r1', '%r10', '%r3') + [
        'shl.b32 %r16, %r3, 2;', 'add.u32 %r16, %r8, %r16;', 'st.shared.u32 [%r16], %r18;',
        'bar.sync %r22, 128;',
        'mul.lo.u32 %r17, %r10, 7;', 'add.u32 %r17, %r17, %r13;', 'add.u32 %r17, %r17, 1;',
        'and.b32 %r17, %r17, 127;', 'add.u32 %r17, %r17, %r14;',
        'shl.b32 %r16, %r17, 2;', 'add.u32 %r16, %r8, %r16;', 'ld.shared.u32 %r20, [%r16];'] + \
        hash_lines('%r18', '%r19', '%r33', '%r1', '%r10', '%r17') + [
        'setp.ne.u32 %p2, %r20, %r18;', 'selp.u32 %r21, 1, 0, %p2;', 'add.u32 %r11, %r11, %r21;',
        'add.u32 %r12, %r12, %r20;',
        'bar.sync %r22, 128;',
        'add.u32 %r10, %r10, 1;',
        'bra NM_LOOP;',
        'NM_DONE:',
        'mul.wide.u32 %rd2, %r4, 16;', 'add.s64 %rd2, %rd1, %rd2;',
        'st.global.v4.u32 [%rd2], {%r11, %r12, %r10, %r9};',
        'ret;']
    return entry('t3_named', [('u64', 'p_out'), ('u32', 'p_iters'), ('u32', 'p_seed')], STD_REGS, body,
                 ['.shared .align 16 .b8 t3nm_buf[1024];'])


def t3_loop():
    """CTA-wide bar.sync 0 twice per iteration (any CTA size <= 1024)."""
    body = ['ld.param.u64 %rd1, [p_out];', 'cvta.to.global.u64 %rd1, %rd1;',
            'ld.param.u32 %r31, [p_iters];', 'ld.param.u32 %r33, [p_seed];'] + gtid_lines() + [
        'mov.u32 %r8, t3lp_buf;',
        'mov.u32 %r10, 0;', 'mov.u32 %r11, 0;', 'mov.u32 %r12, 0;',
        'LP_LOOP:',
        'setp.ge.u32 %p1, %r10, %r31;',
        '@%p1 bra LP_DONE;'] + hash_lines('%r18', '%r19', '%r33', '%r1', '%r10', '%r3') + [
        'shl.b32 %r16, %r3, 2;', 'add.u32 %r16, %r8, %r16;', 'st.shared.u32 [%r16], %r18;',
        'bar.sync 0;',
        'mul.lo.u32 %r17, %r10, 97;', 'add.u32 %r17, %r17, %r3;', 'add.u32 %r17, %r17, 1;',
        'rem.u32 %r17, %r17, %r2;',
        'shl.b32 %r16, %r17, 2;', 'add.u32 %r16, %r8, %r16;', 'ld.shared.u32 %r20, [%r16];'] + \
        hash_lines('%r18', '%r19', '%r33', '%r1', '%r10', '%r17') + [
        'setp.ne.u32 %p2, %r20, %r18;', 'selp.u32 %r21, 1, 0, %p2;', 'add.u32 %r11, %r11, %r21;',
        'add.u32 %r12, %r12, %r20;',
        'bar.sync 0;',
        'add.u32 %r10, %r10, 1;',
        'bra LP_LOOP;',
        'LP_DONE:',
        'mov.u32 %r20, 0;',
        'mul.wide.u32 %rd2, %r4, 16;', 'add.s64 %rd2, %rd1, %rd2;',
        'st.global.v4.u32 [%rd2], {%r11, %r12, %r10, %r20};',
        'ret;']
    return entry('t3_loop', [('u64', 'p_out'), ('u32', 'p_iters'), ('u32', 'p_seed')], STD_REGS, body,
                 ['.shared .align 16 .b8 t3lp_buf[4096];'])


def t3_scan():
    """256 threads: Hillis-Steele inclusive scan (double buffer) + tree reduction, bar.sync 0 between
    phases; deterministic integer results."""
    body = ['ld.param.u64 %rd1, [p_in];', 'ld.param.u64 %rd2, [p_scan];', 'ld.param.u64 %rd3, [p_tot];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;', 'cvta.to.global.u64 %rd3, %rd3;'] + \
        gtid_lines() + [
        'mov.u32 %r8, t3sc_buf;',
        'add.u32 %r9, %r8, 1024;',
        'add.u32 %r10, %r8, 2048;',
        'mul.wide.u32 %rd4, %r4, 4;',
        'add.s64 %rd5, %rd1, %rd4;',
        'ld.global.u32 %r11, [%rd5];',
        'shl.b32 %r12, %r3, 2;',
        'add.u32 %r13, %r8, %r12;', 'st.shared.u32 [%r13], %r11;',
        'add.u32 %r13, %r10, %r12;', 'st.shared.u32 [%r13], %r11;',
        'bar.sync 0;',
        'mov.u32 %r14, %r8;',
        'mov.u32 %r15, %r9;',
        'mov.u32 %r16, 1;',
        'SC_LOOP:',
        'setp.ge.u32 %p1, %r16, 256;',
        '@%p1 bra SC_LDONE;',
        'add.u32 %r13, %r14, %r12;',
        'ld.shared.u32 %r17, [%r13];',
        'setp.lt.u32 %p2, %r3, %r16;',
        '@%p2 bra SC_SKIP;',
        'sub.u32 %r18, %r3, %r16;',
        'shl.b32 %r18, %r18, 2;',
        'add.u32 %r18, %r14, %r18;',
        'ld.shared.u32 %r19, [%r18];',
        'add.u32 %r17, %r17, %r19;',
        'SC_SKIP:',
        'add.u32 %r13, %r15, %r12;',
        'st.shared.u32 [%r13], %r17;',
        'bar.sync 0;',
        'mov.u32 %r20, %r14;',
        'mov.u32 %r14, %r15;',
        'mov.u32 %r15, %r20;',
        'shl.b32 %r16, %r16, 1;',
        'bra SC_LOOP;',
        'SC_LDONE:',
        'add.u32 %r13, %r14, %r12;',
        'ld.shared.u32 %r17, [%r13];',
        'add.s64 %rd6, %rd2, %rd4;',
        'st.global.u32 [%rd6], %r17;',
        'mov.u32 %r21, 128;',
        'RD_LOOP:',
        'setp.eq.u32 %p3, %r21, 0;',
        '@%p3 bra RD_DONE;',
        'setp.ge.u32 %p4, %r3, %r21;',
        '@%p4 bra RD_SKIP;',
        'add.u32 %r13, %r10, %r12;',
        'ld.shared.u32 %r22, [%r13];',
        'shl.b32 %r23, %r21, 2;',
        'add.u32 %r23, %r13, %r23;',
        'ld.shared.u32 %r24, [%r23];',
        'add.u32 %r22, %r22, %r24;',
        'st.shared.u32 [%r13], %r22;',
        'RD_SKIP:',
        'bar.sync 0;',
        'shr.u32 %r21, %r21, 1;',
        'bra RD_LOOP;',
        'RD_DONE:',
        'setp.ne.u32 %p5, %r3, 0;',
        '@%p5 bra SC_END;',
        'ld.shared.u32 %r22, [%r10];',
        'mul.wide.u32 %rd7, %r1, 4;',
        'add.s64 %rd7, %rd3, %rd7;',
        'st.global.u32 [%rd7], %r22;',
        'SC_END:',
        'ret;']
    return entry('t3_scan', [('u64', 'p_in'), ('u64', 'p_scan'), ('u64', 'p_tot')], STD_REGS, body,
                 ['.shared .align 16 .b8 t3sc_buf[3072];'])


def t3_module():
    return HEADER + '\n'.join([t3_prodcons(), t3_named(), t3_loop(), t3_scan()])


# ---------------------------------------------------------------------------- T4
def t4_add():
    body = ['ld.param.u64 %rd1, [p_ctr];', 'ld.param.u64 %rd2, [p_tick];', 'ld.param.u64 %rd3, [p_vin];',
            'ld.param.u64 %rd4, [p_old];', 'ld.param.u32 %r30, [p_n];', 'ld.param.u32 %r31, [p_chain_n];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;',
            'cvta.to.global.u64 %rd3, %rd3;', 'cvta.to.global.u64 %rd4, %rd4;'] + gtid_lines() + [
        'setp.ge.u32 %p1, %r4, %r30;',
        '@%p1 bra AD_RET;',
        'mov.u32 %r5, 1;',
        'atom.global.add.u32 %r6, [%rd1], %r5;',
        'mul.wide.u32 %rd5, %r4, 4;',
        'add.s64 %rd6, %rd2, %rd5;',
        'st.global.u32 [%rd6], %r6;',
        'red.global.add.u32 [%rd1+4], %r5;',
        'setp.ge.u32 %p2, %r4, %r31;',
        '@%p2 bra AD_RET;',
        'add.s64 %rd7, %rd3, %rd5;',
        'ld.global.u32 %r7, [%rd7];',
        'atom.global.add.u32 %r8, [%rd1+8], %r7;',
        'add.s64 %rd8, %rd4, %rd5;',
        'st.global.u32 [%rd8], %r8;',
        'AD_RET:',
        'ret;']
    return entry('t4_add', [('u64', 'p_ctr'), ('u64', 'p_tick'), ('u64', 'p_vin'), ('u64', 'p_old'),
                            ('u32', 'p_n'), ('u32', 'p_chain_n')], STD_REGS, body)


def t4_minmax():
    body = ['ld.param.u64 %rd1, [p_m];', 'ld.param.u64 %rd2, [p_vin];', 'ld.param.u64 %rd3, [p_olds];',
            'ld.param.u32 %r30, [p_n];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;',
            'cvta.to.global.u64 %rd3, %rd3;'] + gtid_lines() + [
        'setp.ge.u32 %p1, %r4, %r30;',
        '@%p1 bra MM_RET;',
        'mul.wide.u32 %rd5, %r4, 4;',
        'add.s64 %rd6, %rd2, %rd5;',
        'ld.global.u32 %r7, [%rd6];',
        'atom.global.max.u32 %r10, [%rd1], %r7;',
        'atom.global.min.u32 %r11, [%rd1+4], %r7;',
        'atom.global.max.s32 %r12, [%rd1+8], %r7;',
        'atom.global.min.s32 %r13, [%rd1+12], %r7;',
        'mul.wide.u32 %rd7, %r4, 16;',
        'add.s64 %rd7, %rd3, %rd7;',
        'st.global.v4.u32 [%rd7], {%r10, %r11, %r12, %r13};',
        'MM_RET:',
        'ret;']
    return entry('t4_minmax', [('u64', 'p_m'), ('u64', 'p_vin'), ('u64', 'p_olds'), ('u32', 'p_n')],
                 STD_REGS, body)


def t4_cas():
    body = ['ld.param.u64 %rd1, [p_words];', 'ld.param.u64 %rd2, [p_olds];',
            'ld.param.u32 %r30, [p_n];', 'ld.param.u32 %r31, [p_wmask];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;'] + gtid_lines() + [
        'setp.ge.u32 %p1, %r4, %r30;',
        '@%p1 bra CS_RET;',
        'and.b32 %r5, %r4, %r31;',
        'mul.wide.u32 %rd3, %r5, 128;',
        'add.s64 %rd3, %rd1, %rd3;',
        'add.u32 %r6, %r4, 1;',
        'mov.u32 %r7, 0;',
        'atom.global.cas.b32 %r8, [%rd3], %r7, %r6;',
        'mul.wide.u32 %rd4, %r4, 4;',
        'add.s64 %rd4, %rd2, %rd4;',
        'st.global.u32 [%rd4], %r8;',
        'CS_RET:',
        'ret;']
    return entry('t4_cas', [('u64', 'p_words'), ('u64', 'p_olds'), ('u32', 'p_n'), ('u32', 'p_wmask')],
                 STD_REGS, body)


def t4_lock():
    """CAS spinlock (acquire) / st.release unlock around a NON-atomic (weak) counter increment.
    Every acquisition attempt loop is bounded by p_maxtry; a thread that hits the bound records a
    timeout and stops.  Mutual exclusion is also checked with a volatile owner word."""
    body = ['ld.param.u64 %rd1, [p_base];', 'ld.param.u64 %rd2, [p_out];',
            'ld.param.u32 %r30, [p_iters];', 'ld.param.u32 %r31, [p_maxtry];', 'ld.param.u32 %r32, [p_all];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;'] + gtid_lines() + [
        'mov.u32 %r5, %laneid;',
        'setp.ne.u32 %p1, %r32, 0;',
        '@%p1 bra LK_ALL;',
        'setp.ne.u32 %p2, %r5, 0;',
        '@%p2 bra LK_RET;',
        'shr.u32 %r6, %r4, 5;',
        'bra LK_START;',
        'LK_ALL:',
        'mov.u32 %r6, %r4;',
        'LK_START:',
        'add.u32 %r7, %r4, 1;',
        'mov.u32 %r8, 0;', 'mov.u32 %r9, 1;',
        'mov.u32 %r10, 0;', 'mov.u32 %r11, 0;', 'mov.u32 %r12, 0;', 'mov.u32 %r13, 0;', 'mov.u32 %r14, 0;',
        'LK_ITER:',
        'setp.ge.u32 %p3, %r14, %r30;',
        '@%p3 bra LK_DONE;',
        'mov.u32 %r15, 0;',
        'LK_TRY:',
        'atom.acquire.gpu.global.cas.b32 %r16, [%rd1], %r8, %r9;',
        'add.u32 %r13, %r13, 1;',
        'setp.eq.u32 %p4, %r16, 0;',
        '@%p4 bra LK_GOT;',
        'add.u32 %r15, %r15, 1;',
        'setp.lt.u32 %p5, %r15, %r31;',
        '@%p5 bra LK_BACKOFF;',
        'mov.u32 %r11, 1;',
        'bra LK_DONE;',
        'LK_BACKOFF:',
        'nanosleep.u32 64;',
        'bra LK_TRY;',
        'LK_GOT:',
        'st.volatile.global.u32 [%rd1+256], %r7;',
        'ld.global.u32 %r17, [%rd1+128];',
        'add.u32 %r17, %r17, 1;',
        'st.global.u32 [%rd1+128], %r17;',
        'ld.volatile.global.u32 %r18, [%rd1+256];',
        'setp.ne.u32 %p6, %r18, %r7;',
        'selp.u32 %r19, 1, 0, %p6;',
        'add.u32 %r12, %r12, %r19;',
        'st.release.gpu.global.u32 [%rd1], %r8;',
        'add.u32 %r10, %r10, 1;',
        'add.u32 %r14, %r14, 1;',
        'bra LK_ITER;',
        'LK_DONE:',
        'mul.wide.u32 %rd3, %r6, 16;',
        'add.s64 %rd3, %rd2, %rd3;',
        'st.global.v4.u32 [%rd3], {%r10, %r11, %r12, %r13};',
        'LK_RET:',
        'ret;']
    return entry('t4_lock', [('u64', 'p_base'), ('u64', 'p_out'), ('u32', 'p_iters'), ('u32', 'p_maxtry'),
                             ('u32', 'p_all')], STD_REGS, body)


def t4_module():
    return HEADER + '\n'.join([t4_add(), t4_minmax(), t4_cas(), t4_lock()])


# ---------------------------------------------------------------------------- T5
def _lit_role(test, r):
    th = test['threads'][r]
    lines = []
    loaded = []
    for op in th:
        if op[0] == 'st':
            sem = 'relaxed' if op[1] == 'rlx' else 'release'
            addr = '%rd12' if op[2] == 'x' else '%rd13'
            lines += ['mov.u32 %%r30, %d;' % op[3], 'st.%s.gpu.global.u32 [%s], %%r30;' % (sem, addr)]
        elif op[0] == 'ld':
            sem = 'relaxed' if op[1] == 'rlx' else 'acquire'
            addr = '%rd12' if op[2] == 'x' else '%rd13'
            lines.append('ld.%s.gpu.global.u32 %%q%d, [%s];' % (sem, op[3], addr))
            loaded.append(op[3])
        elif op[0] == 'fence':
            lines.append('fence.%s.gpu;' % ('acq_rel' if op[1] == 'ar' else 'sc'))
    for k in loaded:
        lines += ['min.u32 %%r31, %%q%d, 255;' % k, 'st.global.u8 [%%rd14+%d], %%r31;' % k]
    return lines


def t5_kernel(test):
    tid = test['id']
    P = 'L%02d_' % tid
    R_ = len(test['threads'])
    body = ['ld.param.u64 %rd1, [p_loc];', 'ld.param.u64 %rd2, [p_assign];', 'ld.param.u64 %rd3, [p_regs];',
            'ld.param.u64 %rd4, [p_start];', 'ld.param.u64 %rd5, [p_stat];', 'ld.param.u64 %rd6, [p_scratch];',
            'ld.param.u32 %r40, [p_smask];', 'ld.param.u32 %r41, [p_siters];', 'ld.param.u32 %r42, [p_spinmax];',
            'ld.param.u32 %r43, [p_nroles];', 'ld.param.u32 %r44, [p_seed];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;', 'cvta.to.global.u64 %rd3, %rd3;',
            'cvta.to.global.u64 %rd4, %rd4;', 'cvta.to.global.u64 %rd5, %rd5;',
            'cvta.to.global.u64 %rd6, %rd6;'] + gtid_lines() + [
        'mov.u32 %r8, 1;',
        'mul.wide.u32 %rd10, %r4, 4;',
        'add.s64 %rd10, %rd2, %rd10;',
        'ld.global.u32 %r5, [%rd10];',
        'setp.eq.u32 %p1, %r5, 0xffffffff;',
        '@%p1 bra ' + P + 'STRESS;',
        'shr.u32 %r6, %r5, 2;',
        'and.b32 %r7, %r5, 3;',
        'mul.wide.u32 %rd11, %r6, 256;',
        'add.s64 %rd12, %rd1, %rd11;',
        'add.s64 %rd13, %rd12, 128;',
        'mul.wide.u32 %rd14, %r6, 4;',
        'add.s64 %rd14, %rd3, %rd14;',
        'mul.wide.u32 %rd15, %r6, 128;',
        'add.s64 %rd15, %rd4, %rd15;',
        'red.relaxed.gpu.global.add.u32 [%rd15], %r8;',
        'mov.u32 %r9, 0;',
        P + 'SPIN:',
        'ld.relaxed.gpu.global.u32 %r10, [%rd15];',
        'setp.ge.u32 %p2, %r10, %r43;',
        '@%p2 bra ' + P + 'GO;',
        'add.u32 %r9, %r9, 1;',
        'setp.lt.u32 %p3, %r9, %r42;',
        '@%p3 bra ' + P + 'SPIN;',
        'red.global.add.u32 [%rd5], %r8;',
        P + 'GO:']
    for r in range(R_):
        body += ['setp.eq.u32 %%p4, %%r7, %d;' % r, '@%%p4 bra %sR%d;' % (P, r)]
    body.append('bra %sDONE;' % P)
    for r in range(R_):
        body.append('%sR%d:' % (P, r))
        body += _lit_role(test, r)
        body.append('bra %sDONE;' % P)
    body += [
        P + 'DONE:',
        'red.global.add.u32 [%rd5+8], %r8;',
        'ret;',
        P + 'STRESS:',
        'mul.lo.u32 %r20, %r4, 0x9E3779B1;',
        'xor.b32 %r20, %r20, %r44;',
        'mov.u32 %r21, 0;',
        P + 'SLOOP:',
        'setp.ge.u32 %p5, %r21, %r41;',
        '@%p5 bra ' + P + 'SDONE;',
        'mad.lo.u32 %r20, %r20, 1664525, 1013904223;',
        'shr.u32 %r22, %r20, 8;',
        'and.b32 %r22, %r22, %r40;',
        'mul.wide.u32 %rd20, %r22, 4;',
        'add.s64 %rd20, %rd6, %rd20;',
        'ld.volatile.global.u32 %r23, [%rd20];',
        'add.u32 %r23, %r23, 1;',
        'st.volatile.global.u32 [%rd20], %r23;',
        'add.u32 %r21, %r21, 1;',
        'bra ' + P + 'SLOOP;',
        P + 'SDONE:',
        'red.global.add.u32 [%rd5+4], %r21;',
        'ret;']
    regs = STD_REGS + ['.reg .b32 %q<4>;']
    return entry('t5_lit%02d' % tid, [('u64', 'p_loc'), ('u64', 'p_assign'), ('u64', 'p_regs'), ('u64', 'p_start'),
                                      ('u64', 'p_stat'), ('u64', 'p_scratch'), ('u32', 'p_smask'),
                                      ('u32', 'p_siters'), ('u32', 'p_spinmax'), ('u32', 'p_nroles'),
                                      ('u32', 'p_seed')], regs, body)


def t5_module(tests):
    return HEADER + '\n'.join(t5_kernel(t) for t in tests)


# ---------------------------------------------------------------------------- T6
_T6_BIN = {'add': 'add.u32', 'sub': 'sub.u32', 'mul': 'mul.lo.u32', 'xor': 'xor.b32', 'and': 'and.b32',
           'or': 'or.b32'}
_T6_CMP = {'eq': 'setp.eq.u32', 'ne': 'setp.ne.u32', 'ltu': 'setp.lt.u32', 'leu': 'setp.le.u32',
           'gtu': 'setp.gt.u32', 'lts': 'setp.lt.s32'}


class T6Compiler(object):
    """Compiles the silicon_ref T6 AST to PTX (structured control flow, bounded loops)."""

    def __init__(self, name):
        self.name = name
        self.lines = []
        self.nt = 0
        self.nc = 0
        self.ng = 0
        self.nl = 0
        self.loops = []

    def tmp(self):
        self.nt += 1
        return '%%t%d' % (self.nt - 1)

    def pred(self):
        self.nc += 1
        return '%%c%d' % (self.nc - 1)

    def label(self, base):
        self.nl += 1
        return 'T6_%s_%s%d' % (self.name.upper(), base, self.nl)

    def emit(self, s):
        self.lines.append(s)

    def expr(self, e):
        k = e[0]
        if k == 'v':
            return '%%v%d' % e[1]
        if k == 'x':
            return '%r5'
        if k == 'lane':
            return '%r6'
        if k == 'c':
            t = self.tmp()
            self.emit('mov.u32 %s, %d;' % (t, e[1]))
            return t
        if k == 'bin':
            a = self.expr(e[2])
            b = self.expr(e[3])
            t = self.tmp()
            self.emit('%s %s, %s, %s;' % (_T6_BIN[e[1]], t, a, b))
            return t
        if k == 'sh':
            a = self.expr(e[2])
            s = e[3]
            assert 1 <= s <= 31
            t = self.tmp()
            if e[1] == 'shl':
                self.emit('shl.b32 %s, %s, %d;' % (t, a, s))
            elif e[1] == 'shr':
                self.emit('shr.u32 %s, %s, %d;' % (t, a, s))
            else:
                t1 = self.tmp()
                t2 = self.tmp()
                self.emit('shl.b32 %s, %s, %d;' % (t1, a, s))
                self.emit('shr.u32 %s, %s, %d;' % (t2, a, 32 - s))
                self.emit('or.b32 %s, %s, %s;' % (t, t1, t2))
            return t
        raise ValueError(e)

    def cond(self, c):
        k = c[0]
        if k == 'bit':
            a = self.expr(c[1])
            t = self.tmp()
            self.emit('shr.u32 %s, %s, %d;' % (t, a, c[2]))
            self.emit('and.b32 %s, %s, 1;' % (t, t))
            p = self.pred()
            self.emit('setp.ne.u32 %s, %s, 0;' % (p, t))
            return p
        if k == 'cmp':
            a = self.expr(c[2])
            b = self.expr(c[3])
            p = self.pred()
            self.emit('%s %s, %s, %s;' % (_T6_CMP[c[1]], p, a, b))
            return p
        if k == 'not':
            q = self.cond(c[1])
            p = self.pred()
            self.emit('not.pred %s, %s;' % (p, q))
            return p
        raise ValueError(c)

    def stmts(self, ss):
        for s in ss:
            k = s[0]
            if k == 'set':
                val = self.expr(s[2])
                self.emit('mov.u32 %%v%d, %s;' % (s[1], val))
            elif k == 'if':
                p = self.cond(s[1])
                le, ld = self.label('ELSE'), self.label('ENDIF')
                self.emit('@!%s bra %s;' % (p, le))
                self.stmts(s[2])
                self.emit('bra %s;' % ld)
                self.emit(le + ':')
                self.stmts(s[3])
                self.emit(ld + ':')
            elif k == 'while':
                g = '%%g%d' % self.ng
                self.ng += 1
                lh, lc, lend = self.label('HEAD'), self.label('CONT'), self.label('ENDW')
                self.emit('mov.u32 %s, 0;' % g)
                self.emit(lh + ':')
                p = self.cond(s[1])
                self.emit('@!%s bra %s;' % (p, lend))
                pg = self.pred()
                self.emit('setp.ge.u32 %s, %s, %d;' % (pg, g, s[3]))
                self.emit('@%s bra %s;' % (pg, lend))
                self.loops.append((lc, lend))
                self.stmts(s[2])
                self.loops.pop()
                self.emit(lc + ':')
                self.emit('add.u32 %s, %s, 1;' % (g, g))
                self.emit('bra %s;' % lh)
                self.emit(lend + ':')
            elif k == 'break':
                self.emit('bra %s;' % self.loops[-1][1])
            elif k == 'continue':
                self.emit('bra %s;' % self.loops[-1][0])
            else:
                raise ValueError(s)


def t6_kernel(name, prog):
    c = T6Compiler(name)
    c.stmts(prog)
    E = 'T6_%s_EXIT' % name.upper()
    body = ['ld.param.u64 %rd1, [p_in];', 'ld.param.u64 %rd2, [p_out];', 'ld.param.u32 %r30, [p_n];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;'] + gtid_lines() + [
        'setp.ge.u32 %p1, %r4, %r30;',
        '@%p1 bra ' + E + ';',
        'mul.wide.u32 %rd3, %r4, 4;',
        'add.s64 %rd3, %rd1, %rd3;',
        'ld.global.u32 %r5, [%rd3];',
        'mov.u32 %r6, %laneid;',
        'mov.u32 %v0, %r5;',
        'mov.u32 %v1, %r6;',
        'xor.b32 %v2, %r5, 0x9E3779B9;',
        'mov.u32 %v3, 0;',
        'mul.lo.u32 %v4, %r6, 0x01000193;',
        'mov.u32 %v5, 0x12345678;'] + c.lines + [
        'xor.b32 %r7, %v0, %v1;', 'xor.b32 %r7, %r7, %v2;', 'xor.b32 %r7, %r7, %v3;',
        'xor.b32 %r7, %r7, %v4;', 'xor.b32 %r7, %r7, %v5;', 'and.b32 %r7, %r7, 1;',
        'setp.ne.u32 %p2, %r7, 0;',
        'bar.warp.sync 0xffffffff;',
        'vote.sync.ballot.b32 %r8, %p2, 0xffffffff;',
        'mov.u32 %%r9, %d;' % R.T6_MARK,
        'mul.wide.u32 %rd4, %r4, 32;',
        'add.s64 %rd4, %rd2, %rd4;',
        'st.global.v4.u32 [%rd4], {%v0, %v1, %v2, %v3};',
        'st.global.v4.u32 [%rd4+16], {%r8, %v4, %v5, %r9};',
        E + ':',
        'ret;']
    regs = STD_REGS + ['.reg .b32 %%v<%d>;' % R.T6_NV, '.reg .b32 %%t<%d>;' % max(1, c.nt),
                       '.reg .b32 %%g<%d>;' % max(1, c.ng), '.reg .pred %%c<%d>;' % max(1, c.nc)]
    return entry('t6_' + name, [('u64', 'p_in'), ('u64', 'p_out'), ('u32', 'p_n')], regs, body)


def t6_module(progs):
    return HEADER + '\n'.join(t6_kernel(n, p) for n, p in progs)


# ---------------------------------------------------------------------------- T7
def t7_module():
    body = ['ld.param.u64 %rd1, [p_out];', 'ld.param.u64 %rd2, [p_ctr];', 'ld.param.u32 %r40, [p_total];',
            'cvta.to.global.u64 %rd1, %rd1;', 'cvta.to.global.u64 %rd2, %rd2;',
            'mov.u32 %r2, %tid.x;', 'mov.u32 %r3, %tid.y;', 'mov.u32 %r4, %tid.z;',
            'mov.u32 %r5, %ntid.x;', 'mov.u32 %r6, %ntid.y;', 'mov.u32 %r7, %ntid.z;',
            'mov.u32 %r8, %ctaid.x;', 'mov.u32 %r9, %ctaid.y;', 'mov.u32 %r10, %ctaid.z;',
            'mov.u32 %r11, %nctaid.x;', 'mov.u32 %r12, %nctaid.y;', 'mov.u32 %r13, %nctaid.z;',
            'mov.u32 %r14, %laneid;', 'mov.u32 %r15, %warpid;', 'mov.u32 %r16, %smid;',
            'mov.u32 %r17, %nwarpid;', 'mov.u32 %r18, %nsmid;',
            'shl.b32 %r19, %r18, 16;', 'or.b32 %r19, %r19, %r17;',
            'mad.lo.u32 %r20, %r6, %r4, %r3;',
            'mad.lo.u32 %r20, %r5, %r20, %r2;',
            'mul.lo.u32 %r21, %r5, %r6;',
            'mul.lo.u32 %r21, %r21, %r7;',
            'mad.lo.u32 %r22, %r12, %r10, %r9;',
            'mad.lo.u32 %r22, %r11, %r22, %r8;',
            'mad.lo.u32 %r23, %r22, %r21, %r20;',
            'mov.u32 %r24, 1;',
            'setp.ge.u32 %p1, %r23, %r40;',
            '@%p1 bra T7_OVERFLOW;',
            'mul.wide.u32 %rd3, %r23, 64;',
            'add.s64 %rd3, %rd1, %rd3;',
            'st.global.v4.u32 [%rd3], {%r2, %r3, %r4, %r5};',
            'st.global.v4.u32 [%rd3+16], {%r6, %r7, %r8, %r9};',
            'st.global.v4.u32 [%rd3+32], {%r10, %r11, %r12, %r13};',
            'st.global.v4.u32 [%rd3+48], {%r14, %r15, %r16, %r19};',
            'red.global.add.u32 [%rd2+4], %r24;',
            'ret;',
            'T7_OVERFLOW:',
            'red.global.add.u32 [%rd2], %r24;',
            'ret;']
    return HEADER + entry('t7_sreg', [('u64', 'p_out'), ('u64', 'p_ctr'), ('u32', 'p_total')], STD_REGS, body)


# ---------------------------------------------------------------------------- all modules
def all_modules(prof, seed, catalogue_path=None):
    tests, _ = R.litmus_load(catalogue_path)
    return {
        'T1': t1_module(),
        'T2': t2_module(),
        'T3': t3_module(),
        'T4': t4_module(),
        'T5': t5_module(tests),
        'T6': t6_module(R.t6_programs(prof, seed)),
        'T7': t7_module(),
    }


if __name__ == '__main__':
    import argparse, os
    ap = argparse.ArgumentParser(description='emit the PTX modules of the M7 harness')
    ap.add_argument('outdir')
    ap.add_argument('--profile', default='full')
    ap.add_argument('--seed', type=lambda s: int(s, 0), default=R.DEFAULT_SEED)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    mods = all_modules(R.profile(a.profile), a.seed)
    for k, v in sorted(mods.items()):
        p = os.path.join(a.outdir, '%s.ptx' % k)
        with open(p, 'w') as f:
            f.write(v)
        print('%s %s %d bytes sha256=%s' % (k, p, len(v), R.sha256(v.encode())))
