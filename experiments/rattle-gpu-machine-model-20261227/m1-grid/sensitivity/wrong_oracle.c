/* Deliberately WRONG, unproved C stand-in for gpu_mm_grid_proved.so, used only to show that
   test_native.py detects wrong exports. Ten exports are written correctly; six carry a bug:
   thread_linear (no T <= 2^64-1 guard: wraps), warps_per_cta ((T+31)/32 wraps near 2^64),
   lane_mask (partial warp one lane too wide), global_id (no t < T check),
   stride_iter (no k <= 2^64-2 guard), stride_trips (floor instead of ceiling). */
#include <stdint.h>
#define S64 UINT64_MAX
#define S32 UINT32_MAX
uint64_t gpu_mm_grid_thread_linear(uint32_t x, uint32_t y, uint32_t z, uint32_t a, uint32_t b, uint32_t c) {
  if (x >= a || y >= b || z >= c) return S64;
  return (uint64_t)x + (uint64_t)a * ((uint64_t)y + (uint64_t)b * z);           /* BUG: no T guard */
}
uint64_t gpu_mm_grid_cta_linear(uint32_t x, uint32_t y, uint32_t z, uint32_t a, uint32_t b, uint32_t c) {
  if (x >= a || y >= b || z >= c) return S64;
  unsigned __int128 T = (unsigned __int128)a * b * c;
  if (T > S64) return S64;
  return (uint64_t)x + (uint64_t)a * ((uint64_t)y + (uint64_t)b * z);
}
static int in_range(uint64_t t, uint32_t a, uint32_t b, uint32_t c) {
  unsigned __int128 T = (unsigned __int128)a * b * c;
  return (unsigned __int128)t < T;
}
uint32_t gpu_mm_grid_thread_x(uint64_t t, uint32_t a, uint32_t b, uint32_t c) { return in_range(t,a,b,c) ? (uint32_t)(t % a) : S32; }
uint32_t gpu_mm_grid_thread_y(uint64_t t, uint32_t a, uint32_t b, uint32_t c) { return in_range(t,a,b,c) ? (uint32_t)((t / a) % b) : S32; }
uint32_t gpu_mm_grid_thread_z(uint64_t t, uint32_t a, uint32_t b, uint32_t c) { return in_range(t,a,b,c) ? (uint32_t)(t / a / b) : S32; }
uint64_t gpu_mm_grid_global_id(uint64_t c, uint64_t t, uint64_t T) {
  unsigned __int128 g = (unsigned __int128)c * T + t;                             /* BUG: no t < T check */
  if (g > S64 - 1) return S64;
  return (uint64_t)g;
}
uint64_t gpu_mm_grid_warp(uint64_t t) { return t / 32; }
uint32_t gpu_mm_grid_lane(uint64_t t) { return (uint32_t)(t % 32); }
uint64_t gpu_mm_grid_warps_per_cta(uint64_t T) { return (T + 31) / 32; }          /* BUG: wraps near 2^64 */
uint32_t gpu_mm_grid_active_lanes(uint64_t T, uint64_t w) {
  uint64_t full = T / 32;
  if (w < full) return 32;
  if (w > full) return 0;
  return (uint32_t)(T % 32);
}
uint32_t gpu_mm_grid_lane_mask(uint64_t T, uint64_t w) {
  uint64_t full = T / 32;
  if (w < full) return S32;
  if (w > full) return 0;
  uint64_t r = T % 32;
  return (uint32_t)((1ull << (r + 1)) - 1);                                         /* BUG: one lane too wide */
}
uint64_t gpu_mm_grid_stride_owner(uint64_t k, uint64_t p) { return (p == 0 || k == S64) ? S64 : k % p; }
uint64_t gpu_mm_grid_stride_iter(uint64_t k, uint64_t p) { return (p == 0) ? S64 : k / p; }   /* BUG: no k guard */
uint64_t gpu_mm_grid_stride_trips(uint64_t n, uint64_t p, uint64_t g) {
  if (p == 0 || n == S64) return S64;
  if (g >= n) return 0;
  return (n - g) / p;                                                              /* BUG: floor */
}
uint32_t gpu_mm_grid_sm75_block_ok(uint32_t x, uint32_t y, uint32_t z) {
  return (x >= 1 && x <= 1024 && y >= 1 && y <= 1024 && z >= 1 && z <= 64 && (uint64_t)x * y * z <= 1024) ? 1 : 0;
}
uint32_t gpu_mm_grid_sm75_grid_ok(uint32_t x, uint32_t y, uint32_t z) {
  return (x >= 1 && x <= 2147483647u && y >= 1 && y <= 65535 && z >= 1 && z <= 65535) ? 1 : 0;
}
