// Minimal JSON reader for the static patch shim (no external libraries).
// Arrays/objects keep insertion order; keys are looked up with a linear scan.
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"

#define JSON_MAX_DEPTH 64

struct exvkr_json {
  int type;
  double num;      // EXVKR_JNUM value, 0/1 for EXVKR_JBOOL
  char *str;       // EXVKR_JSTR text (malloc'd, NUL-terminated)
  int len;
  int cap;
  exvkr_json **items;
  char **keys;     // objects only
};

static exvkr_json *node_new(int type) {
  exvkr_json *n = (exvkr_json *)calloc(1, sizeof *n);
  if (n) n->type = type;
  return n;
}

void exvkr_json_free(exvkr_json *j) {
  if (!j) return;
  for (int i = 0; i < j->len; i++) {
    if (j->items) exvkr_json_free(j->items[i]);
    if (j->keys) free(j->keys[i]);
  }
  free(j->items);
  free(j->keys);
  free(j->str);
  free(j);
}

typedef struct {
  const char *p;
  int depth;
} jparser;

static void skip_ws(jparser *ps) {
  while (*ps->p == ' ' || *ps->p == '\t' || *ps->p == '\n' || *ps->p == '\r') ps->p++;
}

static int str_grow(char **out, size_t *cap, size_t need) {
  if (need <= *cap) return 1;
  size_t nc = *cap * 2;
  if (nc < need) nc = need;
  char *nb = (char *)realloc(*out, nc);
  if (!nb) return 0;
  *out = nb;
  *cap = nc;
  return 1;
}

