// Host unit test for jp_ui_override.c + jp_ui_override_art.c banner-art / ui_ko size-collision guards.
//
// Build & run on macOS/Linux host (or macmini):
//   cc -Wall -Wextra -Werror -I build/static_patch/tests/mock_inc -I build/static_patch/src \
//      build/static_patch/tests/test_jp_ui_override_art.c build/static_patch/src/json.c -lpthread -o /tmp/test_uiovr && /tmp/test_uiovr
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define EXVKR_ORIG_uiovr_binder_find    0x1000u
#define EXVKR_ORIG_uiovr_icon_name      0x2000u
#define EXVKR_ORIG_uiovr_tex_init       0x3000u
#define EXVKR_ORIG_uiovr_shop_banner_add 0x4000u
#define EXVKR_ORIG_uiovr_pool_mgr       0x5000u
#define EXVKR_ORIG_uiovr_mst_load       0x6000u

#include "exvkr.h"

// Stub runtime symbols expected by jp_ui_override.c and jp_ui_override_art.c.
static int g_log_count = 0;
void exvkr_ios_log(const char *fmt, ...) { (void)fmt; g_log_count++; }
uintptr_t exvkr_base(void) { return 0x100000u; }
int exvkr_should_log(unsigned n) { return n <= 10; }
void *exvkr_sym(const char *mangled) { (void)mangled; return NULL; }
const char *exvkr_str_data(const void *s, size_t *len) { (void)s; if (len) *len = 0; return ""; }
void exvkr_str_assign(void *s, const char *v) { (void)s; (void)v; }
const char *exvkr_icon_fallback(const char *name) { (void)name; return NULL; }
void exvkr_note_mst_load_fail(void) {}
int exvkr_ios_fetch_resource(const char *rel, const char *dst) { (void)rel; (void)dst; return 0; }

static const char *g_exvius_dir = "/tmp/exv_test_uiovr/";
static const char *g_uiko_dir = "/tmp/exv_test_uiovr/ui_ko/";
const char *exvkr_exvius_dir(void) { return g_exvius_dir; }
const char *exvkr_ui_ko_dir(void) { return g_uiko_dir; }

// Virtual files served to exvkr_read_file / exvkr_file_exists.
static const char *g_banner_art_json =
    "{\"stamp\":\"test\",\"art\":{"
    "\"spd_20221011_bn_list_FFBE_vision_last.png\":{\"size\":70222,\"path\":\"exvius/vortex/f618.png\"}"
    "}}";
static const char *g_art_dims_json =
    "{\"dims\":{\"spd_20221011_bn_list_FFBE_vision_last.png\":{\"w\":640,\"h\":240}},\"by_size\":{}}";
static const char *g_uiko_index = "spd_20250815_bn_list_FFBE.png\n";

static unsigned char g_fake_png_standin[32];
static unsigned char g_fake_png_uiko[32];

static void init_fake_png(unsigned char *buf, uint32_t w, uint32_t h, unsigned char tag) {
  memset(buf, 0, 32);
  buf[0] = 0x89; buf[1] = 'P'; buf[2] = 'N'; buf[3] = 'G';
  buf[4] = 0x0d; buf[5] = 0x0a; buf[6] = 0x1a; buf[7] = 0x0a;
  buf[12] = 'I'; buf[13] = 'H'; buf[14] = 'D'; buf[15] = 'R';
  buf[16] = (unsigned char)(w >> 24); buf[17] = (unsigned char)(w >> 16);
  buf[18] = (unsigned char)(w >> 8);  buf[19] = (unsigned char)w;
  buf[20] = (unsigned char)(h >> 24); buf[21] = (unsigned char)(h >> 16);
  buf[22] = (unsigned char)(h >> 8);  buf[23] = (unsigned char)h;
  buf[24] = tag;
}

char *exvkr_read_file(const char *path, size_t *out_len) {
  const void *src = NULL;
  size_t len = 0;
  if (strstr(path, "jp_banner_art.json")) { src = g_banner_art_json; len = strlen(g_banner_art_json); }
  else if (strstr(path, "jp_art_dims.json")) { src = g_art_dims_json; len = strlen(g_art_dims_json); }
  else if (strstr(path, "index.txt")) { src = g_uiko_index; len = strlen(g_uiko_index); }
  else if (strstr(path, "f618.png")) { src = g_fake_png_standin; len = sizeof g_fake_png_standin; }
  else if (strstr(path, "spd_20250815_bn_list_FFBE.png")) { src = g_fake_png_uiko; len = sizeof g_fake_png_uiko; }
  if (!src) return NULL;
  char *buf = (char *)malloc(len + 1);
  if (!buf) return NULL;
  memcpy(buf, src, len);
  buf[len] = 0;
  if (out_len) *out_len = len;
  return buf;
}

int exvkr_file_exists(const char *path) { (void)path; return 0; }

// Simulate criFsBinder_Find returning extract_size in info+32 and x[0]=0.
static int64_t g_sim_ext_size = 0;
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) {
  if (fn == exvkr_base() + EXVKR_ORIG_uiovr_binder_find) {
    char *info = (char *)(uintptr_t)c->x[2];
    if (info) memcpy(info + 32, &g_sim_ext_size, 8);
    c->x[0] = 0;
  }
}

// Include production jp_ui_override_art.c and jp_ui_override.c (rename duplicate static helpers via macros).
#define page_size uiovr_art_page_size
#define mem_ok uiovr_art_mem_ok
#include "jp_ui_override_art.c"
#undef page_size
#undef mem_ok

#include "jp_ui_override.c"

static int g_pass = 0, g_fail = 0;
static void check(int cond, const char *msg) {
  if (cond) { g_pass++; printf("  PASS: %s\n", msg); }
  else { g_fail++; printf("  FAIL: %s\n", msg); }
}

