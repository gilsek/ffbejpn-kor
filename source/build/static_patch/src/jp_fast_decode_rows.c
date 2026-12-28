/* W5 Android adapter for the shared Wave 7 row parser and frame cache.
 * JP 11.0.0 ResponseData::parse dispatches start/parseObject/finish via
 * 0x20/0x10/0x28. parseObject calls readParam at 0x18. */
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#ifndef EXVKR_HOST_TEST
#include <pthread.h>
#include "exvkr.h"
#include "exvkr_sites.h"
#endif

#define MST_MAX_COLS 128
#define MST_MAX_BYTES (64u * 1024u * 1024u)
#define MST_MAX_LINE 65536u
#define MST_FRAME_SLOTS 1024
#define MST_FRAME_LIMIT 384
_Static_assert(MST_FRAME_LIMIT == 384, "Android frame buffer contract");
#define MST_ANDROID_RESPONSE 0x15e68f0u
#define MST_DEFER (-1)

typedef struct {
    char key[MST_MAX_COLS][9];
    unsigned order[MST_MAX_COLS], cols, rows;
} MstSchema;
typedef struct {
    void *self;
    uintptr_t method, expected;
    void (*start)(void *);
    uint8_t (*field)(void *, int, int, const char *, const char *, bool);
    void (*finish)(void *);
} MstReply;
typedef struct {
    void *ctx;
    void (*make_string)(void *out, const char *, size_t);
    const char *(*sort)(void *ctx, void *out, void *input, size_t *len);
} MstOps;

/* Schema and unescaping rules from Android W5 jp_fast_decode_rows.c.
 * Schema is retained between records, scratch space is only one row. */
static const char *mst_spaces(const char *p, const char *end) {
  while (p < end && (*p == ' ' || *p == '\t')) p++;
  return p;
}

/* Accept plain strings and single-character JSON escapes. Unicode escapes,
 * nested values, duplicate columns and new schemas go through picojson. */
int mst_unpack(const char *p, size_t len, MstSchema *s, char *out) {
  if (!p || !s || !out || len > MST_MAX_LINE) return 0;
  unsigned before = s->rows;
  const char *end = p + len;

  while (p < end) {
    if (*p == '\n') { p++; continue; }
    if (end - p >= 2 && *p == '\r' && p[1] == '\n') { p += 2; continue; }
    p = mst_spaces(p, end);
    if (p == end || *p++ != '{') return 0;
    unsigned col = 0;
    for (;;) {
      p = mst_spaces(p, end);
      if (col >= MST_MAX_COLS || end - p < 10 || p[0] != '"' || p[9] != '"') return 0;
      if (!s->rows) {
        for (int i = 1; i <= 8; i++) {
          unsigned char c = (unsigned char)p[i];
          if (c < 0x20 || c >= 0x7f || c == '"' || c == '\\') return 0;
        }
        memcpy(s->key[col], p + 1, 8);
        s->key[col][8] = '\0';
        /* ResponseData::parseObject enumerates a std::map in byte order. */
        unsigned pos = col;
        while (pos) {
          int cmp = memcmp(s->key[col], s->key[s->order[pos - 1]], 8);
          if (!cmp) return 0;
          if (cmp > 0) break;
          s->order[pos] = s->order[pos - 1];
          pos--;
        }
        s->order[pos] = col;
      } else if (col >= s->cols || memcmp(p + 1, s->key[col], 8)) {
        return 0;
      }
      p = mst_spaces(p + 10, end);
      if (p == end || *p++ != ':') return 0;
      p = mst_spaces(p, end);
      if (p == end || *p++ != '"') return 0;
      /* Each output byte consumes at least one input byte, including NUL. */
      for (;;) {
        if (p == end) return 0;
        unsigned char c = (unsigned char)*p++;
        if (c == '"') break;
        if (c < 0x20) return 0;
        if (c == '\\') {
          if (p == end) return 0;
          c = (unsigned char)*p++;
          switch (c) {
            case '"': case '\\': case '/': break;
            case 'b': c = '\b'; break;
            case 'f': c = '\f'; break;
            case 'n': c = '\n'; break;
            case 'r': c = '\r'; break;
            case 't': c = '\t'; break;
            default: return 0;
          }
        }
        *out++ = (char)c;
      }
      *out++ = '\0';
      col++;
      p = mst_spaces(p, end);
      if (p == end) return 0;
      if (*p == '}') { p++; break; }
      if (*p++ != ',') return 0;
    }
    if (!s->rows) s->cols = col;
    if (col != s->cols) return 0;
    s->rows++;
    /* Some verified 267 records have several trailing CR bytes. They are
     * all JSON whitespace, but must never be accepted inside a value. */
    while (p < end && (*p == ' ' || *p == '\t' || *p == '\r')) ++p;
    if (p < end && *p++ != '\n') return 0;
  }
  return s->rows > before;
}