static int utf8_encode(char *o, unsigned cp) {
  if (cp < 0x80) {
    o[0] = (char)cp;
    return 1;
  }
  if (cp < 0x800) {
    o[0] = (char)(0xC0 | (cp >> 6));
    o[1] = (char)(0x80 | (cp & 0x3F));
    return 2;
  }
  if (cp < 0x10000) {
    o[0] = (char)(0xE0 | (cp >> 12));
    o[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
    o[2] = (char)(0x80 | (cp & 0x3F));
    return 3;
  }
  o[0] = (char)(0xF0 | (cp >> 18));
  o[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
  o[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
  o[3] = (char)(0x80 | (cp & 0x3F));
  return 4;
}

static int hexval(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static int hex4(const char **pp, unsigned *out) {
  const char *p = *pp;
  unsigned v = 0;
  for (int i = 0; i < 4; i++) {
    int h = hexval(p[i]);
    if (h < 0) return 0;
    v = (v << 4) | (unsigned)h;
  }
  *out = v;
  *pp = p + 4;
  return 1;
}

// "..." -> malloc'd UTF-8; NULL on syntax error.
static char *parse_string(jparser *ps) {
  const char *p = ps->p;
  if (*p != '"') return NULL;
  p++;
  size_t cap = 32, n = 0;
  char *out = (char *)malloc(cap);
  if (!out) return NULL;
  for (;;) {
    unsigned char c = (unsigned char)*p;
    if (!c) goto fail;
    if (c == '"') {
      p++;
      break;
    }
    if (c < 0x20) goto fail;
    if (c == '\\') {
      p++;
      switch (*p) {
        case '"': c = '"'; p++; break;
        case '\\': c = '\\'; p++; break;
        case '/': c = '/'; p++; break;
        case 'b': c = '\b'; p++; break;
        case 'f': c = '\f'; p++; break;
        case 'n': c = '\n'; p++; break;
        case 'r': c = '\r'; p++; break;
        case 't': c = '\t'; p++; break;
        case 'u': {
          unsigned hi;
          p++;
          if (!hex4(&p, &hi)) goto fail;
          if (hi >= 0xDC00 && hi <= 0xDFFF) goto fail;  // stray low surrogate
          if (hi >= 0xD800 && hi <= 0xDBFF) {           // high surrogate: need its pair
            unsigned lo;
            if (p[0] != '\\' || p[1] != 'u') goto fail;
            p += 2;
            if (!hex4(&p, &lo)) goto fail;
            if (lo < 0xDC00 || lo > 0xDFFF) goto fail;
            hi = 0x10000u + ((hi - 0xD800u) << 10) + (lo - 0xDC00u);
          }
          if (hi == 0) goto fail;  // we return C strings; embedded NUL is not representable
          if (!str_grow(&out, &cap, n + 4)) goto fail;
          n += (size_t)utf8_encode(out + n, hi);
          continue;
        }
        default: goto fail;
      }
    } else {
      p++;
    }
    if (!str_grow(&out, &cap, n + 1)) goto fail;
    out[n++] = (char)c;
  }
  if (!str_grow(&out, &cap, n + 1)) goto fail;
  out[n] = 0;
  ps->p = p;
  return out;
fail:
  free(out);
  return NULL;
}

// Validates the JSON number grammar; returns the end pointer or NULL.
static const char *num_end(const char *p) {
  if (*p == '-') p++;
  if (*p == '0') {
    p++;
  } else if (*p >= '1' && *p <= '9') {
    do p++; while (*p >= '0' && *p <= '9');
  } else {
    return NULL;
  }
  if (*p == '.') {
    p++;
    if (!(*p >= '0' && *p <= '9')) return NULL;
    do p++; while (*p >= '0' && *p <= '9');
  }
  if (*p == 'e' || *p == 'E') {
    p++;
    if (*p == '+' || *p == '-') p++;
    if (!(*p >= '0' && *p <= '9')) return NULL;
    do p++; while (*p >= '0' && *p <= '9');
  }
  return p;
}

static double parse_json_double(const char *p, const char *end) {
  int neg = 0;
  double val = 0.0;
  if (p < end && *p == '-') {
    neg = 1;
    p++;
  }
  while (p < end && *p >= '0' && *p <= '9') {
    val = val * 10.0 + (double)(*p - '0');
    p++;
  }
  if (p < end && *p == '.') {
    double place = 0.1;
    p++;
    while (p < end && *p >= '0' && *p <= '9') {
      val += (double)(*p - '0') * place;
      place *= 0.1;
      p++;
    }
  }
  if (p < end && (*p == 'e' || *p == 'E')) {
    int eneg = 0;
    int exp = 0;
    p++;
    if (p < end && (*p == '+' || *p == '-')) {
      eneg = (*p == '-');
      p++;
    }
    while (p < end && *p >= '0' && *p <= '9') {
      if (exp < 1000) exp = exp * 10 + (*p - '0');
      p++;
    }
    if (exp > 400) exp = 400;
    double base = eneg ? 0.1 : 10.0;
    while (exp > 0) {
      if (exp & 1) val *= base;
      exp >>= 1;
      if (exp > 0) base *= base;
    }
  }
  return neg ? -val : val;
}

static exvkr_json *parse_value(jparser *ps);

static int append_item(exvkr_json *n, char *key, exvkr_json *v) {
  if (n->len == n->cap) {
    int nc = n->cap ? n->cap * 2 : 4;
    exvkr_json **ni = (exvkr_json **)realloc(n->items, (size_t)nc * sizeof *ni);
    if (!ni) return 0;
    n->items = ni;
    if (n->type == EXVKR_JOBJ) {
      char **nk = (char **)realloc(n->keys, (size_t)nc * sizeof *nk);
      if (!nk) return 0;
      n->keys = nk;
    }
    n->cap = nc;
  }
  n->items[n->len] = v;
  if (n->keys) n->keys[n->len] = key;
  n->len++;
  return 1;
}

static exvkr_json *parse_object(jparser *ps) {
  exvkr_json *n = node_new(EXVKR_JOBJ);
  if (!n) return NULL;
  ps->p++;
  skip_ws(ps);
  if (*ps->p == '}') {
    ps->p++;
    return n;
  }
  for (;;) {
    char *key;
    exvkr_json *v;
    skip_ws(ps);
    key = parse_string(ps);
    if (!key) goto fail;
    skip_ws(ps);
    if (*ps->p != ':') {
      free(key);
      goto fail;
    }
    ps->p++;
    v = parse_value(ps);
    if (!v) {
      free(key);
      goto fail;
    }
    if (!append_item(n, key, v)) {
      free(key);
      exvkr_json_free(v);
      goto fail;
    }
    skip_ws(ps);
    if (*ps->p == ',') {
      ps->p++;
      continue;
    }
    if (*ps->p == '}') {
      ps->p++;
      return n;
    }
    goto fail;
  }
fail:
  exvkr_json_free(n);
  return NULL;
}

static exvkr_json *parse_array(jparser *ps) {
  exvkr_json *n = node_new(EXVKR_JARR);
  if (!n) return NULL;
  ps->p++;
  skip_ws(ps);
  if (*ps->p == ']') {
    ps->p++;
    return n;
  }
  for (;;) {
    exvkr_json *v = parse_value(ps);
    if (!v) goto fail;
    if (!append_item(n, NULL, v)) {
      exvkr_json_free(v);
      goto fail;
    }
    skip_ws(ps);
    if (*ps->p == ',') {
      ps->p++;
      continue;
    }
    if (*ps->p == ']') {
      ps->p++;
      return n;
    }
    goto fail;
  }
fail:
  exvkr_json_free(n);
  return NULL;
}

static exvkr_json *parse_value(jparser *ps) {
  skip_ws(ps);
  switch (*ps->p) {
    case '{':
      if (ps->depth >= JSON_MAX_DEPTH) return NULL;
      ps->depth++;
      {
        exvkr_json *n = parse_object(ps);
        ps->depth--;
        return n;
      }
    case '[':
      if (ps->depth >= JSON_MAX_DEPTH) return NULL;
      ps->depth++;
      {
        exvkr_json *n = parse_array(ps);
        ps->depth--;
        return n;
      }
    case '"': {
      char *s = parse_string(ps);
      if (!s) return NULL;
      {
        exvkr_json *n = node_new(EXVKR_JSTR);
        if (!n) {
          free(s);
          return NULL;
        }
        n->str = s;
        return n;
      }
    }
    case 't':
      if (strncmp(ps->p, "true", 4) == 0) {
        exvkr_json *n = node_new(EXVKR_JBOOL);
        if (!n) return NULL;
        n->num = 1;
        ps->p += 4;
        return n;
      }
      return NULL;
    case 'f':
      if (strncmp(ps->p, "false", 5) == 0) {
        exvkr_json *n = node_new(EXVKR_JBOOL);
        if (!n) return NULL;
        n->num = 0;
        ps->p += 5;
        return n;
      }
      return NULL;
    case 'n':
      if (strncmp(ps->p, "null", 4) == 0) {
        ps->p += 4;
        return node_new(EXVKR_JNULL);
      }
      return NULL;
    default: {
      const char *e;
      double d;
      exvkr_json *n;
      if (*ps->p != '-' && !(*ps->p >= '0' && *ps->p <= '9')) return NULL;
      e = num_end(ps->p);
      if (!e) return NULL;
      n = node_new(EXVKR_JNUM);
      if (!n) return NULL;
      d = parse_json_double(ps->p, e);
      n->num = d;
      ps->p = e;
      return n;
    }
  }
}

exvkr_json *exvkr_json_parse(const char *text) {
  jparser ps;
  exvkr_json *n;
  if (!text) return NULL;
  ps.p = text;
  ps.depth = 0;
  n = parse_value(&ps);
  if (!n) return NULL;
  skip_ws(&ps);
  if (*ps.p) {
    exvkr_json_free(n);
    return NULL;
  }
  return n;
}

int exvkr_json_type(const exvkr_json *j) { return j ? j->type : -1; }

const exvkr_json *exvkr_json_get(const exvkr_json *j, const char *key) {
  if (!j || j->type != EXVKR_JOBJ || !key || !j->keys) return NULL;
  for (int i = 0; i < j->len; i++) {
    if (j->keys[i] && strcmp(j->keys[i], key) == 0) return j->items[i];
  }
  return NULL;
}

const exvkr_json *exvkr_json_at(const exvkr_json *j, int i) {
  if (!j || (j->type != EXVKR_JARR && j->type != EXVKR_JOBJ) || !j->items) return NULL;
  if (i < 0 || i >= j->len) return NULL;
  return j->items[i];
}

const char *exvkr_json_key_at(const exvkr_json *obj, int i) {
  if (!obj || obj->type != EXVKR_JOBJ || !obj->keys) return NULL;
  if (i < 0 || i >= obj->len) return NULL;
  return obj->keys[i];
}

int exvkr_json_len(const exvkr_json *j) {
  if (!j || (j->type != EXVKR_JARR && j->type != EXVKR_JOBJ)) return 0;
  return j->len;
}

double exvkr_json_num(const exvkr_json *j, double dflt) {
  if (!j) return dflt;
  if (j->type == EXVKR_JNUM) return j->num;
  if (j->type == EXVKR_JBOOL) return j->num != 0 ? 1.0 : 0.0;
  return dflt;
}

const char *exvkr_json_str(const exvkr_json *j, const char *dflt) {
  if (!j || j->type != EXVKR_JSTR || !j->str) return dflt;
  return j->str;
}
