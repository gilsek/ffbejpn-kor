// Summon banner art the JP CPKs do not have — moved from build/frida/jp_offline.js:339-472 (sites/jp_ui_override.json).
//
// JP draws banner art through CRI: criFsBinder_Find(name) -> CRI load -> cocos2d::Image::initWithImageData(bytes).
// files/exvius/jp_banner_art.json (build/make_jp_banners.py; copied into files/exvius/ by the JP engine patch) maps
// stand-in JP image names -> Global PNG path + the stand-in's byte size. Byte size is shared with unrelated files, so
// the swap also verifies the decoded PNG's IHDR against jp_art_dims.json and the criFsBinder_Find file name.
//
// Hi-res stand-ins: cocos draws a texture at 1 texel per point, so a 1280-wide banner would be twice the tile.
// Sprite scaling does not stick (the game re-applies its own), so instead the texture reports the 640-wide size:
// after Texture2D::initWithImage, rewrite _pixelsWide/_pixelsHigh (int pair) and _contentSize (float pair) to the
// banner size. Texture coords are rect / pixelsWide, so the sprite still samples the whole 1280-wide GL texture.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <pthread.h>
#ifndef __APPLE__
#include <sys/syscall.h>
#endif
#include <time.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define ART_BANNER_W 640

// Guards the lazily built art/dims tables and the g_acache file cache against uiovr_art_reset.
static pthread_mutex_t g_art_lock = PTHREAD_MUTEX_INITIALIZER;

// ---- safe game-memory access -------------------------------------------------------------------------------
// The Frida script would throw from readS32/readFloat on an unmapped page; in C that is a SIGSEGV. Every read of a
// game object checks the pages first (mincore fails with ENOMEM on an unmapped range).
static size_t page_size(void) {
  static size_t p;
  if (!p) p = (size_t)sysconf(_SC_PAGESIZE);
  return p ? p : 4096;
}

static int mem_ok(const void *p, size_t n) {
  uintptr_t a = (uintptr_t)p;
  size_t pg;
  uintptr_t first, last, x;
#ifdef __APPLE__
  char vec;
#else
  unsigned char vec;
#endif
  if (!p || !n) return 0;
  if (a + n < a) return 0;
  pg = page_size();
  first = a & ~(uintptr_t)(pg - 1);
  last = (a + n - 1) & ~(uintptr_t)(pg - 1);
  for (x = first; x <= last; x += pg) {
    if (mincore((void *)x, pg, &vec) != 0) return 0;
    if (x + pg < x) break;
  }
  return 1;
}

static int32_t ld32(const void *p) { int32_t v; memcpy(&v, p, 4); return v; }
static float ldf(const void *p) { float v; memcpy(&v, p, 4); return v; }
static void st32(void *p, int32_t v) { memcpy(p, &v, 4); }
static void stf(void *p, float v) { memcpy(p, &v, 4); }

static int cur_tid(void) {
#ifdef __APPLE__
  uint64_t tid = 0;
  pthread_threadid_np(NULL, &tid);
  return (int)tid;
#else
  return (int)syscall(__NR_gettid);
#endif
}
static int64_t now_ms(void) {
#ifdef EXVKR_TEST_NOW_MS
  return EXVKR_TEST_NOW_MS();
#else
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
  return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
#endif
}

// ---- jp_banner_art.json ------------------------------------------------------------------------------------
typedef struct { int64_t size; const char *key; const char *path; } art_size_ent;

static exvkr_json *g_art_json;
static art_size_ent *g_by_size;
static int g_by_n, g_by_cap;
static int g_art_state;  // 0 = retry on the next decode (file may appear after Chaquopy copies it), 1 = loaded

static int art_load(void) {
  const char *dir;
#ifdef __APPLE__
  char path[512];
#else
  char path[256];
#endif
  char *text;
  size_t len = 0;
  exvkr_json *j;
  const exvkr_json *art;
  int n;
  int ok = 0;
  pthread_mutex_lock(&g_art_lock);
  if (g_art_state) { ok = g_art_state > 0; goto done; }
  dir = exvkr_exvius_dir();
  if (!dir) goto done;
  snprintf(path, sizeof path, "%sjp_banner_art.json", dir);
  text = exvkr_read_file(path, &len);
  if (!text) goto done;
  j = exvkr_json_parse(text);
  free(text);
  if (!j) { EXVKR_LOG("BANNER_ART bad jp_banner_art.json"); goto done; }
  art = exvkr_json_get(j, "art");
  if (exvkr_json_type(art) != EXVKR_JOBJ) { exvkr_json_free(j); goto done; }
  n = exvkr_json_len(art);
  g_by_size = (art_size_ent *)calloc((size_t)(n > 0 ? n : 1), sizeof *g_by_size);
  if (!g_by_size) { exvkr_json_free(j); goto done; }
  g_by_cap = n;
  for (int i = 0; i < n; i++) {
    const exvkr_json *a = exvkr_json_at(art, i);
    const char *key = exvkr_json_key_at(art, i);
    double size;
    const char *rel;
    if (!key || exvkr_json_type(a) != EXVKR_JOBJ) continue;
    size = exvkr_json_num(exvkr_json_get(a, "size"), 0);
    rel = exvkr_json_str(exvkr_json_get(a, "path"), NULL);
    if (size <= 0 || !rel || !*rel) continue;
    g_by_size[g_by_n].size = (int64_t)size;
    g_by_size[g_by_n].key = key;
    g_by_size[g_by_n].path = rel;
    g_by_n++;
  }
  g_art_json = j;
  g_art_state = 1;
  EXVKR_LOG("BANNER_ART map=%d stamp=%s", g_by_n, exvkr_json_str(exvkr_json_get(j, "stamp"), "-"));
  ok = 1;
done:
  pthread_mutex_unlock(&g_art_lock);
  return ok;
}

