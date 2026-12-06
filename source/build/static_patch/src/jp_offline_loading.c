// Hooks moved from build/frida/jp_offline.js (loading / sound path): HCA-MX rate, Builtin.acb encode type,
// CRI installer local-file rewrite + dstPath dedup.
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifdef __APPLE__
#include <sys/clonefile.h>
#include <sys/stat.h>
#endif

#include "exvkr.h"
#include "exvkr_sites.h"

// ---- HCA-MX mixer / voice pool at 48000 Hz (jp_offline.js:66-104) --------------------------------------
// The APK's own ACBs are 44100 Hz HCA-MX, but every release-data HCA-MX waveform is 48000 Hz and HCA-MX
// cannot resample (the cue ends at once = no BGM / missing summon+button SE). Only 44100 values are rewritten.
#define HCAMX_RATE     48000
#define HCAMX_RATE_OLD 44100

static void hcamx_rate(const char *tag, uint64_t cfg, const int *offs, int n) {
  int i;
  char buf[96];
  size_t used = 0;
  if (!cfg) return;
  buf[0] = 0;
  for (i = 0; i < n; i++) {
    int32_t *p = (int32_t *)((char *)(uintptr_t)cfg + offs[i]);
    if (*p == HCAMX_RATE_OLD) *p = HCAMX_RATE;
    if (used < sizeof buf)
      used += (size_t)snprintf(buf + used, sizeof buf - used, "%s%d", i ? "," : "", *p);
  }
  EXVKR_LOG("HCAMX_RATE %s -> %s", tag, buf);
}

int exvkr_h_offline_hcamx_setconfig(exvkr_ctx *c) {
  static const int offs[] = {16, 24};
  hcamx_rate("SetConfigForWorkSizeCalculation", c->x[0], offs, 2);
  return 0;
}

int exvkr_h_offline_hcamx_calc(exvkr_ctx *c) {
  static const int offs[] = {16, 24};
  hcamx_rate("CalculateWorkSize", c->x[0], offs, 2);
  return 0;
}

int exvkr_h_offline_hcamx_init(exvkr_ctx *c) {
  static const int offs[] = {16, 24};
  hcamx_rate("Initialize", c->x[0], offs, 2);
  return 0;
}

int exvkr_h_offline_hcamx_poolcalc(exvkr_ctx *c) {
  static const int offs[] = {12};
  hcamx_rate("CalculateWorkSizeForHcaMxVoicePool", c->x[0], offs, 1);
  return 0;
}

int exvkr_h_offline_hcamx_poolalloc(exvkr_ctx *c) {
  static const int offs[] = {12};
  hcamx_rate("AllocateHcaMxVoicePool", c->x[0], offs, 1);
  return 0;
}

// ---- Builtin.acb: HCA-MX waveforms -> HCA (jp_offline.js:88-103) --------------------------------------
// assets/android/se/Builtin.acb (80032 B: OK/NO, logo-screen game start, download end) is 44100 Hz HCA-MX
// and fails on the 48000 mixer (status 4, CRI error 44100/48000). Its three HCA-MX waveforms are plain HCA,
// so mark EncodeType 6 -> 2 and they play through the HCA voice pool (max 44100). CRI keeps using the data
// pointer, so hand it a patched copy (80 KB once per launch).
#define BUILTIN_SIZE 80032
static const int builtin_encode_at[] = {1969, 1983, 1990};  // 1976 is already HCA (2)

static void *builtin_copies[8];
static int builtin_n;

int exvkr_h_offline_builtin_acb(exvkr_ctx *c) {
  const unsigned char *src = (const unsigned char *)(uintptr_t)c->x[0];
  unsigned char *copy;
  int i;
  if (!src || (int32_t)c->x[1] != BUILTIN_SIZE) return 0;
  for (i = 0; i < 3; i++) {
    if (src[builtin_encode_at[i]] != 6 || src[1976] != 2) {
      EXVKR_LOG("BUILTIN_ACB layout differs, left as is");
      return 0;
    }
  }
  copy = (unsigned char *)malloc(BUILTIN_SIZE);
  if (!copy) return 0;
  memcpy(copy, src, BUILTIN_SIZE);
  for (i = 0; i < 3; i++) copy[builtin_encode_at[i]] = 2;
  if (builtin_n < (int)(sizeof builtin_copies / sizeof builtin_copies[0]))
    builtin_copies[builtin_n++] = copy;  // kept alive for the process
  c->x[0] = (uint64_t)(uintptr_t)copy;
  EXVKR_LOG("BUILTIN_ACB HCA-MX -> HCA");
  return 0;
}

// ---- CRI installer: local release files + dstPath dedup (jp_offline.js:20-38, 109-133) ----------------
// srcPath is rewritten in place to the release file on this device (mst/ keeps its folder, everything else
// is flat/). A Korean override (mst_ko/, flat_ko/) wins. In place only: the same check the Frida script made.
static int g_localized;
static uint32_t g_missing_hash[128];
static int g_missing_n;

