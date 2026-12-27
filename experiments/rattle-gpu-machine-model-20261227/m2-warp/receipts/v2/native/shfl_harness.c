
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
typedef uint32_t (*shfl_fn)(uint32_t, uint32_t, uint32_t, uint32_t);

/* Reference transcribed from shared/SHFL_SPEC.md (PTX shfl.sync.mode.b32). */
static uint32_t ref_shfl(uint32_t mode, uint32_t laneid, uint32_t b, uint32_t c) {
    int lane = (int)(laneid & 31u);             /* %laneid is 0..31 */
    int bval = (int)(b & 0x1f);
    int cval = (int)(c & 0x1f);
    int segmask = (int)((c >> 8) & 0x1f);
    int maxLane = (lane & segmask) | (cval & ~segmask);
    int minLane = (lane & segmask);
    int j, pval;
    switch (mode & 3u) {
    case 0: j = lane - bval; pval = (j >= maxLane); break;          /* up, signed */
    case 1: j = lane + bval; pval = (j <= maxLane); break;          /* down */
    case 2: j = lane ^ bval; pval = (j <= maxLane); break;          /* bfly */
    default: j = minLane | (bval & ~segmask); pval = (j <= maxLane); break;  /* idx */
    }
    if (!pval) j = lane;
    return (uint32_t)j | ((uint32_t)pval << 5);
}

/* A deliberately wrong reference (down compares with < instead of <=), to show the harness has teeth. */
static uint32_t wrong_ref(uint32_t mode, uint32_t laneid, uint32_t b, uint32_t c) {
    int lane = (int)(laneid & 31u), bval = (int)(b & 0x1f), cval = (int)(c & 0x1f), segmask = (int)((c >> 8) & 0x1f);
    int maxLane = (lane & segmask) | (cval & ~segmask);
    if ((mode & 3u) == 1) { int j = lane + bval; int pval = (j < maxLane); if (!pval) j = lane; return (uint32_t)j | ((uint32_t)pval << 5); }
    return ref_shfl(mode, laneid, b, c);
}

static uint64_t s = 0x9E3779B97F4A7C15ull;
static uint32_t rnd(void) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)(s >> 16); }

int main(int argc, char **argv) {
    void *h = dlopen(argv[1], RTLD_NOW);
    if (!h) { printf("{\"error\": \"dlopen\"}\n"); return 2; }
    shfl_fn f = (shfl_fn)dlsym(h, "gpu_mm_warp_shfl_src");
    if (!f) { printf("{\"error\": \"dlsym\"}\n"); return 2; }
    uint64_t cases = 0, mism = 0, pval_true = 0, srcs_not_self = 0, wrong_detected = 0;
    uint32_t first[4] = {0, 0, 0, 0}; uint32_t got0 = 0, want0 = 0;
    for (uint32_t mode = 0; mode < 4; mode++)
      for (uint32_t lane = 0; lane < 32; lane++)
        for (uint32_t b = 0; b < 32; b++)
          for (uint32_t c = 0; c < 8192; c++) {
            uint32_t got = f(mode, lane, b, c), want = ref_shfl(mode, lane, b, c);
            cases++;
            if (want & 32u) pval_true++;
            if ((want & 31u) != lane) srcs_not_self++;
            if (got != want) { if (!mism) { first[0]=mode; first[1]=lane; first[2]=b; first[3]=c; got0=got; want0=want; } mism++; }
            if (got != wrong_ref(mode, lane, b, c)) wrong_detected++;
          }
    uint64_t rcases = 0, rmism = 0;
    for (int i = 0; i < 2000000; i++) {
        uint32_t mode = rnd(), lane = rnd(), b = rnd(), c = rnd();
        if (i & 1) { mode &= 3u; lane &= 31u; }   /* half: in-range mode/lane, random high bits of b and c */
        uint32_t got = f(mode, lane, b, c), want = ref_shfl(mode, lane, b, c);
        rcases++; if (got != want) rmism++;
    }
    printf("{\"exhaustive_cases\": %llu, \"exhaustive_mismatches\": %llu, \"exhaustive_pval_true\": %llu, "
           "\"exhaustive_source_not_self\": %llu, \"random_highbit_cases\": %llu, \"random_highbit_mismatches\": %llu, "
           "\"wrong_reference_differences\": %llu, \"first_mismatch\": [%u, %u, %u, %u, %u, %u]}\n",
           (unsigned long long)cases, (unsigned long long)mism, (unsigned long long)pval_true,
           (unsigned long long)srcs_not_self, (unsigned long long)rcases, (unsigned long long)rmism,
           (unsigned long long)wrong_detected, first[0], first[1], first[2], first[3], got0, want0);
    return 0;
}