static void sim_binder_find(const char *path, int64_t ext_size) {
  unsigned char info[64];
  memset(info, 0, sizeof info);
  g_sim_ext_size = ext_size;
  exvkr_ctx c;
  memset(&c, 0, sizeof c);
  c.x[1] = (uint64_t)(uintptr_t)path;
  c.x[2] = (uint64_t)(uintptr_t)info;
  exvkr_h_uiovr_binder_find(&c);
}

int main(void) {
  unsigned char src_640x240[32];
  init_fake_png(src_640x240, 640, 240, 0xAA);
  init_fake_png(g_fake_png_standin, 640, 240, 0xBB);
  init_fake_png(g_fake_png_uiko, 640, 240, 0xCC);

  // 1. S21 bug reproduction: cow_s21_bn_list.png (70222 B, 640x240) must NOT be swapped to f618.png!
  sim_binder_find("res/flat/cow_s21_bn_list.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222,
          "cow_s21_bn_list.png (70222B, 640x240) NOT falsely swapped to JP banner");
  }

  // 2. Real JP stand-in banner spd_20221011_bn_list_FFBE_vision_last.png (70222 B, 640x240) MUST swap!
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB && c.x[2] == sizeof g_fake_png_standin,
          "spd_20221011_bn_list_FFBE_vision_last.png (70222B) swapped to f618.png");
  }

  // 3. Batched finds (S20, S21, S22 queued before decode): S21 still NOT swapped even though S22 was last Find!
  sim_binder_find("cow_s20_bn_list.png", 71277);
  sim_binder_find("cow_s21_bn_list.png", 70222);
  sim_binder_find("cow_s22_bn_list.png", 69546);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222,
          "Batched S20/S21/S22 finds: S21 (70222B) still rejected by exact (size, name) ring");
  }

  // 4. Unrelated-size Find (5000B) does NOT block non-Find dims_ok decode of 70222B stand-in!
  sim_binder_find("unrelated_small.png", 5000);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB,
          "Unrelated-size Find does not falsely block legitimate dims_ok stand-in swap");
  }

  // 5. Stale ui_ko entry (66825B) dropped when non-ui_ko event_992.png (66825B) is found!
  sim_binder_find("spd_20250815_bn_list_FFBE.png", 66825);  // armed in g_pend, never decoded
  sim_binder_find("event_992.png", 66825);                  // non-ui_ko -> must drop stale 66825!
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 66825;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 66825,
          "Non-ui_ko event_992.png (66825B) clears stale ui_ko pending entry and is NOT hijacked");
  }

  // 6. Normal ui_ko swap (spd_20250815_bn_list_FFBE.png, 66825B) still works!
  sim_binder_find("spd_20250815_bn_list_FFBE.png", 66825);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 66825;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xCC && c.x[2] == sizeof g_fake_png_uiko,
          "Normal ui_ko spd_20250815_bn_list_FFBE.png (66825B) swaps to Korean file");
  }

  // 7. Reverse-interleaved ui_ko Finds: non-ui_ko cow_s26_bn_list.png (71039 B) Find -> ui_ko banner Find
  //    (71039 B) -> decode(71039) must NOT be hijacked. The last Find (ui_ko) cannot tell which file decodes.
  sim_binder_find("res/flat/cow_s26_bn_list.png", 71039);
  sim_binder_find("spd_20250815_bn_list_FFBE.png", 71039);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 71039;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 71039,
          "Reverse-interleaved non-ui_ko(71039) -> ui_ko(71039): ambiguous size refused, cow_s26 NOT hijacked");
  }

  // 8. The refused cycle's decode clears the ambiguity: the next clean ui_ko Find+decode swaps again.
  sim_binder_find("spd_20250815_bn_list_FFBE.png", 71039);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 71039;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xCC,
          "Clean ui_ko find after the refused cycle (71039B) swaps again (ambiguity cleared on decode)");
  }

  // 9. Reverse-interleaved banner-art Finds: non-art cow_s21_bn_list.png (70222 B) Find -> JP stand-in Find
  //    (70222 B) -> BOTH consecutive decodes(70222) must be rejected (second decode must NOT leak into dims_ok).
  sim_binder_find("res/flat/cow_s21_bn_list.png", 70222);
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c1;
    memset(&c1, 0, sizeof c1);
    c1.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c1.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c1);
    check(c1.x[1] == (uint64_t)(uintptr_t)src_640x240 && c1.x[2] == 70222,
          "Reverse-interleaved banner-art (70222B): decode #1 rejected");

    exvkr_ctx c2;
    memset(&c2, 0, sizeof c2);
    c2.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c2.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c2);
    check(c2.x[1] == (uint64_t)(uintptr_t)src_640x240 && c2.x[2] == 70222,
          "Reverse-interleaved banner-art (70222B): decode #2 also rejected (no dims_ok leak)");
  }

  // 10. After both ambiguous decodes drain, a clean stand-in Find+decode succeeds normally.
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB,
          "Clean stand-in find after both ambiguous decodes drain (70222B) swaps again");
  }

  // 11. 3-way same-size collision: Find(A) -> Find(B) -> Find(C) rejects ALL 3 decodes, then clean cycle swaps.
  sim_binder_find("res/flat/cow_s21_bn_list.png", 70222);
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  sim_binder_find("res/flat/extra_collision.png", 70222);
  for (int k = 1; k <= 3; k++) {
    exvkr_ctx c;
    char msg[96];
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    snprintf(msg, sizeof msg, "3-way ambiguous Find (70222B): decode #%d rejected", k);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222, msg);
  }
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB,
          "Clean stand-in find after 3-way ambiguous decodes drain (70222B) swaps again");
  }

  printf("\ntest_jp_ui_override_art: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