// JS `bySize[size] = ...` over an object: a later key with the same size wins.
// Take g_art_lock so a concurrent art_reset_tables() cannot tear g_by_size/g_by_n. Safe for re-entry: this is
// only called from uiovr_art_decode() with the lock released, and it never calls another locking helper.
static const art_size_ent *art_by_size(int n) {
  const art_size_ent *hit = NULL;
  pthread_mutex_lock(&g_art_lock);
  for (int i = 0; i < g_by_n; i++)
    if (g_by_size[i].size == n) hit = &g_by_size[i];
  pthread_mutex_unlock(&g_art_lock);
  return hit;
}

// ---- jp_art_dims.json --------------------------------------------------------------------------------------
// {"dims":{name:{w,h}}, "by_size":{size:{w,h}}} — the stand-in's real PNG size, used to reject a same-byte-length
// image that is not the stand-in (build/out/summon_sprite/rain_lasswell.md).
typedef struct { const char *name; int w, h; } art_dim_ent;

static exvkr_json *g_dims_json;
static art_dim_ent *g_dims;
static int g_dim_n, g_dim_cap;
static int g_dims_state;

static int art_dim_add(const exvkr_json *obj) {
  int n = exvkr_json_len(obj);
  for (int i = 0; i < n; i++) {
    const exvkr_json *v = exvkr_json_at(obj, i);
    const char *k = exvkr_json_key_at(obj, i);
    int w, h;
    if (!k || exvkr_json_type(v) != EXVKR_JOBJ) continue;
    w = (int)exvkr_json_num(exvkr_json_get(v, "w"), 0);
    h = (int)exvkr_json_num(exvkr_json_get(v, "h"), 0);
    if (w <= 0 || h <= 0) continue;
    if (g_dim_n >= g_dim_cap) {
      int nc = g_dim_cap ? g_dim_cap * 2 : 256;
      art_dim_ent *nd = (art_dim_ent *)realloc(g_dims, (size_t)nc * sizeof *nd);
      if (!nd) return 0;
      g_dims = nd;
      g_dim_cap = nc;
    }
    g_dims[g_dim_n].name = k;
    g_dims[g_dim_n].w = w;
    g_dims[g_dim_n].h = h;
    g_dim_n++;
  }
  return 1;
}

static int art_load_dims(void) {
  const char *dir;
#ifdef __APPLE__
  char path[512];
#else
  char path[256];
#endif
  char *text;
  size_t len = 0;
  exvkr_json *j;
  int ok = 0;
  pthread_mutex_lock(&g_art_lock);
  if (g_dims_state) { ok = g_dims_state > 0; goto done; }
  dir = exvkr_exvius_dir();
  if (!dir) goto done;
  snprintf(path, sizeof path, "%sjp_art_dims.json", dir);
  text = exvkr_read_file(path, &len);
  if (!text) goto done;
  j = exvkr_json_parse(text);
  free(text);
  if (!j) goto done;
  if (!art_dim_add(exvkr_json_get(j, "dims")) || !art_dim_add(exvkr_json_get(j, "by_size"))) {
    g_dim_n = 0;
    exvkr_json_free(j);
    goto done;
  }
  g_dims_json = j;
  g_dims_state = 1;
  EXVKR_LOG("BANNER_ART dims=%d", g_dim_n);
  ok = 1;
done:
  pthread_mutex_unlock(&g_art_lock);
  return ok;
}

// JS `artDims[key]`: the by_size block is assigned after dims, so the last entry with that key wins.
// Take g_art_lock for the same reset-race reason as art_by_size(); it never re-enters another locking helper.
static const art_dim_ent *art_dim(const char *name) {
  const art_dim_ent *hit = NULL;
  if (!name) return NULL;
  pthread_mutex_lock(&g_art_lock);
  for (int i = g_dim_n - 1; i >= 0; i--)
    if (strcmp(g_dims[i].name, name) == 0) { hit = &g_dims[i]; break; }
  pthread_mutex_unlock(&g_art_lock);
  return hit;
}