static uint32_t fnv1a(const char *s) {
  uint32_t h = 2166136261u;
  while (*s) { h ^= (unsigned char)*s++; h *= 16777619u; }
  return h;
}

static int missing_first(const char *rel) {
  uint32_t h = fnv1a(rel);
  int i, n = __atomic_load_n(&g_missing_n, __ATOMIC_RELAXED);
  for (i = 0; i < n; i++) if (g_missing_hash[i] == h) return 0;
  n = __atomic_fetch_add(&g_missing_n, 1, __ATOMIC_RELAXED);
  if (n < (int)(sizeof g_missing_hash / sizeof g_missing_hash[0])) g_missing_hash[n] = h;
  return 1;
}

#ifndef __APPLE__
// std::string in place, like the Frida setStd: libc++ layout long = [0]=cap|1, [8]=size, [16]=data;
// short = [0]=size<<1, data at +1, capacity 22. The length limit is the old size for the long form (the
// Frida script's check; the local paths were built to fit) and 22 for the short form.
static int set_std_inplace(void *sp, const char *str) {
  size_t len = strlen(str);
  unsigned char *p = (unsigned char *)sp;
  if (!sp) return 0;
  if (p[0] & 1) {
    uint64_t old_size;
    void *d;
    memcpy(&old_size, p + 8, sizeof old_size);
    memcpy(&d, p + 16, sizeof d);
    if (!d || len > old_size) return 0;
    memcpy(d, str, len);
    ((char *)d)[len] = 0;
    memcpy(p + 8, &len, sizeof len);
    return 1;
  }
  if (len > 22) return 0;
  memcpy(p + 1, str, len);
  p[1 + len] = 0;
  p[0] = (unsigned char)(len << 1);
  return 1;
}
#endif

#ifdef __APPLE__
static void ensure_parent_dir(const char *filepath) {
  char buf[768];
  char *p;
  size_t n = strlen(filepath);
  if (n == 0 || n >= sizeof buf) return;
  memcpy(buf, filepath, n + 1);
  for (p = buf + 1; *p; p++) {
    if (*p == '/') {
      *p = 0;
      mkdir(buf, 0755);
      *p = '/';
    }
  }
}

static void copy_file_fallback(const char *src, const char *dst) {
  char tmp[800];
  char *buf;
  int in_fd, out_fd;
  ssize_t nr;
  int ok = 1;
  buf = (char *)malloc(65536);
  if (!buf) return;
  snprintf(tmp, sizeof tmp, "%s.tmp", dst);
  in_fd = open(src, O_RDONLY);
  if (in_fd < 0) { free(buf); return; }
  out_fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
  if (out_fd < 0) { close(in_fd); free(buf); return; }
  while ((nr = read(in_fd, buf, 65536)) > 0) {
    ssize_t off = 0;
    while (off < nr) {
      ssize_t nw = write(out_fd, buf + off, (size_t)(nr - off));
      if (nw <= 0) { ok = 0; break; }
      off += nw;
    }
    if (!ok) break;
  }
  if (nr < 0) ok = 0;
  close(in_fd);
  close(out_fd);
  free(buf);
  if (!ok || rename(tmp, dst) != 0) unlink(tmp);
}
#endif