bool mst_eligible(const MstReply *r) {
    return r && r->self && r->method == r->expected &&
        r->expected == MST_ANDROID_RESPONSE &&
        r->start && r->field && r->finish;
}

int mst_emit_row(const MstReply *r, const MstSchema *s, const char *next) {
    const char *values[MST_MAX_COLS];
    for (unsigned i = 0; i < s->cols; ++i) {
        values[i] = next;
        next += strlen(next) + 1;
    }
    for (unsigned i = 0; i < s->cols; ++i) {
        unsigned j = s->order[i];
        if (!(r->field(r->self, 0, (int)i, s->key[j], values[j], i + 1 == s->cols) & 1))
            return 0;
    }
    return 1;
}

static void release_scratch(char **scratch) { free(*scratch); }

/* Pass zero is side-effect free. A callback failure is always terminal. */
int mst_read_rows(const MstReply *r, const char *data, size_t len) {
    if (!mst_eligible(r) || !data || !len || len > MST_MAX_BYTES) return MST_DEFER;
    char *scratch __attribute__((cleanup(release_scratch))) = malloc(len < MST_MAX_LINE ? len : MST_MAX_LINE);
    if (!scratch) return MST_DEFER;
    int rc = MST_DEFER;
    MstSchema schema = {0};
    for (int pass = 0; pass < 2; ++pass) {
        if (pass) {
            if (!schema.rows) goto done;
            rc = 0;
            r->start(r->self);
        }
        for (size_t at = 0; at < len;) {
            const char *p = data + at, *lf = memchr(p, '\n', len - at);
            size_t n = lf ? (size_t)(lf - p) : len - at;
            at += n + (lf != NULL);
            if (!n || (n == 1 && lf && *p == '\r')) continue;
            if (!mst_unpack(p, n, &schema, scratch)) goto done;
            if (pass && !mst_emit_row(r, &schema, scratch)) goto done;
        }
    }
    r->finish(r->self);
    rc = 1;
done:
    return rc;
}

typedef struct {
    unsigned short len, size;
    char key[MST_FRAME_LIMIT], value[MST_FRAME_LIMIT];
} Frame;

static _Thread_local Frame *slots;
static _Thread_local unsigned depth;
static _Thread_local bool in_callback, pending_end;

void mst_frames_begin(void) { ++depth; }
void mst_frames_end(void) {
    /* Scene teardown during the callback consumes the owner only after
     * the last use of the pinned slot. Repeated teardown is idempotent. */
    if (in_callback && depth == 2) { pending_end = true; return; }
    if (depth && --depth == 0) { free(slots); slots = NULL; }
}

void mst_frames_unpin(void) {
    if (!in_callback) return;
    --depth;
    in_callback = false;
    if (pending_end) {
        pending_end = false;
        mst_frames_end();
    }
}

static void unpin_callback(bool *active) {
    if (*active) mst_frames_unpin();
}