// ---- PNG IHDR ----------------------------------------------------------------------------------------------
// PNG IHDR width/height; 0 when the decode is not a plain PNG.
static int art_png_size(const void *p, int n, int *w, int *h) {
  const unsigned char *b = (const unsigned char *)p;
  uint32_t ww, hh;
  if (!p || n < 24) return 0;
  if (b[0] != 0x89 || b[1] != 0x50 || b[2] != 0x4e || b[3] != 0x47) return 0;
  ww = ((uint32_t)b[16] << 24) | ((uint32_t)b[17] << 16) | ((uint32_t)b[18] << 8) | b[19];
  hh = ((uint32_t)b[20] << 24) | ((uint32_t)b[21] << 16) | ((uint32_t)b[22] << 8) | b[23];
  if (!ww || !hh) return 0;
  *w = (int)ww;
  *h = (int)hh;
  return 1;
}

// ---- criFsBinder_Find name (set by uiovr_binder_find, read by the decode) -----------------------------------
static char g_find_name[192];
static int g_find_tid;
static int64_t g_find_at;

#define ART_FOUND_MAX 32
typedef struct { int64_t size; int64_t at_ms; char name[192]; } art_found_ent;
static art_found_ent g_art_found[ART_FOUND_MAX];
static int g_art_found_n;

// Two or more different basenames resolved to the same extract_size before the decodes (the game batches Find
// calls and decodes later, so the "last Find" says nothing about which file is decoding): refuse banner swaps for
// ALL pending decodes of that length (`rem` starts at 2 on collision, +1 per additional Find while pending, -1 per
// decode until drained or TTL expires so an undecoded size probe cannot permanently poison the length).
#define ART_AMB_MAX 16
#define ART_AMB_TTL_MS 5000
typedef struct { int64_t size; int rem; int64_t at_ms; } art_amb_ent;
static art_amb_ent g_art_amb[ART_AMB_MAX];
static int g_art_amb_n;

// Helpers below are called with g_art_lock held.
static void art_amb_remove_at(int i) {
  memmove(&g_art_amb[i], &g_art_amb[i + 1], (size_t)(g_art_amb_n - i - 1) * sizeof g_art_amb[0]);
  g_art_amb_n--;
}

static void art_amb_add(int64_t size, int rem, int64_t now) {
  for (int i = 0; i < g_art_amb_n; i++) {
    if (g_art_amb[i].size != size) continue;
    art_amb_remove_at(i);
    break;
  }
  if (g_art_amb_n >= ART_AMB_MAX) {
    art_amb_remove_at(0);
  }
  g_art_amb[g_art_amb_n].size = size;
  g_art_amb[g_art_amb_n].rem = rem;
  g_art_amb[g_art_amb_n].at_ms = now;
  g_art_amb_n++;
}

static int art_amb_bump_if_active(int64_t size, int64_t now) {
  for (int i = 0; i < g_art_amb_n; i++) {
    if (g_art_amb[i].size != size) continue;
    if (now && g_art_amb[i].at_ms && now - g_art_amb[i].at_ms > ART_AMB_TTL_MS) {
      art_amb_remove_at(i);
      return 0;
    }
    {
      int rem = g_art_amb[i].rem < 64 ? g_art_amb[i].rem + 1 : 64;
      int64_t orig_at = g_art_amb[i].at_ms;
      art_amb_remove_at(i);
      g_art_amb[g_art_amb_n].size = size;
      g_art_amb[g_art_amb_n].rem = rem;
      g_art_amb[g_art_amb_n].at_ms = orig_at;
      g_art_amb_n++;
    }
    return 1;
  }
  return 0;
}

static int art_amb_take(int64_t size) {
  int64_t now = now_ms();
  for (int i = 0; i < g_art_amb_n; i++) {
    if (g_art_amb[i].size != size) continue;
    if (now && g_art_amb[i].at_ms && now - g_art_amb[i].at_ms > ART_AMB_TTL_MS) {
      art_amb_remove_at(i);
      return 0;
    }
    g_art_amb[i].rem--;
    if (g_art_amb[i].rem <= 0) art_amb_remove_at(i);
    return 1;
  }
  return 0;
}

void uiovr_art_note_find(const char *base) {
  pthread_mutex_lock(&g_art_lock);
  if (!base) {
    g_find_name[0] = 0;
    g_find_at = 0;
    pthread_mutex_unlock(&g_art_lock);
    return;
  }
  snprintf(g_find_name, sizeof g_find_name, "%s", base);
  g_find_tid = cur_tid();
  g_find_at = now_ms();
  pthread_mutex_unlock(&g_art_lock);
}

