#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#ifndef __APPLE__
#include <sys/syscall.h>
#endif
#include <time.h>
#include <unistd.h>
#include <pthread.h>

#include "exvkr.h"
#include "exvkr_sites.h"

void uiovr_art_note_find(const char *base);
void uiovr_art_note_found(int64_t size, const char *base);
int uiovr_art_decode(exvkr_ctx *c, int n);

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

static int safe_str(const char *p, char *out, size_t cap) {
  size_t pg = page_size();
  size_t i = 0;
  if (!p || cap < 2) return 0;
  while (i < cap - 1) {
    size_t off = ((uintptr_t)(p + i)) & (pg - 1);
    size_t chunk = pg - off;
    size_t j = 0;
    if (chunk > cap - 1 - i) chunk = cap - 1 - i;
    if (!mem_ok(p + i, chunk)) break;
    while (j < chunk && p[i + j]) { out[i + j] = p[i + j]; j++; }
    i += j;
    if (j < chunk) { out[i] = 0; return 1; }
  }
  out[i] = 0;
  return i > 0;
}

#define UK_NAME_MAX 128
#define UK_NAMES_MAX 2048
#define UK_PEND_MAX 16
#define UK_CACHE_MAX_FILES 256
#define UK_CACHE_MAX_BYTES (16u * 1024u * 1024u)
#define UK_ICON_MAX 32
#define UK_ICON_LEN 512

static char g_uiko_names[UK_NAMES_MAX][UK_NAME_MAX];
static int g_uiko_n;
static int g_uiko_state;

static pthread_mutex_t g_uiko_lock = PTHREAD_MUTEX_INITIALIZER;

typedef struct { int64_t size; char name[UK_NAME_MAX]; } uiko_pend;
static uiko_pend g_pend[UK_PEND_MAX];
static int g_pend_n;

#define UK_AMB_MAX 32
static int64_t g_amb_sizes[UK_AMB_MAX];
static int g_amb_n;

typedef struct { char name[UK_NAME_MAX]; char *buf; size_t len; } uiko_file;
static uiko_file *g_ucache;
static int g_ucache_n, g_ucache_cap;
static size_t g_ucache_bytes;

static int uiko_name_cmp(const void *a, const void *b) {
  return strcmp((const char *)a, (const char *)b);
}

static int uiko_amb_has(int64_t size) {
  for (int i = 0; i < g_amb_n; i++)
    if (g_amb_sizes[i] == size) return 1;
  return 0;
}

static void uiko_amb_add(int64_t size) {
  for (int i = 0; i < g_amb_n; i++) {
    if (g_amb_sizes[i] != size) continue;
    memmove(&g_amb_sizes[i], &g_amb_sizes[i + 1], (size_t)(g_amb_n - i - 1) * sizeof g_amb_sizes[0]);
    g_amb_n--;
    break;
  }
  if (g_amb_n >= UK_AMB_MAX) {
    memmove(&g_amb_sizes[0], &g_amb_sizes[1], (UK_AMB_MAX - 1) * sizeof g_amb_sizes[0]);
    g_amb_n = UK_AMB_MAX - 1;
  }
  g_amb_sizes[g_amb_n++] = size;
}

static void uiko_amb_clear(int64_t size) {
  for (int i = 0; i < g_amb_n; i++) {
    if (g_amb_sizes[i] != size) continue;
    memmove(&g_amb_sizes[i], &g_amb_sizes[i + 1], (size_t)(g_amb_n - i - 1) * sizeof g_amb_sizes[0]);
    g_amb_n--;
    return;
  }
}