// ^https?://[^/]+/lapis/resource/([^?]*)  ->  <ffbe>/mst_ko/ or flat_ko/, else <ffbe>/<rel> or flat/<name>
static void localize(void *sp) {
  const char *s, *host_end, *rel, *name, *dir, *prefix;
  size_t len, rel_len;
  char rel_buf[512], path[768], ko[768];
  int is_mst, is_ko = 0;
  const char *q;
  uint32_t n;

  s = exvkr_str_data(sp, &len);
  if (!s || len < 8) return;
  if (len >= 8 && memcmp(s, "https://", 8) == 0) host_end = s + 8;
  else if (len >= 7 && memcmp(s, "http://", 7) == 0) host_end = s + 7;
  else return;
  q = host_end;
  while (q < s + len && *q != '/') q++;
  if (q == host_end) return;                                   // empty host
  if ((size_t)(s + len - q) < 16 || memcmp(q, "/lapis/resource/", 16) != 0) return;
  rel = q + 16;
  q = rel;
  while (q < s + len && *q != '?') q++;
  rel_len = (size_t)(q - rel);
  if (rel_len == 0 || rel_len >= sizeof rel_buf) return;
  memcpy(rel_buf, rel, rel_len);
  rel_buf[rel_len] = 0;

  name = strrchr(rel_buf, '/');
  name = name ? name + 1 : rel_buf;
  is_mst = memcmp(rel_buf, "mst/", 4) == 0;
  dir = exvkr_ffbe_dir();
  if (!dir) return;

  prefix = is_mst ? "mst_ko/" : "flat_ko/";
  snprintf(ko, sizeof ko, "%s%s%s", dir, prefix, name);
  if (access(ko, 0) == 0) {
    snprintf(path, sizeof path, "%s", ko);
    is_ko = 1;
  } else if (is_mst) {
    snprintf(path, sizeof path, "%s%s", dir, rel_buf);
  } else {
    snprintf(path, sizeof path, "%sflat/%s", dir, name);
  }

#ifdef __APPLE__
  if (!is_ko && access(path, 0) != 0) {
    const char *files_dir = exvkr_files_dir();
    if (files_dir) {
      char flat_root[768];
      snprintf(flat_root, sizeof flat_root, "%s%s", files_dir, name);
      if (access(flat_root, 0) == 0) {
        ensure_parent_dir(path);
        if (clonefile(flat_root, path, 0) != 0 && link(flat_root, path) != 0) {
          copy_file_fallback(flat_root, path);
        }
      }
    }
  }
  if (!is_ko && access(path, 0) != 0) {
    exvkr_ios_fetch_resource(rel_buf, path);
  }
  if (!is_ko && access(path, 0) != 0) {
    exvkr_note_missing_asset(rel_buf);
    if (missing_first(rel_buf)) EXVKR_LOG("LOCAL_MISSING %s", rel_buf);
    return;  // fall back to ExvURLProtocol when local pack isn't available
  }
  exvkr_str_assign(sp, path);
#else
  if (!is_ko && access(path, 0) != 0) {
    const char *files_dir = exvkr_files_dir();   // data pack unpacks the raw resources as files/<name>
    if (files_dir) {
      char flat_root[768];
      snprintf(flat_root, sizeof flat_root, "%s%s", files_dir, name);
      if (access(flat_root, 0) == 0) {
        snprintf(path, sizeof path, "%s", flat_root);
        if (missing_first(rel_buf)) EXVKR_LOG("LOCAL_FILES_ROOT %s", rel_buf);
      }
    }
  }
  if (!is_ko && access(path, 0) != 0) {
    exvkr_note_missing_asset(rel_buf);
    if (missing_first(rel_buf)) EXVKR_LOG("LOCAL_MISSING %s", rel_buf);
  }
  if (!set_std_inplace(sp, path)) {
    EXVKR_LOG("LOCAL_FILE_TOO_LONG %s", rel_buf);
    return;
  }
#endif
  n = __atomic_add_fetch(&g_localized, 1, __ATOMIC_RELAXED);
  if (n <= 5 || (n & (n - 1)) == 0) EXVKR_LOG("LOCAL_FILE count=%u %s", n, path);
}

// dstPath already queued in this batch? (vectors at self+0x28 / self+0x40, stride 0x58, dstPath at elem+8)
static int vec_has_dst(const void *self, uint64_t vec_off, const char *dst, size_t dlen) {
  const char *cur, *end;
  memcpy(&cur, (const char *)self + vec_off, sizeof cur);
  memcpy(&end, (const char *)self + vec_off + 8, sizeof end);
  while (cur && (uintptr_t)cur < (uintptr_t)end) {
    size_t len = 0;
    const char *s = exvkr_str_data(cur + 8, &len);
    if (s && len == dlen && memcmp(s, dst, dlen) == 0) return 1;
    cur += 0x58;
  }
  return 0;
}

// Replaces the installer's addLoadFile: rewriting the src string in place and letting the original run.
// A duplicate dstPath in the same batch is skipped; Worker 1 would otherwise delete dstPath while Worker 0
// is copying to it (CRIFSINSTALLER_STATUS_ERROR 3 -> "로컬 게임 데이터를 불러올 수 없습니다").
int exvkr_h_offline_add_load_file(exvkr_ctx *c) {
  const void *self = (const void *)(uintptr_t)c->x[0];
  void *src_p = (void *)(uintptr_t)c->x[2];
  size_t dlen = 0;
  const char *dst = exvkr_str_data((const void *)(uintptr_t)c->x[1], &dlen);
  if (self && dst && dlen) {
    if (vec_has_dst(self, 0x28, dst, dlen) || vec_has_dst(self, 0x40, dst, dlen)) {
      EXVKR_LOG("LOCAL_DUP_SKIP %s", dst);
      return 1;  // skip the original call
    }
  }
  localize(src_p);
  // The Android files/<name> fallback can make src the very file the installer is asked to write (dst):
  // the installer deletes dstPath before copying, which would destroy the only copy. It is already in place.
  if (dst && dlen) {
    size_t slen = 0;
    const char *src = exvkr_str_data(src_p, &slen);
    if (src && slen == dlen && memcmp(src, dst, dlen) == 0) {
      EXVKR_LOG("LOCAL_SAME_SKIP %s", dst);
      return 1;  // skip the original call
    }
  }
  return 0;  // original addLoadFile with the rewritten src string
}

// A separator-only failure list crashes parseList (strtok -> NULL).
int exvkr_h_offline_add_load_failed(exvkr_ctx *c) {
  c->x[0] = 0;
  return 1;
}
