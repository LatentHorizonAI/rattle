# Fallible zero-filled byte buffers (issue #1770)

This is a narrow experimental addition to `Vec<u8>` only, not an implementation of all the APIs requested in [upstream #1770](https://github.com/anthropics/rattle/issues/1770).

`Vec::<u8>::try_zeroed(n)` returns `Result<Vec<u8>, AllocError>` and on success contains exactly n zeros. It uses the existing fallible `try_resize` path; no new unsafe code, foreign axioms or allocator internals. It eagerly initializes bytes and is **not** a lazy-page substitute for `Vec::zeroed`. The existing constructor is unchanged.

## Reproduce native checks

Use a pinned Rattle compiler and the library sources at this branch (not the original prebuilt stdlib). In the repository's `rattle/` directory, run the following for each test (replace the compiler path with your installed binary):

```sh
RATTLE=/absolute/path/to/rattle
libs=core,os,access,heap,global,alloc,std
for name in try_zeroed oom; do
  "$RATTLE" build --unproved --crate-name "$name" --output "/tmp/rattle-$name" \
    --library-crates "$libs" \
    core=library/core/src/lib.rt \
    os=library/os/src/lib.rt,core \
    access=library/access/src/lib.rt,core,os \
    heap=library/heap/src/lib.rt,core,access,os \
    global=library/global/src/lib.rt,core \
    alloc=library/alloc/src/lib.rt,core,global \
    std=library/std/src/lib.rt,core,os,access,heap,global,alloc \
    "$name=tools/fallible-zeroed/$name.rt,core,std" || exit 1
done
/tmp/rattle-try_zeroed
# IMPORTANT: only run this test inside an address-space cap.
(ulimit -v 524288 && timeout 10s /tmp/rattle-oom)
```

Linux x86-64, community compiler rattle-foundation/rattle v0.1.0-preview.2 (af85f4ed9041bf7df397a6970f3e016a6bbbc3bd). The pinned original fork fails with three missing-member errors. Candidate: nine boundary/contents checks pass (including requests greater than isize::MAX); under a 512 MiB virtual-address-space cap, a 768 MiB request returns Err and a subsequent 4 KiB request succeeds. A 0→1 mutant fails the runtime assertions. The release's scoped AnTT trial (`--only vec-zeroed`) passes with the candidate and rejects the exact mutant at the new function's return goal. Trial is **not** a complete executable theorem, resource-bound proof or verified guarantee of abort-freedom; compiler and prebuilt proof dependencies are community artifacts. The native runtime tests were explicitly unproved builds. Very low virtual memory limits (64–256 MiB) prevent this runtime from starting even with tiny allocations. No HashMap/VecDeque implementation or general zeroable trait extension is included.