void uiovr_art_note_found(int64_t size, const char *base) {
  int64_t now;
  if (size <= 0 || !base || !base[0]) return;
  now = now_ms();
  pthread_mutex_lock(&g_art_lock);
  if (art_amb_bump_if_active(size, now)) {
    // Another Find of an already-ambiguous length before pending decodes drain: extend the guard.
    pthread_mutex_unlock(&g_art_lock);
    return;
  }
  for (int i = 0; i < g_art_found_n; i++) {
    if (g_art_found[i].size != size) continue;
    if (now && g_art_found[i].at_ms && now - g_art_found[i].at_ms > ART_AMB_TTL_MS) {
      // Stale decode-less Find probe expired: drop it and record the new Find cleanly.
      memmove(&g_art_found[i], &g_art_found[i + 1], (size_t)(g_art_found_n - i - 1) * sizeof g_art_found[0]);
      g_art_found_n--;
      break;
    }
    if (strcmp(g_art_found[i].name, base) == 0) {  // the same file Find-ed twice: keep the license
      g_art_found[i].at_ms = now;
      pthread_mutex_unlock(&g_art_lock);
      return;
    }
    // A different file with the same length: neither pending decode of this length is attributable.
    memmove(&g_art_found[i], &g_art_found[i + 1], (size_t)(g_art_found_n - i - 1) * sizeof g_art_found[0]);
    g_art_found_n--;
    art_amb_add(size, 2, now);
    pthread_mutex_unlock(&g_art_lock);
    return;
  }
  if (g_art_found_n >= ART_FOUND_MAX) {
    memmove(&g_art_found[0], &g_art_found[1], (ART_FOUND_MAX - 1) * sizeof g_art_found[0]);
    g_art_found_n = ART_FOUND_MAX - 1;
  }
  g_art_found[g_art_found_n].size = size;
  g_art_found[g_art_found_n].at_ms = now;
  snprintf(g_art_found[g_art_found_n].name, sizeof g_art_found[g_art_found_n].name, "%s", base);
  g_art_found_n++;
  pthread_mutex_unlock(&g_art_lock);
}

// 1 = the single Find for this size (out filled), 0 = nothing known, -1 = two names shared the size.
static int art_found_take(int n, char *out, size_t cap) {
  int hit = 0;
  int64_t now = now_ms();
  pthread_mutex_lock(&g_art_lock);
  if (art_amb_take(n)) {
    pthread_mutex_unlock(&g_art_lock);
    return -1;
  }
  for (int i = 0; i < g_art_found_n; i++) {
    if (g_art_found[i].size != n) continue;
    if (now && g_art_found[i].at_ms && now - g_art_found[i].at_ms > ART_AMB_TTL_MS) {
      memmove(&g_art_found[i], &g_art_found[i + 1], (size_t)(g_art_found_n - i - 1) * sizeof g_art_found[0]);
      g_art_found_n--;
      break;
    }
    snprintf(out, cap, "%s", g_art_found[i].name);
    memmove(&g_art_found[i], &g_art_found[i + 1], (size_t)(g_art_found_n - i - 1) * sizeof g_art_found[0]);
    g_art_found_n--;
    hit = 1;
    break;
  }
  pthread_mutex_unlock(&g_art_lock);
  return hit;
}

// ---- texture bookkeeping -----------------------------------------------------------------------------------
// hiresImg: Image* -> the stand-in's real [w,h] until the texture built from it is resized.
typedef struct { void *img; int w, h; } hires_ent;
#define HIRES_MAX 8
static hires_ent g_hires[HIRES_MAX];
static int g_hires_n;

static void hires_set(void *img, int w, int h) {
  for (int i = 0; i < g_hires_n; i++) {
    if (g_hires[i].img == img) { g_hires[i].w = w; g_hires[i].h = h; return; }
  }
  if (g_hires_n < HIRES_MAX) {
    g_hires[g_hires_n].img = img;
    g_hires[g_hires_n].w = w;
    g_hires[g_hires_n].h = h;
    g_hires_n++;
    return;
  }
  memmove(&g_hires[0], &g_hires[1], (HIRES_MAX - 1) * sizeof g_hires[0]);  // drop the oldest
  g_hires[HIRES_MAX - 1].img = img;
  g_hires[HIRES_MAX - 1].w = w;
  g_hires[HIRES_MAX - 1].h = h;
}

static int hires_take(void *img, int *w, int *h) {
  for (int i = 0; i < g_hires_n; i++) {
    if (g_hires[i].img != img) continue;
    *w = g_hires[i].w;
    *h = g_hires[i].h;
    g_hires[i] = g_hires[--g_hires_n];
    return 1;
  }
  return 0;
}

static void hires_drop(void *img) {
  for (int i = 0; i < g_hires_n; i++) {
    if (g_hires[i].img != img) continue;
    g_hires[i] = g_hires[--g_hires_n];
    return;
  }
}

// ---- banner PNG files --------------------------------------------------------------------------------------
typedef struct { char rel[256]; char *buf; size_t len; } art_file;
static art_file *g_acache;
static int g_acache_n, g_acache_cap;

