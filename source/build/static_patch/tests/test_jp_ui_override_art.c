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

static int g_log_count = 0;
void exvkr_ios_log(const char *fmt, ...) { (void)fmt; g_log_count++; }
void exvkr_offline_access_cache_clear(void) {}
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

static int64_t g_sim_ext_size = 0;
void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn) {
  if (fn == exvkr_base() + EXVKR_ORIG_uiovr_binder_find) {
    char *info = (char *)(uintptr_t)c->x[2];
    if (info) memcpy(info + 32, &g_sim_ext_size, 8);
    c->x[0] = 0;
  }
}

static int64_t g_test_clock_ms = 10000;
static int64_t test_now_ms(void) { return g_test_clock_ms; }
#define EXVKR_TEST_NOW_MS test_now_ms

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

  sim_binder_find("spd_20250815_bn_list_FFBE.png", 66825);
  sim_binder_find("event_992.png", 66825);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 66825;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 66825,
          "Non-ui_ko event_992.png (66825B) clears stale ui_ko pending entry and is NOT hijacked");
  }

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

  g_test_clock_ms = 50000;
  sim_binder_find("res/flat/cow_s21_bn_list.png", 70222);
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  sim_binder_find("res/flat/extra_collision.png", 70222);
  for (int k = 1; k <= 2; k++) {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222,
          "T2: ambiguous Findx3 Decodex2 initial decode rejected");
  }
  g_test_clock_ms = 52000;
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222,
          "T2: residual guard still active at +2s");
  }
  g_test_clock_ms = 54000;
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222,
          "T2: residual guard still active at +4s");
  }
  g_test_clock_ms = 55001;
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB,
          "T2: residual rem expires 5001ms after FIRST collision (not perpetuated by clean bumps) and swaps");
  }

  g_test_clock_ms = 70000;
  sim_binder_find("res/flat/cow_s21_bn_list.png", 70222);
  g_test_clock_ms = 75001;
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB,
          "T4: stale decode-less cow_s21 probe (>5s) expired; later stand-in Find+Decode swaps cleanly");
  }
  g_test_clock_ms = 90000;
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  g_test_clock_ms = 95001;
  sim_binder_find("res/flat/cow_s21_bn_list.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    check(c.x[1] == (uint64_t)(uintptr_t)src_640x240 && c.x[2] == 70222,
          "T4 reverse: cow_s21 rejected normally without false ambiguity");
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
          "T4 reverse: next clean stand-in immediately swaps (no false g_art_amb left behind)");
  }

  uiovr_uiko_reset();
  uiovr_art_reset();
  sim_binder_find("res/flat/spd_20221011_bn_list_FFBE_vision_last.png", 70222);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 70222;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xBB,
          "art reset smoke: banner art cache reloads and swaps after uiovr_art_reset");
  }
  sim_binder_find("spd_20250815_bn_list_FFBE.png", 66825);
  {
    exvkr_ctx c;
    memset(&c, 0, sizeof c);
    c.x[1] = (uint64_t)(uintptr_t)src_640x240;
    c.x[2] = 66825;
    exvkr_h_uiovr_image_data(&c);
    const unsigned char *out = (const unsigned char *)(uintptr_t)c.x[1];
    check(out != src_640x240 && out[24] == 0xCC,
          "uiko reset smoke: ui_ko cache reloads and swaps after uiovr_uiko_reset");
  }

  printf("\ntest_jp_ui_override_art: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
