# Dynamic-limb natural arithmetic reference and Rattle proof targets

This **C reference/FFI candidate**, not a verified Rattle implementation, removes the prior fixed 128-bit digit count. The serialized wire lengths are u32; the host allocation budget is explicit. The mathematical domain is arbitrary finite nonnegative integers; physical execution remains bounded by available memory, length representation and work. No claim of unlimited allocation or speedup.

- Canonical unsigned little-endian base 2^16 limbs, zero is empty. Frame magic RLN1, operation byte (1 add, 2 sub, 3 mul, 4 divmod, 5 GCD), reserved bytes zero, two little-endian u32 limb counts, then exactly the two operand arrays.
- Parse validates lengths and normalization before allocation. A caller-provided aggregate scratch limb budget is debited/released per allocation; failed allocation, domain/format error or short output leaves output and length unchanged. The caller must supply accessible buffers and separate valid `written` storage. No pointer-validity proof. Input/output alias is tested; not a concurrency/aliasing theorem.
- Output: two little-endian u32 lengths and canonical arrays; second value empty except divmod. Status 0 success, 1 malformed, 2 invalid domain, 3 resource, 4 short output.
- Native Linux C dynamic loops ran 4,350 Python-int oracle events (1,200 each add/sub/mul, 652 divmod, 98 GCD), 60 malformed controls, 22 domain/resource/output controls. 144 successful alias cases. Up to 16,384 bits input / 32,768 bits product. Same suite passed AddressSanitizer + UndefinedBehaviorSanitizer; carry-drop and division skip-equal mutants failed. This is not formal memory safety.
- `limb_cells.rt` is an **uncompiled proof-target draft** based on the previously proved scalar forms in [bounded limb128](https://github.com/Marxist-Leninist/rattle/tree/6d9eb22595c6bb30ebaf715b13a7ca447b4608d2/rattle/experiments/bostan-mori-rational-coefficients/bounded-limb128-native). No Rattle theorem/typing/verdict is claimed for the new source. Desktop/cloud compiler unavailable during this run; the shared compiler host was storage-constrained.

## Mathematical induction obligations

Let B=65536, V(x)=sum x_i B^i. Addition/subtraction preserve consumed prefix value with carry/borrow. The multiplication cell t=old+a*b+carry <= (B-1)^2+2(B-1)=B²-1; each cell preserves the row value by quotient/remainder, carry fits one limb, and the next unvisited high row cell is zero. For division, induction over high-to-low bits gives processed-prefix = Q*b+R with 0<=R<b. Append one bit; 2R+bit<2b, subtract exactly once if >=b, set corresponding quotient bit, restore invariant. Euclid preserves common divisors under remainder and strictly decreases the second natural operand, giving termination and canonical GCD.

Next: qualify new cells with actual Rattle compiler theorem, typing, native verdict, independent negative mutants; replace loop cells with verified native exports and prove dynamic indexing, resource admission, loop/foreign-memory composition. The C reference is an independent differential oracle and transport boundary, not a proof of the eventual Rattle implementation.

## Reproduction

```sh
gcc -std=c17 -O2 -fPIC -shared -o rln.so rln.c
python3 test.py
gcc -std=c17 -O1 -g -fPIC -shared -fsanitize=address,undefined -fno-omit-frame-pointer -o rln_san.so rln.c
ASAN_OPTIONS=detect_leaks=0:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 LD_PRELOAD="$(gcc -print-file-name=libasan.so)" RLN_LIB="$PWD/rln_san.so" python3 test.py
```

Wrong-body controls: change `z->v[i+b->n]=(uint16_t)c;` to zero; change `if(cmp(r,b)>=0){if((s=sub_inplace` to strict greater-than. Compile each into a separate DSO and set RLN_LIB; both must fail.