// jp_banner_art.json paths are relative to the app files dir ("exvius/..."); exvkr_exvius_dir() already ends in
// "exvius/", so strip that prefix (assets outside the pack stay relative to files/).
static void art_rel_path(const char *dir, const char *rel, char *out, size_t cap) {
  if (strncmp(rel, "exvius/", 7) == 0) snprintf(out, cap, "%s%s", dir, rel + 7);
  else snprintf(out, cap, "%s%s", dir, rel);
}

static const art_file *art_file_get(const char *rel, const char *path) {
  const art_file *res = NULL;
  pthread_mutex_lock(&g_art_lock);
  for (int i = 0; i < g_acache_n; i++)
    if (strcmp(g_acache[i].rel, rel) == 0) { res = &g_acache[i]; break; }
  pthread_mutex_unlock(&g_art_lock);
  if (res) return res;
  {
    size_t len = 0;
    char *buf;
    art_file *f;
#ifdef __APPLE__
    // Never block the art lock on a network fetch/resource miss.
    if (!exvkr_file_exists(path)) exvkr_ios_fetch_resource(rel, path);
#endif
    buf = exvkr_read_file(path, &len);
    if (!buf) return NULL;
    pthread_mutex_lock(&g_art_lock);
    for (int i = 0; i < g_acache_n; i++)
      if (strcmp(g_acache[i].rel, rel) == 0) {
        free(buf);
        f = &g_acache[i];
        pthread_mutex_unlock(&g_art_lock);
        return f;
      }
    if (g_acache_n >= g_acache_cap) {
      int nc = g_acache_cap ? g_acache_cap * 2 : 16;
      art_file *nd = (art_file *)realloc(g_acache, (size_t)nc * sizeof *nd);
      if (!nd) { free(buf); pthread_mutex_unlock(&g_art_lock); return NULL; }  // never hand out a buffer we could not track
      g_acache = nd;
      g_acache_cap = nc;
    }
    f = &g_acache[g_acache_n++];
    snprintf(f->rel, sizeof f->rel, "%s", rel);
    f->buf = buf;
    f->len = len;
    pthread_mutex_unlock(&g_art_lock);
    return f;
  }
}

// ---- entry points used by jp_ui_override.c ---------------------------------------------------------------
// Image::initWithImageData onEnter (after the criFsBinder_Find of this decode). 1 = buffer replaced.
int uiovr_art_decode(exvkr_ctx *c, int n) {
  const art_size_ent *hit;
  const art_dim_ent *want;
  const art_file *f;
  const void *src = (const void *)(uintptr_t)c->x[1];
  const char *dir;
  char found_name[192] = "";
  char named[192] = "";
  char sz[24];
  char path[512];
  int pxw = 0, pxh = 0, fw = 0, fh = 0;
  int have_px, dims_ok, name_ok, name_mismatch, found;
  static unsigned skipped, fed;

  if (!art_load()) return 0;
  hit = art_by_size(n);
  if (!hit || !hit->path) return 0;
  found = art_found_take(n, found_name, sizeof found_name);
  have_px = n >= 24 && mem_ok(src, 24) && art_png_size(src, n, &pxw, &pxh);
  art_load_dims();
  want = art_dim(hit->key);
  if (!want) { snprintf(sz, sizeof sz, "%d", n); want = art_dim(sz); }
  pthread_mutex_lock(&g_art_lock);
  if (g_find_at && g_find_tid == cur_tid() && now_ms() - g_find_at < 500 && g_find_name[0])
    snprintf(named, sizeof named, "%s", g_find_name);
  g_find_at = 0;  // one Find authorizes one decode; never let it license a later same-size load
  pthread_mutex_unlock(&g_art_lock);
  if (found < 0) {  // two different files were Find-ed with this length before this decode
    if (skipped++ < 10) EXVKR_LOG("BANNER_ART skip n=%d ambiguous same-size Find", n);
    return 0;
  }
  // An exact CRI (extract_size, name) pair that contradicts hit->key is a same-size different banner (e.g. GL CoW).
  name_mismatch = found_name[0] && strcmp(found_name, hit->key) != 0;
  dims_ok = want && have_px && pxw == want->w && pxh == want->h;
  // exact name match plus banner-sized width (some JP banners are 637 wide; unit sheets are 1000+)
  {
    const char *eff = found_name[0] ? found_name : named;
    name_ok = eff[0] && strcmp(eff, hit->key) == 0 && have_px && pxw >= 400 && pxw < 1000;
  }
  if (name_mismatch || !(dims_ok || name_ok)) {  // never swap a contradicted CRI filename or unrelated sprite sheet
    if (skipped++ < 10) {
      const char *log_name = found_name[0] ? found_name : (named[0] ? named : "-");
      char pxs[24] = "?", wants[24] = "?";
      if (have_px) snprintf(pxs, sizeof pxs, "%dx%d", pxw, pxh);
      if (want) snprintf(wants, sizeof wants, "%dx%d", want->w, want->h);
      EXVKR_LOG("BANNER_ART skip n=%d px=%s want=%s name=%s key=%s", n, pxs, wants, log_name, hit->key);
    }
    return 0;
  }
  dir = exvkr_exvius_dir();
  if (!dir) return 0;
  art_rel_path(dir, hit->path, path, sizeof path);
  f = art_file_get(hit->path, path);
  if (!f) { EXVKR_LOG("BANNER_ART missing %s", hit->path); return 0; }
  c->x[1] = (uint64_t)(uintptr_t)f->buf;
  c->x[2] = (uint64_t)f->len;
  if (art_png_size(f->buf, (int)f->len, &fw, &fh) && fw > ART_BANNER_W)
    hires_set((void *)(uintptr_t)c->x[0], fw, fh);
  if (exvkr_should_log(++fed))
    EXVKR_LOG("BANNER_ART fed %u %s %s", fed, hit->path, name_ok ? "name" : "dims");
  return 1;
}

