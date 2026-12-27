"""Small, image-specific symbolic check of sm_75 encoded exchange operands.

Reads 128-bit instruction slots from the nvdisasm hex columns, independently
of mnemonic text. Only the observed forms are interpreted. See README.md.
"""
import hashlib, json, re, struct
from pathlib import Path
import z3 as z

root=Path(__file__).resolve().parent
pin='1de3502d29e5812c327dae492798eb302807c813cefc662d954de23361076162'
class Unsupported(Exception): pass
class Mismatch(Exception): pass

def require(x,s):
    if not x: raise Unsupported(s)

def words():
    listing=(root/'linked/exchange.sass').read_text()
    raw=b''.join(int(h,16).to_bytes(8,'little') for h in re.findall(r'/\* 0x([0-9a-f]{16}) \*/',listing))
    require(len(raw)==1152 and hashlib.sha256(raw).hexdigest()==pin,'unrecognised text')
    run=json.loads((root/'linked/rtx2060_linked.json').read_text())
    require(run['text_exchange_sha256']==pin and run['text_exchange_bytes']==len(raw),'wrong receipt')
    return raw

def bv(x): return z.BitVecVal(x,32)
def wide(x): return z.ZeroExt(32,x)

def check(raw):
    t,b=z.BitVecs('thread block',32)
    ptr=z.BitVec('base',64)
    regs={255:bv(0)}
    inputs=[z.BitVec('load'+str(e),32) for e in range(8)]
    s=z.Solver()
    s.set(timeout=6000)
    s.add(z.ULT(t,256),z.ULT(b,64),ptr&3==0,z.ULE(ptr,2**64-524288))
    if s.check()!=z.sat: raise RuntimeError('launch domain')
    trace=[]
    claims=[]
    def prove(label,*props):
        s.push()
        s.add(z.Not(z.And(*props)))
        rc=s.check()
        if rc==z.unknown: raise RuntimeError(s.reason_unknown())
        if rc==z.sat:
            model=s.model()
            raise Mismatch(dict(effect=label,pc=hex(pc),
                **{str(x):model.eval(x,model_completion=True).as_long() for x in (t,b,ptr,*inputs) if model[x] is not None}))
        s.pop()
        claims.append(label)
    def reg(i):
        require(i in regs,'use before definition')
        return regs[i]
    def put(i,x):
        require(0<=i<18,'out of register file')
        regs[i]=z.simplify(x)
    def event(op):
        require(len(trace)<40 and op==('W','B','L','G','B')[len(trace)%5],'memory event order')
        trace.append(op)
    for pc in range(0,1024,16):
        lo,hi=struct.unpack_from('<QQ',raw,pc)
        op=lo&65535
        dst,a,imm=(lo>>16)&255,(lo>>24)&255,lo>>32
        mode=hi&((1<<41)-1)
        e=len(trace)//5
        index=(bv(e)*64+b)*256+t
        if op==0x7a02 and lo==0x00000a0000017a02 and mode==0xf00:
            put(dst,z.BitVec('stack_init',32))
        elif op==0x7919 and mode in (0x2100,0x2500) and a==imm==0:
            put(dst,t if mode==0x2100 else b)
        elif op==0x7424 and mode==0x78e00ff and a==255:
            put(dst,bv(imm))
        elif op==0x7810 and mode==0x7ffe0ff:
            put(dst,reg(a)+bv(imm))
        elif op==0x7819 and mode==0x6ff and imm<32:
            put(dst,reg(a)<<imm)
        elif op==0x7824 and mode==0x78e0209:
            put(dst,reg(a)*bv(imm)+reg(mode&255))
        elif op==0x7812 and mode==0x78ee2ff:
            # The third input is RZ. With A,B as high and middle bits of
            # the LUT index, the four selected entries of 0xe2 are 0,0,0,1.
            require([((mode>>8)>>(i*2))&1 for i in range(4)]==[0,0,0,1],'LUT')
            put(dst,reg(a)&bv(imm))
        elif op==0x7625 and mode==0x78e000f and imm==(0x160//4)<<8 and dst%2==0:
            pair=wide(reg(a))*wide(reg(mode&255))+ptr
            put(dst,z.Extract(31,0,pair))
            put(dst+1,z.Extract(63,32,pair))
        elif op==0x7388 and mode==0x4800 and dst==0 and imm<256:
            event('W')
            prove(f'store-{e}',reg(a)*4==4*t,reg(imm)==index)
        elif op==0x7b1d and mode==0 and lo==0x7b1d:
            event('B')
        elif op==0x7984 and mode==0x1800 and imm==0:
            event('L')
            prove(f'load-{e}',reg(a)==4*z.URem(t+33,256))
            put(dst,inputs[e])
        elif op==0x7386 and mode==0x10e900 and dst==0 and imm<256 and a%2==0:
            event('G')
            addr=z.Concat(reg(a+1),reg(a))
            prove(f'commit-{e}',addr==ptr+wide(index)*4,z.UGE(addr,ptr),
                  z.ULE(addr,ptr+524284),reg(imm)==inputs[e])
        elif op==0x794d and mode==0x3800000 and lo==0x794d and pc==0x3f0:
            event_count=len(trace)
            require(event_count==40,'incomplete execution')
            return claims
        else:
            raise Unsupported(f'unknown form at {pc:#x}')
    raise Unsupported('no exit')

def main():
    raw=words()
    claims=check(raw)
    bad={}
    # No hash guard during counterfactual execution. Each numeric change
    # must reach a failing semantic query, not just a decoder rejection.
    for name,pc,byte,old,new in [
        ('producer-bias',0x40,4,33,32),('shared-scale',0x50,4,2,1),
        ('row-stride',0x60,5,1,2),('lost-mask-bit',0x70,4,252,248),
        ('global-scale',0x20,4,4,8),('wrong-epoch',0x90,5,64,32),
        ('shared-data',0xb0,4,8,6),('stale-register',0x170,4,11,7)]:
        i=pc+byte
        require(raw[i]==old,name)
        image=raw[:i]+bytes([new])+raw[i+1:]
        try: check(image)
        except Mismatch as err: bad[name]=err.args[0]
        else: raise ValueError(name)
    for pc in (0xe0,0x110):
        try: check(raw[:pc]+raw[0x410:0x420]+raw[pc+16:])
        except Unsupported as err: bad['missing-barrier-'+hex(pc)]=str(err)
        else: raise ValueError('missing barrier')
    print(json.dumps(dict(text_sha256=pin,source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        z3=z.get_version_string(),slots=72,through_exit=64,barriers=16,unsat=claims,mutants=bad),indent=2))
if __name__=='__main__': main()
