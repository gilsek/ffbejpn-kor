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

static pthread_mutex_t g_art_lock = PTHREAD_MUTEX_INITIALIZER;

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

typedef struct { int64_t size; int orig_idx; const char *key; const char *path; } art_size_ent;

static exvkr_json *g_art_json;
static art_size_ent *g_by_size;
static int g_by_n, g_by_cap;
static int g_art_state;

static int art_size_cmp(const void *a, const void *b) {
  const art_size_ent *ea = (const art_size_ent *)a;
  const art_size_ent *eb = (const art_size_ent *)b;
  if (ea->size != eb->size) return (ea->size > eb->size) - (ea->size < eb->size);
  return (ea->orig_idx > eb->orig_idx) - (ea->orig_idx < eb->orig_idx);
}

static uint32_t art_fnv1a_str(const char *s) {
  uint32_t h = 2166136261u;
  if (!s) return h;
  while (*s) {
    h ^= (unsigned char)*s++;
    h *= 16777619u;
  }
  return h;
}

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
    g_by_size[g_by_n].orig_idx = i;
    g_by_size[g_by_n].key = key;
    g_by_size[g_by_n].path = rel;
    g_by_n++;
  }
  if (g_by_n > 1) qsort(g_by_size, (size_t)g_by_n, sizeof *g_by_size, art_size_cmp);
  g_art_json = j;
  g_art_state = 1;
  EXVKR_LOG("BANNER_ART map=%d stamp=%s", g_by_n, exvkr_json_str(exvkr_json_get(j, "stamp"), "-"));
  ok = 1;
done:
  pthread_mutex_unlock(&g_art_lock);
  return ok;
}

static const art_size_ent *art_by_size(int n) {
  const art_size_ent *hit = NULL;
  pthread_mutex_lock(&g_art_lock);
  int lo = 0, hi = g_by_n - 1;
  while (lo <= hi) {
    int mid = lo + (hi - lo) / 2;
    int64_t sz = g_by_size[mid].size;
    if (sz == n) {
      hit = &g_by_size[mid];
      while (mid + 1 < g_by_n && g_by_size[mid + 1].size == n) {
        mid++;
        hit = &g_by_size[mid];
      }
      break;
    }
    if (sz < n) lo = mid + 1;
    else hi = mid - 1;
  }
  pthread_mutex_unlock(&g_art_lock);
  return hit;
}

typedef struct { const char *name; int w, h; } art_dim_ent;

static exvkr_json *g_dims_json;
static art_dim_ent *g_dims;
static int g_dim_n, g_dim_cap;
static int *g_dim_ht;
static int g_dim_ht_cap;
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
  {
    int cap = 16;
    while (cap < g_dim_n * 2) cap *= 2;
    free(g_dim_ht);
    g_dim_ht = (int *)malloc((size_t)cap * sizeof(int));
    if (g_dim_ht) {
      g_dim_ht_cap = cap;
      for (int i = 0; i < cap; i++) g_dim_ht[i] = -1;
      for (int i = g_dim_n - 1; i >= 0; i--) {
        uint32_t slot = art_fnv1a_str(g_dims[i].name) & (uint32_t)(cap - 1);
        while (g_dim_ht[slot] >= 0) {
          if (strcmp(g_dims[g_dim_ht[slot]].name, g_dims[i].name) == 0) { slot = (uint32_t)cap; break; }
          slot = (slot + 1u) & (uint32_t)(cap - 1);
        }
        if (slot < (uint32_t)cap) g_dim_ht[slot] = i;
      }
    } else {
      g_dim_ht_cap = 0;
    }
  }
  g_dims_json = j;
  g_dims_state = 1;
  EXVKR_LOG("BANNER_ART dims=%d", g_dim_n);
  ok = 1;
done:
  pthread_mutex_unlock(&g_art_lock);
  return ok;
}