int mst_frames_sort(const MstOps *ops, void *out, void *input, const char *key, size_t n) {
    if (in_callback || depth != 1 || !key || !n || n > MST_FRAME_LIMIT || !out || !input ||
        !ops || !ops->sort || !ops->make_string) return 0;
    if (!slots && !(slots = calloc(MST_FRAME_SLOTS, sizeof *slots))) return 0;
    uint32_t h = 0;
    for (size_t i = 0; i < n; ++i) h = 31u * h + (unsigned char)key[i];
    Frame *s = slots + h % MST_FRAME_SLOTS;
    in_callback = true;
    ++depth;
    bool pinned __attribute__((cleanup(unpin_callback))) = true;
    if (s->len == n && !memcmp(s->key, key, n)) {
        ops->make_string(out, s->value, s->size);
        return 1;
    }
    /* The original sort may mutate its by-value argument. */
    char before[MST_FRAME_LIMIT];
    memcpy(before, key, n);
    size_t size = 0;
    const char *value = ops->sort(ops->ctx, out, input, &size);
    if (in_callback && slots && value && size <= MST_FRAME_LIMIT && !memchr(value, 0, size)) {
        memcpy(s->key, before, n);
        memcpy(s->value, value, size);
        s->size = (unsigned short)size;
        s->len = (unsigned short)n;
    }
    return 1;
}

#if !defined(EXVKR_HOST_TEST) || defined(EXVKR_TEST_ADAPTER)
static pthread_once_t rows_once = PTHREAD_ONCE_INIT;
static int rows_enabled;

static void init_rows(void) {
    const char *env = getenv("EXVKR_MST_ROWS");
    rows_enabled = !env || env[0] != '0';
}

static void end_rows(bool *active) {
    if (*active) mst_frames_end();
}

static bool is_mst_field(uintptr_t addr) {
    switch (addr) {
        case 0x1daf1b4: /* Ability */
        case 0x1db7410: /* Unit */
        case 0x1db146c: /* LimitBurst */
        case 0x1db5a34: /* UnitSeriesLvAcquire */
        case 0x1dc319c: /* AbilityExplain */
        case 0x1de0604: /* SumallyReward */
        case 0x1dbad8c: /* SeasonEventReward */
        case 0x1db09a0: /* Magic */
        case 0x1df0e6c: /* EquipItem */
            return true;
        default: return false;
    }
}

int exvkr_h_fd_mst_rows(exvkr_ctx *c) {
    void *self = (void *)c->x[0];
    if (!self || !c->x[1]) return 0;
    void **vt = *(void ***)self;
    uintptr_t base = exvkr_base();
    if (!vt || (uintptr_t)vt[2] != base + MST_ANDROID_RESPONSE ||
        !is_mst_field((uintptr_t)vt[3] - base)) return 0;
    if (pthread_once(&rows_once, init_rows) || !rows_enabled) return 0;
    size_t n = 0;
    const char *data = exvkr_str_data((void *)c->x[1], &n);
    if (!data || !n) return 0;
    MstReply reply = {self, (uintptr_t)vt[2] - base, MST_ANDROID_RESPONSE,
                      vt[4], vt[3], vt[5]};
    mst_frames_begin();
    bool active __attribute__((cleanup(end_rows))) = true;
    int rc = mst_read_rows(&reply, data, n);
    if (rc == MST_DEFER) return 0;
    c->x[0] = rc;
    return 1;
}

typedef struct {
    exvkr_ctx *c;
    bool called_orig;
} MstSortContext;

static const char *sort_original(void *ctx, void *out, void *input, size_t *len) {
    (void)input;
    MstSortContext *local = ctx;
    exvkr_call_orig(local->c, fd_mst_frames);
    local->called_orig = true;
    return exvkr_str_data(out, len);
}

static void make_frame(void *out, const char *data, size_t len) {
    if (!data || len > MST_FRAME_LIMIT) return;
    char buf[MST_FRAME_LIMIT + 1];
    memcpy(buf, data, len);
    buf[len] = 0;
    exvkr_str_init(out, buf);
}

int exvkr_h_fd_mst_frames(exvkr_ctx *c) {
    if (!depth || !c->x[0] || !c->x[8]) return 0;
    MstSortContext local = {c, false};
    const MstOps ops = {&local, make_frame, sort_original};
    size_t n = 0;
    void *input = (void *)c->x[0];
    const char *key = exvkr_str_data(input, &n);
    if (!key || !n) return 0;
    int rc = mst_frames_sort(&ops, (void *)c->x[8], input, key, n);
    return rc || local.called_orig;
}
#endif