// Texture2D::initWithImage onEnter/onLeave: returns 1 when this Image is a hi-res stand-in (dims filled in).
int uiovr_art_hires_take(void *img, int *w, int *h) {
  if (!img) return 0;
  return hires_take(img, w, h);
}

void uiovr_art_hires_drop(void *img) {
  if (img) hires_drop(img);
}

// LoginScene::changeNextScene: loadArtMap() can run on splash images before Chaquopy starts and copies the updated
// jp_banner_art.json from app.imy, so drop the cached tables when leaving LoginScene. The decoded PNG buffers stay
// (cocos may still hold a pointer into them), exactly like bytesCache in the Frida script.
static void art_reset_tables(void) {
  // Do NOT free g_by_size/g_dims/g_art_json/g_dims_json: art_by_size()/art_dim() hand back interior pointers
  // that a decode on a native render thread may still be reading after the lock is released, and the entries'
  // key/path strings live inside the JSON. Freeing them here would be a use-after-free. This runs at most a
  // couple of times per app run, so intentionally leak the small one-shot allocations and only drop the
  // index/counters; the next decode reloads them from disk.
  g_by_size = NULL;
  g_by_n = g_by_cap = 0;
  g_art_json = NULL;
  g_art_state = 0;
  g_dims = NULL;
  g_dim_n = g_dim_cap = 0;
  g_dims_json = NULL;
  g_dims_state = 0;
}

// Full purge for the iOS updater: drop the JSON tables and the decoded PNG file cache so the next engine start
// reloads banner art from the freshly installed files. Runs before mark_ready (engine not yet using the buffers).
void uiovr_art_reset(void) {
  pthread_mutex_lock(&g_art_lock);
  art_reset_tables();
  // Do NOT free the decoded PNG cache: a native thread may still hold an art_file* (or its buf) that
  // art_file_get() returned earlier. Leak this small one-shot allocation and only drop the index; the next
  // decode reloads from the freshly installed files.
  g_acache = NULL;
  g_acache_n = g_acache_cap = 0;
  g_art_found_n = 0;
  g_art_amb_n = 0;
  g_find_at = 0;
  g_find_name[0] = 0;
  pthread_mutex_unlock(&g_art_lock);
  EXVKR_LOG("BANNER_ART reset on data install");
}

// LoginScene exit: drop the JSON tables so a copied jp_banner_art.json reloads, but keep the decoded PNG buffers
// (cocos may still hold a pointer into them), exactly like bytesCache in the Frida script.
static void uiovr_art_reset_tables(void) {
  pthread_mutex_lock(&g_art_lock);
  art_reset_tables();
  pthread_mutex_unlock(&g_art_lock);
  EXVKR_LOG("BANNER_ART reset on login exit");
}

// ---- handlers ----------------------------------------------------------------------------------------------
// Texture2D::initWithImage (replace + call_orig): after the original builds the texture, report the 640-wide size.
int exvkr_h_uiovr_tex_init(exvkr_ctx *c) {
  void *tex = (void *)(uintptr_t)c->x[0];
  void *img = (void *)(uintptr_t)c->x[1];
  int w = 0, h = 0;
  int have = uiovr_art_hires_take(img, &w, &h);
  static unsigned fixed;
  exvkr_call_orig(c, uiovr_tex_init);  // clobbers x0/x1/q0~q3, tex/img copied above
  if (!have || !tex || w <= 0 || h <= 0) return 1;
  {
    int nw = ART_BANNER_W;
    int nh = (int)(((int64_t)h * ART_BANNER_W + w / 2) / w);  // Math.round(h * 640 / w)
    int ip = -1, fp = -1;
    if (!mem_ok(tex, 0x110)) {
      EXVKR_LOG("BANNER_ART hires fields unreadable tex=%p", tex);
      return 1;
    }
    for (int o = 8; o < 0x100 && (ip < 0 || fp < 0); o += 4) {
      const char *p = (const char *)tex + o;
      if (ip < 0 && ld32(p) == w && ld32(p + 4) == h) ip = o;
      if (fp < 0 && ldf(p) == (float)w && ldf(p + 4) == (float)h) fp = o;
    }
    if (ip < 0 || fp < 0) {
      EXVKR_LOG("BANNER_ART hires fields not found ip=%d fp=%d", ip, fp);
      return 1;
    }
    st32((char *)tex + ip, nw);
    st32((char *)tex + ip + 4, nh);
    stf((char *)tex + fp, (float)nw);
    stf((char *)tex + fp + 4, (float)nh);
    if (exvkr_should_log(++fixed))
      EXVKR_LOG("BANNER_ART hires %dx%d->%dx%d ip=0x%x fp=0x%x n=%u", w, h, nw, nh, ip, fp, fixed);
  }
  return 1;
}