static int uiko_ready(void) {
  const char *dir;
#ifdef __APPLE__
  char path[512];
#else
  char path[256];
#endif
  char *t;
  size_t len = 0;
  char *p;
  pthread_mutex_lock(&g_uiko_lock);
  if (g_uiko_state) {
    int ready = g_uiko_state > 0;
    pthread_mutex_unlock(&g_uiko_lock);
    return ready;
  }
  g_uiko_state = -1;
  dir = exvkr_ui_ko_dir();
  if (!dir) { pthread_mutex_unlock(&g_uiko_lock); return 0; }
  snprintf(path, sizeof path, "%sindex.txt", dir);
  t = exvkr_read_file(path, &len);
  if (!t) { EXVKR_LOG("UIKO no index, not installed"); pthread_mutex_unlock(&g_uiko_lock); return 0; }
  p = t;
  char *limit = t + len;
  while (p < limit && *p && g_uiko_n < UK_NAMES_MAX) {
    char *e = p;
    char *s, *end;
    size_t l;
    while (e < limit && *e && *e != '\n') e++;
    s = p;
    while (s < e && (*s == ' ' || *s == '\t' || *s == '\r')) s++;
    end = e;
    while (end > s && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r')) end--;
    l = (size_t)(end - s);
    if (l > 0 && l < UK_NAME_MAX) {
      memcpy(g_uiko_names[g_uiko_n], s, l);
      g_uiko_names[g_uiko_n][l] = 0;
      g_uiko_n++;
    }
    if (e >= limit || !*e) break;
    p = e + 1;
  }
  if (p < limit && *p && g_uiko_n >= UK_NAMES_MAX) EXVKR_LOG("UIKO index truncated at %d names", UK_NAMES_MAX);
  if (g_uiko_n > 1) qsort(g_uiko_names, (size_t)g_uiko_n, UK_NAME_MAX, uiko_name_cmp);
  free(t);
  g_uiko_state = 1;
  EXVKR_LOG("UIKO hook installed, images %d", g_uiko_n);
  pthread_mutex_unlock(&g_uiko_lock);
  return 1;
}

static int uiko_has(const char *name) {
  int hit = 0;
  if (!name) return 0;
  pthread_mutex_lock(&g_uiko_lock);
  if (g_uiko_n > 0)
    hit = bsearch(name, g_uiko_names, (size_t)g_uiko_n, UK_NAME_MAX, uiko_name_cmp) != NULL;
  pthread_mutex_unlock(&g_uiko_lock);
  return hit;
}

static void uiko_pending_add(int64_t size, const char *name) {
  pthread_mutex_lock(&g_uiko_lock);
  if (uiko_amb_has(size)) {
    for (int i = 0; i < g_pend_n; i++) {
      if (g_pend[i].size != size) continue;
      memmove(&g_pend[i], &g_pend[i + 1], (size_t)(g_pend_n - i - 1) * sizeof g_pend[0]);
      g_pend_n--;
      break;
    }
    pthread_mutex_unlock(&g_uiko_lock);
    EXVKR_LOG("UIKO ambiguous size %lld, skip %s", (long long)size, name);
    return;
  }
  for (int i = 0; i < g_pend_n; i++) {
    if (g_pend[i].size != size) continue;
    snprintf(g_pend[i].name, sizeof g_pend[i].name, "%s", name);
    pthread_mutex_unlock(&g_uiko_lock);
    return;
  }
  if (g_pend_n >= UK_PEND_MAX) {
    memmove(&g_pend[0], &g_pend[1], (UK_PEND_MAX - 1) * sizeof g_pend[0]);
    g_pend_n = UK_PEND_MAX - 1;
  }
  g_pend[g_pend_n].size = size;
  snprintf(g_pend[g_pend_n].name, sizeof g_pend[g_pend_n].name, "%s", name);
  g_pend_n++;
  pthread_mutex_unlock(&g_uiko_lock);
}

static int uiko_pending_take(int n, char *out, size_t cap) {
  int hit = 0;
  pthread_mutex_lock(&g_uiko_lock);
  for (int i = 0; i < g_pend_n; i++) {
    if (g_pend[i].size != n) continue;
    snprintf(out, cap, "%s", g_pend[i].name);
    memmove(&g_pend[i], &g_pend[i + 1], (size_t)(g_pend_n - i - 1) * sizeof g_pend[0]);
    g_pend_n--;
    hit = 1;
    break;
  }
  pthread_mutex_unlock(&g_uiko_lock);
  return hit;
}

static void uiko_pending_nonuiko(int64_t size) {
  pthread_mutex_lock(&g_uiko_lock);
  for (int i = 0; i < g_pend_n; i++) {
    if (g_pend[i].size != size) continue;
    memmove(&g_pend[i], &g_pend[i + 1], (size_t)(g_pend_n - i - 1) * sizeof g_pend[0]);
    g_pend_n--;
    break;
  }
  uiko_amb_add(size);
  pthread_mutex_unlock(&g_uiko_lock);
}

static void uiko_decode_done(int64_t size) {
  pthread_mutex_lock(&g_uiko_lock);
  uiko_amb_clear(size);
  pthread_mutex_unlock(&g_uiko_lock);
}

static int uiko_file_get(const char *name, const char **out_buf, size_t *out_len) {
  const char *dir;
  char path[512];
  char *buf;
  size_t len = 0;
  uiko_file *f;
  int found = 0;
  pthread_mutex_lock(&g_uiko_lock);
  for (int i = 0; i < g_ucache_n; i++) {
    if (strcmp(g_ucache[i].name, name) == 0) {
      *out_buf = g_ucache[i].buf;
      *out_len = g_ucache[i].len;
      found = 1;
      goto done;
    }
  }
  dir = exvkr_ui_ko_dir();
  if (!dir) goto done;
  snprintf(path, sizeof path, "%s%s", dir, name);
  buf = exvkr_read_file(path, &len);
  if (!buf) goto done;
  while (g_ucache_n > 0 && (g_ucache_n >= UK_CACHE_MAX_FILES || g_ucache_bytes + len > UK_CACHE_MAX_BYTES)) {
    free(g_ucache[0].buf);
    g_ucache_bytes -= g_ucache[0].len;
    if (g_ucache_n > 1) memmove(&g_ucache[0], &g_ucache[1], (size_t)(g_ucache_n - 1) * sizeof g_ucache[0]);
    g_ucache_n--;
  }
  if (g_ucache_n >= g_ucache_cap) {
    int nc = g_ucache_cap ? g_ucache_cap * 2 : 8;
    uiko_file *nd = (uiko_file *)realloc(g_ucache, (size_t)nc * sizeof *nd);
    if (!nd) { free(buf); goto done; }
    g_ucache = nd;
    g_ucache_cap = nc;
  }
  f = &g_ucache[g_ucache_n++];
  snprintf(f->name, sizeof f->name, "%s", name);
  f->buf = buf;
  f->len = len;
  g_ucache_bytes += len;
  *out_buf = buf;
  *out_len = len;
  found = 1;
done:
  pthread_mutex_unlock(&g_uiko_lock);
  return found;
}

void uiovr_uiko_reset(void) {
  extern void exvkr_offline_access_cache_clear(void);
  pthread_mutex_lock(&g_uiko_lock);
  /* uiko_file_get copies buf/len under the lock, so the metadata array cannot escape and is freed.
   * shortcut: payload buffers are deliberately leaked on the rare data-reinstall reset -- the prehook
   * passes buf to the original engine function in c->x[1] with no posthook, so freeing it here could
   * race a concurrent decode/render thread (UAF). One-time leak per data install is the safe tradeoff. */
  free(g_ucache);
  g_ucache = NULL;
  g_ucache_n = g_ucache_cap = 0;
  g_ucache_bytes = 0;
  g_uiko_n = 0;
  g_uiko_state = 0;
  g_pend_n = 0;
  g_amb_n = 0;
  pthread_mutex_unlock(&g_uiko_lock);
  exvkr_offline_access_cache_clear();
  EXVKR_LOG("UIKO reset on data install");
}

static void uiko_pick(const char *name, char *out, size_t cap) {
  const char *dir;
  char path[512];
  char val[8] = "1";
  char *t;
  size_t len = 0;
  snprintf(out, cap, "%s", name);
  if (strcmp(name, "homeBanner_02.png") != 0) return;
  dir = exvkr_exvius_dir();
  if (!dir) return;
  snprintf(path, sizeof path, "%sstate/world_icon.txt", dir);
  t = exvkr_read_file(path, &len);
  if (t) {
    char *s = t, *e = t + len;
    while (s < e && (*s == ' ' || *s == '\t' || *s == '\r' || *s == '\n')) s++;
    while (e > s && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r' || e[-1] == '\n')) e--;
    if (e > s && (size_t)(e - s) < sizeof val) {
      memcpy(val, s, (size_t)(e - s));
      val[e - s] = 0;
    }
    free(t);
  }
  {
    static const char *const worlds[] = {"1", "3", "4", "5", "6", "7"};
    int ok = 0;
    for (size_t i = 0; i < sizeof worlds / sizeof worlds[0]; i++)
      if (strcmp(val, worlds[i]) == 0) ok = 1;
    if (ok) {
      const char *ui = exvkr_ui_ko_dir();
      char cand[UK_NAME_MAX];
      snprintf(cand, sizeof cand, "homeBanner_02_w%s.png", val);
      snprintf(path, sizeof path, "%s%s", ui ? ui : "", cand);
      if (ui && exvkr_file_exists(path)) snprintf(out, cap, "%s", cand);
    }
  }
}

static char g_icon_buf[UK_ICON_MAX][UK_ICON_LEN];
static int g_icon_n;

static char *icon_buf(const char *np) {
  int slot;
  for (int i = 0; i < g_icon_n; i++)
    if (strcmp(g_icon_buf[i], np) == 0) return g_icon_buf[i];
  slot = g_icon_n < UK_ICON_MAX ? g_icon_n++ : 0;
  snprintf(g_icon_buf[slot], UK_ICON_LEN, "%s", np);
  return g_icon_buf[slot];
}

int exvkr_h_uiovr_binder_find(exvkr_ctx *c) {
  char path[UK_ICON_LEN];
  char found_base[UK_NAME_MAX] = "";
  const char *base = NULL;
  const void *info = (const void *)(uintptr_t)c->x[2];
  int uiko = 0;
  int have = safe_str((const char *)(uintptr_t)c->x[1], path, sizeof path);
  static unsigned redirected;

  if (have) {
    char *slash = strrchr(path, '/');
    const char *sub;
    int prefix;
    base = slash ? slash + 1 : path;
    sub = exvkr_icon_fallback(base);
    if (sub) {
      char np[UK_ICON_LEN];
      char *buf;
      int np_len;
      prefix = (int)(slash ? slash + 1 - path : 0);
      np_len = snprintf(np, sizeof np, "%.*s%s", prefix, path, sub);
      if (np_len > 0 && (size_t)np_len < sizeof np) {
        buf = icon_buf(np);
        c->x[1] = (uint64_t)(uintptr_t)buf;
        base = buf + prefix;
        if (exvkr_should_log(++redirected))
          EXVKR_LOG("ICON_REDIRECT %s -> %s n=%u", path, np, redirected);
      }
    }
    snprintf(found_base, sizeof found_base, "%s", base);
    uiovr_art_note_find(found_base);
    if (uiko_ready() && uiko_has(found_base)) uiko = 1;
  }

  exvkr_call_orig(c, uiovr_binder_find);

  if (have && info && (int32_t)c->x[0] == 0 && mem_ok((const char *)info + 32, 8)) {
    int64_t ext;
    memcpy(&ext, (const char *)info + 32, 8);
    if (ext > 0) {
      if (ext >= 4096 && found_base[0]) uiovr_art_note_found(ext, found_base);
      if (uiko) uiko_pending_add(ext, found_base);
      else uiko_pending_nonuiko(ext);
    }
  }
  return 1;
}

static int icon_redirect_path(const char *path, char *out, size_t cap) {
  const char *slash, *sub;
  int prefix, n;
  slash = strrchr(path, '/');
  sub = exvkr_icon_fallback(slash ? slash + 1 : path);
  if (!sub) return 0;
  prefix = (int)(slash ? slash + 1 - path : 0);
  n = snprintf(out, cap, "%.*s%s", prefix, path, sub);
  return n > 0 && (size_t)n < cap;
}

int exvkr_h_uiovr_icon_name(exvkr_ctx *c) {
  void *sret = (void *)(uintptr_t)c->x[8];
  char name[UK_ICON_LEN], np[UK_ICON_LEN];
  const char *p;
  size_t n = 0;
  static unsigned redirected;

  exvkr_call_orig(c, uiovr_icon_name);
  if (!mem_ok(sret, 24)) return 1;
  p = exvkr_str_data(sret, &n);
  if (!p || !n || n >= sizeof name) return 1;
  memcpy(name, p, n);
  name[n] = 0;
  if (!icon_redirect_path(name, np, sizeof np)) return 1;
  exvkr_str_assign(sret, np);
  if (exvkr_should_log(++redirected))
    EXVKR_LOG("ICON_NAME_REDIRECT %s -> %s n=%u", name, np, redirected);
  return 1;
}

int exvkr_h_uiovr_load_path(exvkr_ctx *c) {
  char path[UK_ICON_LEN], np[UK_ICON_LEN];
  const char *p = (const char *)(uintptr_t)c->x[4];
  static unsigned redirected;

  if (!p || !safe_str(p, path, sizeof path)) return 0;
  if (!icon_redirect_path(path, np, sizeof np)) return 0;
  c->x[4] = (uint64_t)(uintptr_t)icon_buf(np);
  if (exvkr_should_log(++redirected))
    EXVKR_LOG("LOAD_PATH_REDIRECT %s -> %s n=%u", path, np, redirected);
  return 0;
}

int exvkr_h_uiovr_image_data(exvkr_ctx *c) {
  int n = (int)(int32_t)c->x[2];
  static unsigned fed;

  if (n >= 4096) uiovr_art_decode(c, n);
  uiko_decode_done(n);
  if (!g_pend_n) return 0;
  {
    char name[UK_NAME_MAX], want[UK_NAME_MAX];
    const char *buf = NULL;
    size_t len = 0;
    if (!uiko_pending_take(n, name, sizeof name)) return 0;
    uiko_pick(name, want, sizeof want);
    if (!uiko_file_get(want, &buf, &len)) { EXVKR_LOG("UIKO missing %s", want); return 0; }
    c->x[1] = (uint64_t)(uintptr_t)buf;
    c->x[2] = (uint64_t)len;
    if (exvkr_should_log(++fed)) EXVKR_LOG("UIKO fed %u %s", fed, want);
  }
  return 0;
}