static const art_dim_ent *art_dim(const char *name) {
  const art_dim_ent *hit = NULL;
  if (!name) return NULL;
  pthread_mutex_lock(&g_art_lock);
  if (g_dim_ht && g_dim_ht_cap > 0) {
    uint32_t slot = art_fnv1a_str(name) & (uint32_t)(g_dim_ht_cap - 1);
    for (int p = 0; p < g_dim_ht_cap; p++) {
      int idx = g_dim_ht[slot];
      if (idx < 0) break;
      if (strcmp(g_dims[idx].name, name) == 0) { hit = &g_dims[idx]; break; }
      slot = (slot + 1u) & (uint32_t)(g_dim_ht_cap - 1);
    }
  } else {
    for (int i = g_dim_n - 1; i >= 0; i--)
      if (strcmp(g_dims[i].name, name) == 0) { hit = &g_dims[i]; break; }
  }
  pthread_mutex_unlock(&g_art_lock);
  return hit;
}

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

static char g_find_name[192];
static int g_find_tid;
static int64_t g_find_at;

#define ART_FOUND_MAX 32
typedef struct { int64_t size; int64_t at_ms; char name[192]; } art_found_ent;
static art_found_ent g_art_found[ART_FOUND_MAX];
static int g_art_found_n;

#define ART_AMB_MAX 16
#define ART_AMB_TTL_MS 5000
typedef struct { int64_t size; int rem; int64_t at_ms; } art_amb_ent;
static art_amb_ent g_art_amb[ART_AMB_MAX];
static int g_art_amb_n;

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
    pthread_mutex_unlock(&g_art_lock);
    return;
  }
  for (int i = 0; i < g_art_found_n; i++) {
    if (g_art_found[i].size != size) continue;
    if (now && g_art_found[i].at_ms && now - g_art_found[i].at_ms > ART_AMB_TTL_MS) {
      memmove(&g_art_found[i], &g_art_found[i + 1], (size_t)(g_art_found_n - i - 1) * sizeof g_art_found[0]);
      g_art_found_n--;
      break;
    }
    if (strcmp(g_art_found[i].name, base) == 0) {
      g_art_found[i].at_ms = now;
      pthread_mutex_unlock(&g_art_lock);
      return;
    }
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
  memmove(&g_hires[0], &g_hires[1], (HIRES_MAX - 1) * sizeof g_hires[0]);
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

typedef struct { char rel[256]; char *buf; size_t len; } art_file;
static art_file *g_acache;
static int g_acache_n, g_acache_cap;
static uint64_t g_art_gen = 0;

static void art_rel_path(const char *dir, const char *rel, char *out, size_t cap) {
  if (strncmp(rel, "exvius/", 7) == 0) snprintf(out, cap, "%s%s", dir, rel + 7);
  else snprintf(out, cap, "%s%s", dir, rel);
}

static int art_file_get(const char *rel, const char *path, const char **out_buf, size_t *out_len) {
  pthread_mutex_lock(&g_art_lock);
  for (int i = 0; i < g_acache_n; i++)
    if (strcmp(g_acache[i].rel, rel) == 0) {
      *out_buf = g_acache[i].buf;
      *out_len = g_acache[i].len;
      pthread_mutex_unlock(&g_art_lock);
      return 1;
    }
  uint64_t gen = g_art_gen;
  pthread_mutex_unlock(&g_art_lock);
  {
    size_t len = 0;
    char *buf;
    art_file *f;
#ifdef __APPLE__
    if (!exvkr_file_exists(path)) exvkr_ios_fetch_resource(rel, path);
#endif
    buf = exvkr_read_file(path, &len);
    if (!buf) return 0;
    pthread_mutex_lock(&g_art_lock);
    if (g_art_gen != gen) {
      free(buf);
      pthread_mutex_unlock(&g_art_lock);
      return 0;
    }
    for (int i = 0; i < g_acache_n; i++)
      if (strcmp(g_acache[i].rel, rel) == 0) {
        *out_buf = g_acache[i].buf;
        *out_len = g_acache[i].len;
        free(buf);
        pthread_mutex_unlock(&g_art_lock);
        return 1;
      }
    if (g_acache_n >= g_acache_cap) {
      int nc = g_acache_cap ? g_acache_cap * 2 : 16;
      art_file *nd = (art_file *)realloc(g_acache, (size_t)nc * sizeof *nd);
      if (!nd) { free(buf); pthread_mutex_unlock(&g_art_lock); return 0; }
      g_acache = nd;
      g_acache_cap = nc;
    }
    f = &g_acache[g_acache_n++];
    snprintf(f->rel, sizeof f->rel, "%s", rel);
    f->buf = buf;
    f->len = len;
    *out_buf = buf;
    *out_len = len;
    pthread_mutex_unlock(&g_art_lock);
    return 1;
  }
}

int uiovr_art_decode(exvkr_ctx *c, int n) {
  const art_size_ent *hit;
  const art_dim_ent *want;
  const char *fbuf = NULL;
  size_t flen = 0;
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
  g_find_at = 0;
  pthread_mutex_unlock(&g_art_lock);
  if (found < 0) {
    if (skipped++ < 10) EXVKR_LOG("BANNER_ART skip n=%d ambiguous same-size Find", n);
    return 0;
  }
  name_mismatch = found_name[0] && strcmp(found_name, hit->key) != 0;
  dims_ok = want && have_px && pxw == want->w && pxh == want->h;
  {
    const char *eff = found_name[0] ? found_name : named;
    name_ok = eff[0] && strcmp(eff, hit->key) == 0 && have_px && pxw >= 400 && pxw < 1000;
  }
  if (name_mismatch || !(dims_ok || name_ok)) {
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
  if (!art_file_get(hit->path, path, &fbuf, &flen)) { EXVKR_LOG("BANNER_ART missing %s", hit->path); return 0; }
  c->x[1] = (uint64_t)(uintptr_t)fbuf;
  c->x[2] = (uint64_t)flen;
  if (art_png_size(fbuf, (int)flen, &fw, &fh) && fw > ART_BANNER_W)
    hires_set((void *)(uintptr_t)c->x[0], fw, fh);
  if (exvkr_should_log(++fed))
    EXVKR_LOG("BANNER_ART fed %u %s %s", fed, hit->path, name_ok ? "name" : "dims");
  return 1;
}

int uiovr_art_hires_take(void *img, int *w, int *h) {
  if (!img) return 0;
  return hires_take(img, w, h);
}

void uiovr_art_hires_drop(void *img) {
  if (img) hires_drop(img);
}

static void art_reset_tables(void) {
  /* Intentionally leak old tables/JSON on rare data-reinstall reset so concurrent
   * callers holding pointers returned after g_art_lock unlock cannot hit UAF. */
  g_by_size = NULL;
  g_by_n = g_by_cap = 0;
  g_art_json = NULL;
  g_art_state = 0;
  g_dim_ht = NULL;
  g_dim_ht_cap = 0;
  g_dims = NULL;
  g_dim_n = g_dim_cap = 0;
  g_dims_json = NULL;
  g_dims_state = 0;
}

void uiovr_art_reset(void) {
  pthread_mutex_lock(&g_art_lock);
  g_art_gen++;
  art_reset_tables();
  /* art_file_get copies rel/buf/len under the lock, so the metadata array cannot escape and is freed.
   * shortcut: payload buffers stay unfreed on the rare data-reinstall reset to match art_reset_tables()
   * UAF safety -- buf is handed to the engine via c->x[1] with no posthook, so freeing could race a
   * concurrent decode/render thread. One-time leak per data install is the safe tradeoff. */
  free(g_acache);
  g_acache = NULL;
  g_acache_n = g_acache_cap = 0;
  g_art_found_n = 0;
  g_art_amb_n = 0;
  g_find_at = 0;
  g_find_name[0] = 0;
  pthread_mutex_unlock(&g_art_lock);
  EXVKR_LOG("BANNER_ART reset on data install");
}

int exvkr_h_uiovr_tex_init(exvkr_ctx *c) {
  void *tex = (void *)(uintptr_t)c->x[0];
  void *img = (void *)(uintptr_t)c->x[1];
  int w = 0, h = 0;
  int have = uiovr_art_hires_take(img, &w, &h);
  static unsigned fixed;
  exvkr_call_orig(c, uiovr_tex_init);
  if (!have || !tex || w <= 0 || h <= 0) return 1;
  {
    int nw = ART_BANNER_W;
    int nh = (int)(((int64_t)h * ART_BANNER_W + w / 2) / w);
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

int exvkr_h_uiovr_image_dtor(exvkr_ctx *c) {
  uiovr_art_hires_drop((void *)(uintptr_t)c->x[0]);
  return 0;
}

#ifdef __APPLE__
int exvkr_h_uiovr_home_gate(exvkr_ctx *c) {
  (void)c;
  return 0;
}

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

static __thread void *tl_mst_pm;
static int g_mst_worker_tid;
static void *g_mst_par_pm[6];
static void *g_mst_par_pool[6];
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
  void *tpm = tl_mst_pm;
  if (tpm) {
    c->x[0] = (uint64_t)(uintptr_t)tpm;
    return 1;
  }
  int wtid = __atomic_load_n(&g_mst_worker_tid, __ATOMIC_ACQUIRE);
  if (wtid && cur_tid() == wtid && g_mst_par_pm[0]) {
    c->x[0] = (uint64_t)(uintptr_t)g_mst_par_pm[0];
    return 1;
  }
  exvkr_call_orig(c, uiovr_pool_mgr);
  return 1;
}

static void *mst_tree_next(void *n) {
  if (!n || !mem_ok(n, 0x18)) return NULL;
  void *r = *(void **)((uintptr_t)n + 0x08);
  if (r) {
    n = r;
    int guard = 0;
    while (guard++ < 64) {
      if (!mem_ok(n, 0x08)) return NULL;
      void *l = *(void **)n;
      if (!l) return n;
      n = l;
    }
    return NULL;
  }
  int guard = 0;
  while (guard++ < 64 && mem_ok(n, 0x18)) {
    void *p = *(void **)((uintptr_t)n + 0x10);
    if (!p || !mem_ok(p, 0x08)) return NULL;
    if (*(void **)p == n) return p;
    n = p;
  }
  return NULL;
}

/* JP 11.0.0 getMstFileName returns the bare 8-byte table ID.
 * Negative priorities are consumers, kept in map order after all producers. */
enum { MST_POST_JOIN = -1 };
static int mst_item_prio(void *item) {
  if (!item || !mem_ok(item, 0x10)) return 0;
  void **vt = *(void ***)item;
  if (!vt || !mem_ok(vt, 0x40)) return 0;
  const char *fn = ((const char *(*)(void *))vt[0x38 / 8])(item);
  if (!fn) return 0;
  if (!strcmp(fn, "S67QEJsz") || /* F_EQUIP_ITEM_MST: EquipUtil reads Ability/Magic */
      !strcmp(fn, "8TtR1ezF") || /* F_GUEST_UNIT_MST */
      !strcmp(fn, "qRb73JSY") || /* F_GACHA_SELECT_UNIT_MST: UnitMstList */
      !strcmp(fn, "VMIe9c6U"))   /* F_SEASON_EVENT_ABILITY_MST */
    return MST_POST_JOIN;
  if (!strcmp(fn, "TK61DudV")) return 800;
  if (!strcmp(fn, "SsidX62G")) return 700;
  if (!strcmp(fn, "c5T4PIyL")) return 600;
  if (!strcmp(fn, "Eb5ewi87")) return 400;
  if (!strcmp(fn, "RU2MH9o5")) return 300;
  if (!strcmp(fn, "7FGj2bCh")) return 200;
  if (!strcmp(fn, "Snj41EiQ")) return 100;
  return 0;
}

typedef struct {
  uintptr_t base;
  void **wl_items;
  int wl_count;
  volatile int wl_next;
  volatile int any_fail;
} mst_par_ctx;

typedef struct {
  mst_par_ctx *ctx;
  int slot;
} mst_par_arg;

static int mst_init_slot_tls(uintptr_t base, int slot) {
  if (!g_mst_par_pm[slot]) {
    g_mst_par_pm[slot] = calloc(1, 0x20);
    if (g_mst_par_pm[slot]) ((void (*)(void *))(base + 0x2167c00))(g_mst_par_pm[slot]);
  }
  tl_mst_pm = g_mst_par_pm[slot];
  if (g_mst_par_pm[slot] && !g_mst_par_pool[slot]) {
    g_mst_par_pool[slot] = calloc(1, 0x40);
    if (g_mst_par_pool[slot]) ((void (*)(void *))(base + 0x21674c4))(g_mst_par_pool[slot]);
  }
  if (!g_mst_par_pool[slot]) {
    tl_mst_pm = NULL;
    return 0;
  }
  return 1;
}

static void mst_drain_slot_tls(uintptr_t base, int slot) {
  if (g_mst_par_pool[slot]) ((void (*)(void *))(base + 0x2167a08))(g_mst_par_pool[slot]);
  tl_mst_pm = NULL;
}

static void mst_run_wl_items(mst_par_ctx *ctx) {
  for (;;) {
    int idx = __atomic_fetch_add(&ctx->wl_next, 1, __ATOMIC_RELAXED);
    if (idx >= ctx->wl_count) break;
    void *item = ctx->wl_items[idx];
    void **vt = *(void ***)item;
    uint64_t t_item = mst_now_ns();
    int st = ((int (*)(void *))vt[0x10 / 8])(item);
    EXVKR_LOG("MST_WL_DONE idx=%d ms=%.1f", idx, (double)(mst_now_ns() - t_item) / 1e6);
    if (st != 0) {
      const char *fn = ((const char *(*)(void *))vt[0x38 / 8])(item);
      EXVKR_LOG("MST_PAR_ITEM_FAIL file=%s st=%d", fn ? fn : "-", st);
      __atomic_store_n(&ctx->any_fail, 1, __ATOMIC_RELEASE);
    }
  }
}

static void *mst_par_worker_fn(void *arg) {
  mst_par_arg *a = (mst_par_arg *)arg;
  mst_par_ctx *ctx = a->ctx;
  int slot = a->slot;
  if (!mst_init_slot_tls(ctx->base, slot)) return NULL;
  mst_run_wl_items(ctx);
  mst_drain_slot_tls(ctx->base, slot);
  return NULL;
}

/* JP 11.0.0 SpDungeonCondMstList::getMstWithAreaId reads the count
 * from its cocos2d array. Invalid or unknown layouts use the original. */
static int mst_conditions_empty(uintptr_t base) {
  void *list = ((void *(*)(void))(base + 0x1c894c8))();
  if (!mem_ok(list, 0x38)) return 0;
  void *array;
  memcpy(&array, (uint8_t *)list + 0x30, sizeof array);
  if (!mem_ok(array, sizeof(size_t))) return 0;
  size_t count;
  memcpy(&count, array, sizeof count);
  return count == 0;
}

/* The home orb checks for a mission of type 2. Every successful path
 * requires a non-null area condition first. Do not change Gate scenes. */
int exvkr_h_uiovr_home_gate(exvkr_ctx *c) {
  uintptr_t base = exvkr_base();
  if (c->x[30] != base + 0x1651eac || (int)c->x[0] != 2 || !mst_conditions_empty(base)) return 0;
  c->x[0] = 0;
  EXVKR_LOG("MST_HOME_GATE empty=1");
  return 1;
}

/* Gate/Seal reset their vectors and only append IDs from area conditions.
 * Even a previously emptied vector must be handled by the game. */
static int mst_exchange_empty(uintptr_t base) {
  if (!mst_conditions_empty(base)) return 0;
  uintptr_t gate[3], seal[3];
  memcpy(gate, (const void *)(base + 0x2e781d0), sizeof gate);
  memcpy(seal, (const void *)(base + 0x2e76d38), sizeof seal);
  return !gate[0] && !gate[1] && !gate[2] && !seal[0] && !seal[1] && !seal[2];
}

static int mst_load_all_parallel(uintptr_t base, void *loader) {
  int n_threads = 4;
  const char *env = getenv("EXVKR_MST_THREADS");
  if (env && env[0]) {
    char *end = NULL;
    long v = strtol(env, &end, 10);
    if (end != env && *end == '\0') {
      if (v == 0) n_threads = 1;
      else if (v >= 1 && v <= 6) n_threads = (int)v;
    }
  }

  __atomic_store_n(&g_mst_worker_tid, cur_tid(), __ATOMIC_RELEASE);

  if (n_threads <= 1) {
    int ok = (int)(((uint8_t (*)(void *))(base + 0x1da9df0))(loader) & 1u);
    __atomic_store_n(&g_mst_worker_tid, 0, __ATOMIC_RELEASE);
    mst_drain_slot_tls(base, 0);
    return ok;
  }

  void *wl_items[16];
  int wl_prios[16];
  int wl_count = 0;
  void *seq_items[512];
  int seq_count = 0;
  void *post_join_items[16];
  int post_join_count = 0;
  void *end_sentinel = (void *)((uintptr_t)loader + 0x10);
  void *n = mem_ok(loader, 0x18) ? *(void **)((uintptr_t)loader + 0x08) : NULL;
  int fallback = 0;
  int steps = 0;
  while (n && n != end_sentinel) {
    if (steps++ >= 1024) { fallback = 1; break; }
    if (seq_count >= 512 || !mem_ok(n, 0x40)) { fallback = 1; break; }
    void *item = *(void **)((uintptr_t)n + 0x38);
    if (!item || !mem_ok(item, 0x10)) { fallback = 1; break; }
    void **vt = *(void ***)item;
    if (!vt || !mem_ok(vt, 0x40)) { fallback = 1; break; }
    uint8_t needs = ((uint8_t (*)(void *))vt[0x28 / 8])(item) & 1u;
    if (needs) {
      int pr = mst_item_prio(item);
      if (pr == MST_POST_JOIN) {
        if (post_join_count >= 16) { fallback = 1; break; }
        post_join_items[post_join_count++] = item;
      } else if (pr > 0 && wl_count < 16) {
        wl_items[wl_count] = item;
        wl_prios[wl_count] = pr;
        wl_count++;
      } else {
        seq_items[seq_count++] = item;
      }
    }
    n = mst_tree_next(n);
  }
  if (!n) fallback = 1;

  if (fallback || wl_count == 0) {
    int ok = (int)(((uint8_t (*)(void *))(base + 0x1da9df0))(loader) & 1u);
    __atomic_store_n(&g_mst_worker_tid, 0, __ATOMIC_RELEASE);
    mst_drain_slot_tls(base, 0);
    return ok;
  }

  for (int i = 1; i < wl_count; i++) {
    void *it = wl_items[i];
    int pr = wl_prios[i];
    int j = i - 1;
    while (j >= 0 && wl_prios[j] < pr) {
      wl_items[j + 1] = wl_items[j];
      wl_prios[j + 1] = wl_prios[j];
      j--;
    }
    wl_items[j + 1] = it;
    wl_prios[j + 1] = pr;
  }

  int max_aux = n_threads - 1;
  int n_aux = wl_count < max_aux ? wl_count : max_aux;
  if (n_aux < 0) n_aux = 0;

  mst_par_ctx ctx;
  ctx.base = base;
  ctx.wl_items = wl_items;
  ctx.wl_count = wl_count;
  ctx.wl_next = 0;
  ctx.any_fail = 0;

  mst_par_arg args[6];
  pthread_t threads[6];
  int spawned = 0;
  uint64_t t0 = mst_now_ns();

  for (int i = 0; i < n_aux; i++) {
    args[i + 1].ctx = &ctx;
    args[i + 1].slot = i + 1;
    if (pthread_create(&threads[spawned], NULL, mst_par_worker_fn, &args[i + 1]) == 0) {
      spawned++;
    }
  }

  /* Worker 0 (this thread): run independent serial items including MAGIC in map order. */
  for (int i = 0; i < seq_count; i++) {
    void *item = seq_items[i];
    void **vt = *(void ***)item;
    int st = ((int (*)(void *))vt[0x10 / 8])(item);
    if (st != 0) {
      const char *fn = ((const char *(*)(void *))vt[0x38 / 8])(item);
      EXVKR_LOG("MST_PAR_ITEM_FAIL file=%s st=%d", fn ? fn : "-", st);
      __atomic_store_n(&ctx.any_fail, 1, __ATOMIC_RELEASE);
    }
  }
  EXVKR_LOG("MST_SEQ_DONE ms=%.1f", (double)(mst_now_ns() - t0) / 1e6);
  /* Help finish any remaining whitelist items if worker 0 finishes first. */
  mst_run_wl_items(&ctx);

  for (int i = 0; i < spawned; i++) {
    pthread_join(threads[i], NULL);
  }

  /* All successful creates above are joined. Worker 0 has also finished
   * MAGIC and any leftover whitelist entries (including ABILITY). */
  int failed = __atomic_load_n(&ctx.any_fail, __ATOMIC_ACQUIRE);
  for (int i = 0; !failed && i < post_join_count; ++i) {
    void *item = post_join_items[i];
    void **vt = *(void ***)item;
    int st = ((int (*)(void *))vt[0x10 / 8])(item);
    if (st != 0) {
      const char *fn = ((const char *(*)(void *))vt[0x38 / 8])(item);
      EXVKR_LOG("MST_POST_ITEM_FAIL file=%s st=%d", fn ? fn : "-", st);
      failed = 1;
    }
  }
  double dt_ms = (double)(mst_now_ns() - t0) / 1e6;
  int ok = 0;
  if (failed) {
    EXVKR_LOG("MST_PAR_FALLBACK wl=%d seq=%d", wl_count, seq_count);
    ok = (int)(((uint8_t (*)(void *))(base + 0x1da9df0))(loader) & 1u);
  } else {
    uint64_t tp = mst_now_ns();
    int empty = mst_exchange_empty(base);
    if (!empty) {
      ((void (*)(void))(base + 0x10d7dc0))(); /* GateUtil::setExchangeGachaIdList */
      ((void (*)(void))(base + 0x1104040))(); /* SealUtil::setExchangeGachaIdList */
    }
    ((void (*)(void))(base + 0x10d2d30))(); /* VisionCardUtils::calcAllUserVcStatus */
    ((void (*)(void))(base + 0x10fc740))(); /* VisionCardUtils::calcReinforcesVcStatus */
    ((void (*)(void))(base + 0x10dab10))(); /* VisionCardUtils::calcFriendsVcStatus */
    ((void (*)(void))(base + 0x1137e00))(); /* VisionCardUtils::calcFriendsRestartVcStatus */
    void *ability = ((void *(*)(void))(base + 0x1c63648))();
    unsigned rows = ability ? ((unsigned (*)(void *))(base + 0x21d3cc4))(ability) : 0;
    EXVKR_LOG("MST_POST_DONE empty=%d abilities=%u ms=%.1f", empty, rows, (mst_now_ns() - tp) / 1e6);
    ok = 1;
  }
  __atomic_store_n(&g_mst_worker_tid, 0, __ATOMIC_RELEASE);
  uint64_t td = mst_now_ns();
  mst_drain_slot_tls(base, 0);
  EXVKR_LOG("MST_DRAIN_DONE ms=%.1f", (mst_now_ns() - td) / 1e6);
  EXVKR_LOG("MST_PAR_DONE threads=%d wl=%d seq=%d post=%d fail=%d ms=%.1f",
            spawned + 1, wl_count, seq_count, post_join_count, failed, dt_ms);
  return ok;
}

static void *mst_worker_fn(void *arg) {
  (void)arg;
  uintptr_t base = exvkr_base();
  if (!mst_init_slot_tls(base, 0)) {
    g_mst_worker_ok = 0;
    __atomic_store_n(&g_mst_worker_done, 1, __ATOMIC_RELEASE);
    return NULL;
  }
  void *loader = ((void *(*)(void))(base + 0x1da8a24))();
  int ok = 0;
  if (loader) {
    ok = mst_load_all_parallel(base, loader);
  } else {
    mst_drain_slot_tls(base, 0);
  }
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

int exvkr_h_uiovr_login_next(exvkr_ctx *c) {
  (void)c;
#ifndef __APPLE__
  if (g_mst_async_state == 1) {
    pthread_join(g_mst_thread, NULL);
    g_mst_async_state = 0;
    g_mst_self = NULL;
  }
#endif
  /* Keep BANNER_ART tables cached across login transitions; reset only on uiovr_art_reset(). */
  return 0;
}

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