// Image::~Image: forget a stand-in that never reached a texture.
int exvkr_h_uiovr_image_dtor(exvkr_ctx *c) {
  uiovr_art_hires_drop((void *)(uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_uiovr_startup_update(exvkr_ctx *c) {
  typedef void (*stop_actions_fn)(void *);
  static stop_actions_fn p_stop;
  static unsigned logged_mask;
  static uint32_t last_st;
  static uint64_t st_enter_ns;
  if (!p_stop) {
    p_stop = (stop_actions_fn)exvkr_sym("_ZN7cocos2d4Node14stopAllActionsEv");
    if (!p_stop) return 0;
  }
  char *self = (char *)(uintptr_t)c->x[0];
  if (!self || !mem_ok(self + 0x548, 0x30)) return 0;
  uint32_t st = *(const uint32_t *)(self + 0x548);
  if (st < 2 || st > 5) {
    last_st = 0;
    return 0;
  }
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  uint64_t now_ns = (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
  if (st != last_st) {
    last_st = st;
    st_enter_ns = now_ns;
    return 0;
  }
  if (now_ns - st_enter_ns < 1500000000ULL) return 0;
  static const size_t offs[4] = {0x550, 0x558, 0x568, 0x570};
  void *node = *(void *const *)(self + offs[st - 2]);
  if (node && mem_ok(node, 0xd0)) {
    if (!(logged_mask & (1u << st))) {
      logged_mask |= (1u << st);
      EXVKR_LOG("STARTUP_SKIP state=%u", st);
    }
    p_stop(node);
  }
  return 0;
}

#ifdef __APPLE__
int exvkr_h_uiovr_pool_mgr(exvkr_ctx *c) {
  exvkr_call_orig(c, uiovr_pool_mgr);
  return 1;
}

int exvkr_h_uiovr_mst_load(exvkr_ctx *c) {
  exvkr_call_orig(c, uiovr_mst_load);
  return 1;
}
#else
static uint64_t mst_now_ns(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static int g_mst_worker_tid;
static void *g_mst_worker_pm;
static void *g_mst_worker_pool;
static int g_mst_worker_done;
static int g_mst_worker_ok;
static int g_mst_async_state;
static uint8_t *g_mst_self;
static pthread_t g_mst_thread;
static uint64_t g_mst_start_ns;
static uint64_t g_mst_last_frame_ns;
static uint64_t g_mst_max_gap_ns;
static uint32_t g_mst_frames;

int exvkr_h_uiovr_pool_mgr(exvkr_ctx *c) {
  int wtid = __atomic_load_n(&g_mst_worker_tid, __ATOMIC_ACQUIRE);
  if (wtid && cur_tid() == wtid && g_mst_worker_pm) {
    c->x[0] = (uint64_t)(uintptr_t)g_mst_worker_pm;
    return 1;
  }
  exvkr_call_orig(c, uiovr_pool_mgr);
  return 1;
}

static void *mst_worker_fn(void *arg) {
  (void)arg;
  uintptr_t base = exvkr_base();
  if (!g_mst_worker_pm) {
    g_mst_worker_pm = calloc(1, 0x20);
    if (g_mst_worker_pm) ((void (*)(void *))(base + 0x2167c00))(g_mst_worker_pm);
  }
  __atomic_store_n(&g_mst_worker_tid, cur_tid(), __ATOMIC_RELEASE);
  if (g_mst_worker_pm && !g_mst_worker_pool) {
    g_mst_worker_pool = calloc(1, 0x40);
    if (g_mst_worker_pool) ((void (*)(void *))(base + 0x21674c4))(g_mst_worker_pool);
  }
  void *loader = ((void *(*)(void))(base + 0x1da8a24))();
  int ok = loader ? (int)(((uint8_t (*)(void *))(base + 0x1da9df0))(loader) & 1u) : 0;
  if (g_mst_worker_pool) ((void (*)(void *))(base + 0x2167a08))(g_mst_worker_pool);
  __atomic_store_n(&g_mst_worker_tid, 0, __ATOMIC_RELEASE);
  g_mst_worker_ok = ok;
  __atomic_store_n(&g_mst_worker_done, 1, __ATOMIC_RELEASE);
  return NULL;
}

int exvkr_h_uiovr_mst_load(exvkr_ctx *c) {
  uintptr_t base = exvkr_base();
  uint8_t *self = (uint8_t *)(uintptr_t)c->x[0];
  void (*fn_update_anime)(void *) = (void (*)(void *))(base + 0x1c38f94);
  int (*fn_needs_dl)(void) = (int (*)(void))(base + 0x159f2fc);

  if (g_mst_async_state == 1 && self != g_mst_self) {
    pthread_join(g_mst_thread, NULL);
    g_mst_async_state = 0;
    g_mst_self = NULL;
  }

  if (g_mst_async_state == 0) {
    const char *env = getenv("EXVKR_MST_ASYNC");
    if ((env && env[0] == '0') || !self || !mem_ok(self, 0x580)) {
      exvkr_call_orig(c, uiovr_mst_load);
      return 1;
    }
    int32_t cnt = ld32(self + 0x548);
    if (cnt > 1 || !fn_needs_dl() || *(uint8_t *)(self + 0x57a) != 0) {
      exvkr_call_orig(c, uiovr_mst_load);
      return 1;
    }
    fn_update_anime(self);
    st32(self + 0x548, cnt - 1);
    __atomic_store_n(&g_mst_worker_done, 0, __ATOMIC_RELEASE);
    g_mst_worker_ok = 0;
    g_mst_start_ns = mst_now_ns();
    g_mst_last_frame_ns = g_mst_start_ns;
    g_mst_max_gap_ns = 0;
    g_mst_frames = 1;
    if (pthread_create(&g_mst_thread, NULL, mst_worker_fn, NULL) != 0) {
      st32(self + 0x548, cnt);
      exvkr_call_orig(c, uiovr_mst_load);
      return 1;
    }
    g_mst_self = self;
    g_mst_async_state = 1;
    EXVKR_LOG("MST_ASYNC_START");
    return 1;
  }

  fn_update_anime(self);
  uint64_t cur = mst_now_ns();
  uint64_t gap = cur - g_mst_last_frame_ns;
  if (gap > g_mst_max_gap_ns) g_mst_max_gap_ns = gap;
  g_mst_last_frame_ns = cur;
  g_mst_frames++;
  if (!__atomic_load_n(&g_mst_worker_done, __ATOMIC_ACQUIRE)) return 1;

  pthread_join(g_mst_thread, NULL);
  g_mst_async_state = 0;
  g_mst_self = NULL;
  EXVKR_LOG("MST_ASYNC_DONE total_ms=%.1f frames=%u max_frame_gap_ms=%.1f ok=%d",
            (double)(cur - g_mst_start_ns) / 1e6, g_mst_frames,
            (double)g_mst_max_gap_ns / 1e6, g_mst_worker_ok);
  if (g_mst_worker_ok) {
    st32(self + 0x544, 10);
    return 1;
  }
  exvkr_note_mst_load_fail();
  st32(self + 0x548, 1);
  exvkr_call_orig(c, uiovr_mst_load);
  return 1;
}
#endif

// LoginScene::changeNextScene: invalidate the art tables (W5 owns this symbol).
int exvkr_h_uiovr_login_next(exvkr_ctx *c) {
  (void)c;
#ifndef __APPLE__
  if (g_mst_async_state == 1) {
    pthread_join(g_mst_thread, NULL);
    g_mst_async_state = 0;
    g_mst_self = NULL;
  }
#endif
  uiovr_art_reset_tables();
  return 0;
}

// ShopBannerScrlList::addBanner(BannerMst*, int): skip duplicate imageName banners in ShopTopScene carousel.
#define SHOP_BNR_MAX 32
int exvkr_h_uiovr_shop_banner_add(exvkr_ctx *c) {
  static void *last_self;
  static char seen[SHOP_BNR_MAX][128];
  static int seen_n;
  void *self = (void *)(uintptr_t)c->x[0];
  const char *banner = (const char *)(uintptr_t)c->x[1];
  if (self != last_self) {
    last_self = self;
    seen_n = 0;
  }
  if (banner && mem_ok(banner + 0x68, 24)) {
    size_t n = 0;
    const char *img = exvkr_str_data(banner + 0x68, &n);
    if (img && n > 0 && n < sizeof seen[0]) {
      for (int i = 0; i < seen_n; i++) {
        if (strlen(seen[i]) == n && memcmp(seen[i], img, n) == 0) return 1;
      }
      if (seen_n < SHOP_BNR_MAX) {
        memcpy(seen[seen_n], img, n);
        seen[seen_n][n] = 0;
        seen_n++;
      }
    }
  }
  exvkr_call_orig(c, uiovr_shop_banner_add);
  return 1;
}
