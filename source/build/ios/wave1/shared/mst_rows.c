#include "mst.h"
#include <stdlib.h>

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
        (r->expected == MST_IOS267_RESPONSE || r->expected == MST_ANDROID_RESPONSE) &&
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

/* Pass zero is side-effect free. A callback failure is always terminal. */
int mst_read_rows(const MstReply *r, const char *data, size_t len) {
    if (!mst_eligible(r) || !data || !len || len > MST_MAX_BYTES) return MST_DEFER;
    char *scratch = malloc(len < MST_MAX_LINE ? len : MST_MAX_LINE);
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
    free(scratch);
    return rc;
}
