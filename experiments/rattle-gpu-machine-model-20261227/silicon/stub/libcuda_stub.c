/* libcuda_stub.c -- a FAKE libcuda used only by selftest.py to drive the ctypes code path of
 * run_gpu.py on a machine without a GPU.  Device memory is host malloc; cuLaunchKernel logs the
 * decoded kernel parameters (types parsed from the PTX entry) to $STUB_LOG and emulates ONLY the
 * t7_sreg kernel (special-register records); every other kernel does nothing, so its outputs keep
 * their sentinel values and check_results.py must reject them.  cuEventQuery returns
 * CUDA_ERROR_NOT_READY twice before success to exercise the polling loop.  Never used on a GPU host. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef int CUresult;
typedef unsigned long long CUdeviceptr;
static FILE *logf_(void) {
    static FILE *f = 0;
    if (!f) { const char *p = getenv("STUB_LOG"); f = fopen(p ? p : "/dev/null", "a"); }
    return f;
}
CUresult cuInit(unsigned flags) { (void)flags; return 0; }
CUresult cuDriverGetVersion(int *v) { *v = 99000; return 0; }
CUresult cuDeviceGetCount(int *n) { *n = 1; return 0; }
CUresult cuDeviceGet(int *d, int o) { if (o != 0) return 101; *d = 0; return 0; }
CUresult cuDeviceGetName(char *b, int len, int d) { (void)d; snprintf(b, len, "STUB libcuda (no GPU)"); return 0; }
CUresult cuDeviceGetAttribute(int *v, int a, int d) {
    (void)d;
    switch (a) { case 75: *v = 7; break; case 76: *v = 5; break; case 16: *v = 4; break; case 10: *v = 32; break;
                 case 1: *v = 1024; break; default: *v = 0; }
    return 0;
}
CUresult cuDeviceTotalMem_v2(size_t *b, int d) { (void)d; *b = (size_t)1 << 30; return 0; }
CUresult cuDeviceGetUuid(char *u, int d) { (void)d; memset(u, 0xAB, 16); return 0; }
CUresult cuCtxCreate_v2(void **c, unsigned f, int d) { (void)f; (void)d; *c = (void *)0x1234; return 0; }
CUresult cuCtxDestroy_v2(void *c) { (void)c; return 0; }
CUresult cuCtxSynchronize(void) { return 0; }
CUresult cuMemAlloc_v2(CUdeviceptr *p, size_t n) { void *q = malloc(n); if (!q) return 2; *p = (CUdeviceptr)(uintptr_t)q; return 0; }
CUresult cuMemFree_v2(CUdeviceptr p) { free((void *)(uintptr_t)p); return 0; }
CUresult cuMemcpyHtoD_v2(CUdeviceptr d, const void *s, size_t n) { memcpy((void *)(uintptr_t)d, s, n); return 0; }
CUresult cuMemcpyDtoH_v2(void *d, CUdeviceptr s, size_t n) { memcpy(d, (void *)(uintptr_t)s, n); return 0; }
CUresult cuMemsetD32_v2(CUdeviceptr d, unsigned v, size_t n) { unsigned *p = (unsigned *)(uintptr_t)d; for (size_t i = 0; i < n; i++) p[i] = v; return 0; }
CUresult cuMemsetD8_v2(CUdeviceptr d, unsigned char v, size_t n) { memset((void *)(uintptr_t)d, v, n); return 0; }
CUresult cuMemGetInfo_v2(size_t *f, size_t *t) { *f = (size_t)1 << 29; *t = (size_t)1 << 30; return 0; }
typedef struct { char *text; } Mod;
typedef struct { char name[128]; int n; int sz[32]; } Fn;
CUresult cuModuleLoadDataEx(void **m, const void *image, unsigned n, int *opts, void **vals) {
    const char *t = (const char *)image;
    int ii = -1, is = -1, ei = -1, es = -1;
    if (strncmp(t, ".version", 8) != 0) return 218;
    Mod *md = (Mod *)malloc(sizeof(Mod));
    md->text = strdup(t);
    *m = md;
    for (unsigned i = 0; i < n; i++) {
        if (opts[i] == 3) ii = (int)i;
        if (opts[i] == 4) is = (int)i;
        if (opts[i] == 5) ei = (int)i;
        if (opts[i] == 6) es = (int)i;
        if (opts[i] == 2) { float w = 1.25f; memset(&vals[i], 0, sizeof(void *)); memcpy(&vals[i], &w, sizeof w); }
    }
    if (ii >= 0 && is >= 0) {
        size_t cap = (size_t)(uintptr_t)vals[is];
        int k = snprintf((char *)vals[ii], cap, "stub JIT: %zu bytes of PTX accepted", strlen(t));
        vals[is] = (void *)(uintptr_t)(k < 0 ? 0 : k);
    }
    if (ei >= 0 && es >= 0) { ((char *)vals[ei])[0] = 0; vals[es] = (void *)0; }
    return 0;
}
CUresult cuModuleGetFunction(void **f, void *m, const char *name) {
    Mod *md = (Mod *)m;
    char pat[160];
    snprintf(pat, sizeof pat, ".visible .entry %s(", name);
    const char *p = strstr(md->text, pat);
    if (!p) return 500;
    Fn *fn = (Fn *)calloc(1, sizeof(Fn));
    snprintf(fn->name, sizeof fn->name, "%s", name);
    const char *end = strchr(p, ')');
    for (const char *q = strstr(p, ".param ."); q && q < end && fn->n < 32; q = strstr(q + 1, ".param .")) {
        fn->sz[fn->n++] = strncmp(q + 8, "u64", 3) == 0 ? 8 : 4;
    }
    *f = fn;
    return 0;
}
CUresult cuModuleUnload(void *m) { (void)m; return 0; }
CUresult cuFuncGetAttribute(int *v, int a, void *f) { (void)f; *v = a == 4 ? 32 : (a == 0 ? 1024 : 0); return 0; }
CUresult cuLaunchKernel(void *f, unsigned gx, unsigned gy, unsigned gz, unsigned bx, unsigned by, unsigned bz,
                        unsigned shm, void *stream, void **params, void **extra) {
    Fn *fn = (Fn *)f;
    unsigned long long v[32];
    (void)shm; (void)stream; (void)extra;
    for (int i = 0; i < fn->n; i++) v[i] = fn->sz[i] == 8 ? *(unsigned long long *)params[i] : *(unsigned *)params[i];
    FILE *lf = logf_();
    if (lf) {
        fprintf(lf, "launch %s grid %u %u %u block %u %u %u u32args", fn->name, gx, gy, gz, bx, by, bz);
        for (int i = 0; i < fn->n; i++) if (fn->sz[i] == 4) fprintf(lf, " %llu", v[i]);
        fprintf(lf, "\n");
        fflush(lf);
    }
    if (strcmp(fn->name, "t7_sreg") == 0) {
        unsigned *out = (unsigned *)(uintptr_t)v[0], *ctr = (unsigned *)(uintptr_t)v[1];
        unsigned total = (unsigned)v[2], tpc = bx * by * bz;
        for (unsigned cz = 0; cz < gz; cz++) for (unsigned cy = 0; cy < gy; cy++) for (unsigned cx = 0; cx < gx; cx++)
        for (unsigned tz = 0; tz < bz; tz++) for (unsigned ty = 0; ty < by; ty++) for (unsigned tx = 0; tx < bx; tx++) {
            unsigned c = cx + gx * (cy + gy * cz), t = tx + bx * (ty + by * tz), g = c * tpc + t;
            if (g >= total) { ctr[0]++; continue; }
            unsigned r[16] = {tx, ty, tz, bx, by, bz, cx, cy, cz, gx, gy, gz, t % 32, t / 32, c % 4, (4u << 16) | 64u};
            memcpy(out + 16 * (size_t)g, r, sizeof r);
            ctr[1]++;
        }
    }
    return 0;
}
typedef struct { int polls; } Ev;
CUresult cuEventCreate(void **e, unsigned f) { (void)f; *e = calloc(1, sizeof(Ev)); return 0; }
CUresult cuEventRecord(void *e, void *s) { (void)s; ((Ev *)e)->polls = 0; return 0; }
CUresult cuEventQuery(void *e) { return ((Ev *)e)->polls++ < 2 ? 600 : 0; }
CUresult cuEventElapsedTime(float *ms, void *a, void *b) { (void)a; (void)b; *ms = 0.01f; return 0; }
CUresult cuEventDestroy_v2(void *e) { free(e); return 0; }
CUresult cuGetErrorName(int r, const char **s) { (void)r; *s = "STUB_ERROR"; return 0; }
CUresult cuGetErrorString(int r, const char **s) { (void)r; *s = "stub error"; return 0; }
