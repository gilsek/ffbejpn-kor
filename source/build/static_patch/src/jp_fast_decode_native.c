#include "jp_fast_decode_native.h"

#include <stdlib.h>
#include <string.h>

#ifndef _WIN32
#include <dlfcn.h>
#include <pthread.h>
static pthread_once_t g_fd_once = PTHREAD_ONCE_INIT;
static int g_fd_enabled = 1;

typedef int (*aes_set_key_fn)(const unsigned char *userKey, const int bits, void *key);
typedef void (*aes_cbc_enc_fn)(const unsigned char *in, unsigned char *out,
                               size_t length, const void *key,
                               unsigned char *ivec, const int enc);
static pthread_once_t g_ossl_once = PTHREAD_ONCE_INIT;
static aes_set_key_fn g_ossl_set_dec_key = NULL;
static aes_cbc_enc_fn g_ossl_cbc_encrypt = NULL;

static void fd_init_ossl(void) {
  void *h;
#ifdef RTLD_NOLOAD
  h = dlopen("libcrypto_python.so", RTLD_LAZY | RTLD_NOLOAD);
  if (!h) h = dlopen("libcrypto_python.so", RTLD_LAZY);
#else
  h = dlopen("libcrypto_python.so", RTLD_LAZY);
#endif
  if (!h) h = dlopen("libcrypto.so", RTLD_LAZY);
  if (!h) return;
  g_ossl_set_dec_key = (aes_set_key_fn)dlsym(h, "AES_set_decrypt_key");
  g_ossl_cbc_encrypt = (aes_cbc_enc_fn)dlsym(h, "AES_cbc_encrypt");
  if (!g_ossl_set_dec_key || !g_ossl_cbc_encrypt) {
    g_ossl_set_dec_key = NULL;
    g_ossl_cbc_encrypt = NULL;
  }
}

static void fd_init_enabled(void) {
  const char *env = getenv("EXVKR_NATIVE_DECODE");
  if (env && env[0] == '0' && env[1] == '\0') g_fd_enabled = 0;
}

int exvkr_fd_is_enabled(void) {
  pthread_once(&g_fd_once, fd_init_enabled);
  return g_fd_enabled;
}
#else
int exvkr_fd_is_enabled(void) {
  static int inited = 0;
  static int enabled = 1;
  if (!inited) {
    const char *env = getenv("EXVKR_NATIVE_DECODE");
    if (env && env[0] == '0' && env[1] == '\0') enabled = 0;
    inited = 1;
  }
  return enabled;
}
#endif

static const int8_t B64_LUT[256] = {
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,62,-1,-1,-1,63,
  52,53,54,55,56,57,58,59,60,61,-1,-1,-1,-2,-1,-1,
  -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,
  15,16,17,18,19,20,21,22,23,24,25,-1,-1,-1,-1,-1,
  -1,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,
  41,42,43,44,45,46,47,48,49,50,51,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,
  -1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1
};

int exvkr_fd_b64_decode(const char *src, size_t src_len,
                        uint8_t *out, size_t out_cap, size_t *out_len) {
  if (!src || !out || !out_len) return -1;
  uint32_t acc = 0;
  int bits = 0;
  size_t w = 0;
  for (size_t i = 0; i < src_len; i++) {
    int8_t v = B64_LUT[(uint8_t)src[i]];
    if (v == -1) continue;
    if (v == -2) break;
    acc = (acc << 6) | (uint32_t)v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      if (w >= out_cap) return -2;
      out[w++] = (uint8_t)((acc >> bits) & 0xffu);
    }
  }
  *out_len = w;
  return 0;
}

/* Standard AES-128 forward S-box (for key expansion) and inverse S-box. */
static const uint8_t AES_SBOX[256] = {
  0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
  0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
  0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
  0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
  0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
  0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
  0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
  0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
  0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
  0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
  0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
  0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
  0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
  0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
  0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
  0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
};

static const uint8_t AES_RSBOX[256] = {
  0x52,0x09,0x6a,0xd5,0x30,0x36,0xa5,0x38,0xbf,0x40,0xa3,0x9e,0x81,0xf3,0xd7,0xfb,
  0x7c,0xe3,0x39,0x82,0x9b,0x2f,0xff,0x87,0x34,0x8e,0x43,0x44,0xc4,0xde,0xe9,0xcb,
  0x54,0x7b,0x94,0x32,0xa6,0xc2,0x23,0x3d,0xee,0x4c,0x95,0x0b,0x42,0xfa,0xc3,0x4e,
  0x08,0x2e,0xa1,0x66,0x28,0xd9,0x24,0xb2,0x76,0x5b,0xa2,0x49,0x6d,0x8b,0xd1,0x25,
  0x72,0xf8,0xf6,0x64,0x86,0x68,0x98,0x16,0xd4,0xa4,0x5c,0xcc,0x5d,0x65,0xb6,0x92,
  0x6c,0x70,0x48,0x50,0xfd,0xed,0xb9,0xda,0x5e,0x15,0x46,0x57,0xa7,0x8d,0x9d,0x84,
  0x90,0xd8,0xab,0x00,0x8c,0xbc,0xd3,0x0a,0xf7,0xe4,0x58,0x05,0xb8,0xb3,0x45,0x06,
  0xd0,0x2c,0x1e,0x8f,0xca,0x3f,0x0f,0x02,0xc1,0xaf,0xbd,0x03,0x01,0x13,0x8a,0x6b,
  0x3a,0x91,0x11,0x41,0x4f,0x67,0xdc,0xea,0x97,0xf2,0xcf,0xce,0xf0,0xb4,0xe6,0x73,
  0x96,0xac,0x74,0x22,0xe7,0xad,0x35,0x85,0xe2,0xf9,0x37,0xe8,0x1c,0x75,0xdf,0x6e,
  0x47,0xf1,0x1a,0x71,0x1d,0x29,0xc5,0x89,0x6f,0xb7,0x62,0x0e,0xaa,0x18,0xbe,0x1b,
  0xfc,0x56,0x3e,0x4b,0xc6,0xd2,0x79,0x20,0x9a,0xdb,0xc0,0xfe,0x78,0xcd,0x5a,0xf4,
  0x1f,0xdd,0xa8,0x33,0x88,0x07,0xc7,0x31,0xb1,0x12,0x10,0x59,0x27,0x80,0xec,0x5f,
  0x60,0x51,0x7f,0xa9,0x19,0xb5,0x4a,0x0d,0x2d,0xe5,0x7a,0x9f,0x93,0xc9,0x9c,0xef,
  0xa0,0xe0,0x3b,0x4d,0xae,0x2a,0xf5,0xb0,0xc8,0xeb,0xbb,0x3c,0x83,0x53,0x99,0x61,
  0x17,0x2b,0x04,0x7e,0xba,0x77,0xd6,0x26,0xe1,0x69,0x14,0x63,0x55,0x21,0x0c,0x7d
};

static const uint8_t AES_RCON[11] = {
  0x8d,0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36
};

/* Lazy-initialized GF(2^8) multiplication tables to eliminate per-byte bit loops. */
static uint8_t g_mul9[256], g_mul11[256], g_mul13[256], g_mul14[256];
#ifndef _WIN32
static pthread_once_t g_gf_once = PTHREAD_ONCE_INIT;
#else
static int g_gf_inited = 0;
#endif

static uint8_t gf_xtime(uint8_t a) {
  return (uint8_t)((a << 1) ^ ((a & 0x80u) ? 0x1bu : 0u));
}

static void gf_init_tables(void) {
  for (int i = 0; i < 256; i++) {
    uint8_t a = (uint8_t)i;
    uint8_t a2 = gf_xtime(a);
    uint8_t a4 = gf_xtime(a2);
    uint8_t a8 = gf_xtime(a4);
    g_mul9[i]  = (uint8_t)(a8 ^ a);
    g_mul11[i] = (uint8_t)(a8 ^ a2 ^ a);
    g_mul13[i] = (uint8_t)(a8 ^ a4 ^ a);
    g_mul14[i] = (uint8_t)(a8 ^ a4 ^ a2);
  }
}

static void ensure_gf_tables(void) {
#ifndef _WIN32
  pthread_once(&g_gf_once, gf_init_tables);
#else
  if (!g_gf_inited) { gf_init_tables(); g_gf_inited = 1; }
#endif
}

static void aes128_key_expand(const uint8_t key[16], uint8_t rk[176]) {
  memcpy(rk, key, 16);
  for (int i = 4; i < 44; i++) {
    uint8_t t[4];
    memcpy(t, rk + (i - 1) * 4, 4);
    if (i % 4 == 0) {
      uint8_t tmp = t[0];
      t[0] = (uint8_t)(AES_SBOX[t[1]] ^ AES_RCON[i / 4]);
      t[1] = AES_SBOX[t[2]];
      t[2] = AES_SBOX[t[3]];
      t[3] = AES_SBOX[tmp];
    }
    for (int j = 0; j < 4; j++) rk[i * 4 + j] = (uint8_t)(rk[(i - 4) * 4 + j] ^ t[j]);
  }
}

static void add_round_key(uint8_t s[16], const uint8_t *rk) {
  for (int i = 0; i < 16; i++) s[i] ^= rk[i];
}

static void inv_shift_rows(uint8_t s[16]) {
  uint8_t t;
  t = s[13]; s[13] = s[9];  s[9]  = s[5];  s[5]  = s[1];  s[1]  = t;
  t = s[2];  s[2]  = s[10]; s[10] = t;
  t = s[6];  s[6]  = s[14]; s[14] = t;
  t = s[3];  s[3]  = s[7];  s[7]  = s[11]; s[11] = s[15]; s[15] = t;
}

static void inv_sub_bytes(uint8_t s[16]) {
  for (int i = 0; i < 16; i++) s[i] = AES_RSBOX[s[i]];
}

static void inv_mix_columns(uint8_t s[16]) {
  for (int c = 0; c < 4; c++) {
    uint8_t *col = s + c * 4;
    uint8_t a0 = col[0], a1 = col[1], a2 = col[2], a3 = col[3];
    col[0] = (uint8_t)(g_mul14[a0] ^ g_mul11[a1] ^ g_mul13[a2] ^ g_mul9[a3]);
    col[1] = (uint8_t)(g_mul9[a0]  ^ g_mul14[a1] ^ g_mul11[a2] ^ g_mul13[a3]);
    col[2] = (uint8_t)(g_mul13[a0] ^ g_mul9[a1]  ^ g_mul14[a2] ^ g_mul11[a3]);
    col[3] = (uint8_t)(g_mul11[a0] ^ g_mul13[a1] ^ g_mul9[a2]  ^ g_mul14[a3]);
  }
}

static void aes128_decrypt_block(const uint8_t rk[176], const uint8_t in[16], uint8_t out[16]) {
  uint8_t s[16];
  memcpy(s, in, 16);
  add_round_key(s, rk + 160);
  for (int r = 9; r >= 1; r--) {
    inv_shift_rows(s);
    inv_sub_bytes(s);
    add_round_key(s, rk + r * 16);
    inv_mix_columns(s);
  }
  inv_shift_rows(s);
  inv_sub_bytes(s);
  add_round_key(s, rk);
  memcpy(out, s, 16);
}

int exvkr_fd_aes128_cbc_decrypt(const uint8_t *in, size_t in_len,
                                const char *key, const char *iv,
                                uint8_t *out, size_t *out_len) {
  if (!in || !key || !iv || !out || !out_len) return -1;
  if (in_len == 0 || (in_len % 16u) != 0) return -2;

  uint8_t kbuf[16];
  uint8_t ivbuf[16];
  memset(kbuf, 0, sizeof kbuf);
  memset(ivbuf, 0, sizeof ivbuf);
  size_t klen = strlen(key);
  size_t ivlen = strlen(iv);
  if (klen > 16u) klen = 16u;
  if (ivlen > 16u) ivlen = 16u;
  memcpy(kbuf, key, klen);
  memcpy(ivbuf, iv, ivlen);

#ifndef _WIN32
  pthread_once(&g_ossl_once, fd_init_ossl);
  if (g_ossl_set_dec_key && g_ossl_cbc_encrypt) {
    static __thread uint8_t tl_ok[16];
    _Alignas(16) static __thread uint8_t tl_okey[512]; /* sizeof(AES_KEY) <= 244 */
    static __thread int tl_ohas = 0;
    if (!tl_ohas || memcmp(tl_ok, kbuf, 16) != 0) {
      if (g_ossl_set_dec_key(kbuf, 128, tl_okey) == 0) {
        memcpy(tl_ok, kbuf, 16);
        tl_ohas = 1;
      } else {
        tl_ohas = 0;
      }
    }
    if (tl_ohas) {
      uint8_t iv_tmp[16];
      memcpy(iv_tmp, ivbuf, 16);
      g_ossl_cbc_encrypt(in, out, in_len, tl_okey, iv_tmp, 0);
      goto unpad;
    }
  }
#endif

  ensure_gf_tables();

  /* Thread-local round-key cache: expand key only once per distinct 16B key. */
  static __thread uint8_t tl_key[16];
  static __thread uint8_t tl_rk[176];
  static __thread int tl_has_key = 0;
  if (!tl_has_key || memcmp(tl_key, kbuf, 16) != 0) {
    aes128_key_expand(kbuf, tl_rk);
    memcpy(tl_key, kbuf, 16);
    tl_has_key = 1;
  }

  uint8_t prev[16];
  memcpy(prev, ivbuf, 16);
  for (size_t off = 0; off < in_len; off += 16u) {
    uint8_t blk[16];
    aes128_decrypt_block(tl_rk, in + off, blk);
    for (int i = 0; i < 16; i++) out[off + i] = (uint8_t)(blk[i] ^ prev[i]);
    memcpy(prev, in + off, 16);
  }

#ifndef _WIN32
unpad:
  (void)0;
#endif
  /* Constant-time PKCS5/PKCS7 full-byte unpad verification. */
  size_t n = in_len;
  uint8_t p1 = out[n - 1];
  if (p1 == 0 || p1 > 16u || p1 > n) return -3;
  uint8_t bad = 0;
  for (uint8_t i = 0; i < 16u; i++) {
    uint8_t mask = (uint8_t)(i < p1 ? 0xffu : 0x00u);
    bad |= (uint8_t)((out[n - 1 - (size_t)(i < p1 ? i : 0)] ^ p1) & mask);
  }
  if (bad != 0) return -3;
  n -= p1;

  /* Safe double-pad strip matching FastDecode.java unpad(b, 16) for FFBE .dat lines
   * without clobbering single-padded JSON ending in '}' (0x7d). */
  if (n > 0) {
    uint8_t p2 = out[n - 1];
    if (p2 >= 1u && p2 <= 16u && (size_t)p2 <= n &&
        (size_t)p2 == (16u - ((n - (size_t)p2) % 16u))) {
      uint8_t bad2 = 0;
      for (uint8_t i = 0; i < p2; i++) bad2 |= (uint8_t)(out[n - 1 - i] ^ p2);
      if (bad2 == 0) n -= (size_t)p2;
    }
  }

  *out_len = n;
  return 0;
}

size_t exvkr_fd_fix_mission_line(char *buf, size_t len, size_t cap) {
  if (!buf || cap == 0) return 0;
  if (len >= cap) len = cap - 1;
  buf[len] = '\0';

  const char *prefix = "{\"qo3PECw6\":\"";
  if (strncmp(buf, prefix, strlen(prefix)) != 0) return len;

  if (strncmp(buf, "{\"qo3PECw6\":\"3291010", 20) == 0 &&
      strncmp(buf, "{\"qo3PECw6\":\"32910101\"", 22) != 0) {
    const char *old_s = "\"69fVGgcI\":\"0\"";
    char *hit = strstr(buf, old_s);
    while (hit) {
      hit[12] = '1';
      hit = strstr(hit + 14, old_s);
    }
  }

  if (strstr(buf, "\"9Pb24aSy\":\"2\"") &&
      !strstr(buf, "\"uv60hgDW\":\"650\"") &&
      !strstr(buf, "\"uv60hgDW\":\"3133\"")) {
    const char *marker = "\"1C7GDEv4\":\"";
    char *start = strstr(buf, marker);
    if (start) {
      char *val_start = start + strlen(marker);
      char *end = strchr(val_start, '"');
      if (end && end > val_start) {
        size_t vlen = (size_t)(end - val_start);
        const char *mid = "\",\"dIPkNn61\":\"";
        size_t mid_len = strlen(mid);
        if (strncmp(end, mid, mid_len) == 0 &&
            strncmp(end + mid_len, val_start, vlen) == 0 &&
            end[mid_len + vlen] == '"') {
          size_t tail_len = len - (size_t)(end - buf);
          memmove(val_start, end, tail_len + 1);
          len = (size_t)(val_start - buf) + tail_len;
        }
      }
    }
  }
  return len;
}

int exvkr_fd_decode_cstring(const char *b64_in, size_t b64_len,
                            const char *key, const char *iv,
                            char *out, size_t out_cap, size_t *out_len) {
  if (!b64_in || !key || !iv || !out || out_cap == 0 || !out_len) return -1;
  uint8_t *raw = (uint8_t *)malloc(b64_len + 16u);
  if (!raw) return -2;
  size_t raw_len = 0;
  int rc = exvkr_fd_b64_decode(b64_in, b64_len, raw, b64_len + 16u, &raw_len);
  if (rc != 0) { free(raw); return rc; }

  uint8_t *plain = (uint8_t *)malloc(raw_len + 16u);
  if (!plain) { free(raw); return -2; }
  size_t plain_len = 0;
  rc = exvkr_fd_aes128_cbc_decrypt(raw, raw_len, key, iv, plain, &plain_len);
  free(raw);
  if (rc != 0) { free(plain); return rc; }
  if (plain_len >= out_cap) { free(plain); return -3; }

  memcpy(out, plain, plain_len);
  free(plain);
  out[plain_len] = '\0';
  *out_len = exvkr_fd_fix_mission_line(out, plain_len, out_cap);
  return 0;
}

#ifndef EXVKR_HOST_TEST
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "exvkr.h"
#include "exvkr_sites.h"

static inline int64_t fd_stat_mtime_sec(const struct stat *st) {
#if defined(__APPLE__)
#if !defined(_POSIX_C_SOURCE) || defined(_DARWIN_C_SOURCE)
  return (int64_t)st->st_mtimespec.tv_sec;
#else
  return (int64_t)st->st_mtime;
#endif
#else
  return (int64_t)st->st_mtim.tv_sec;
#endif
}

static inline int64_t fd_stat_mtime_nsec(const struct stat *st) {
#if defined(__APPLE__)
#if !defined(_POSIX_C_SOURCE) || defined(_DARWIN_C_SOURCE)
  return (int64_t)st->st_mtimespec.tv_nsec;
#else
  return (int64_t)st->st_mtimensec;
#endif
#else
  return (int64_t)st->st_mtim.tv_nsec;
#endif
}

#define EXVKR_FD_JP_IV "dZMjkk8gFDzKHlsx"

static uint64_t fd_now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static int fd_java_hash_ascii(const char *s, size_t len, uint32_t *out) {
  uint32_t h = 0;
  for (size_t i = 0; i < len; i++) {
    unsigned char ch = (unsigned char)s[i];
    if (ch >= 0x80u) return -1;
    h = h * 31u + ch;
  }
  *out = h;
  return 0;
}

static pthread_mutex_t g_fp_mtx;
static pthread_once_t g_fp_mtx_once = PTHREAD_ONCE_INIT;
static pthread_mutex_t g_save_ud_mtx;
static pthread_once_t g_save_ud_mtx_once = PTHREAD_ONCE_INIT;
static pthread_once_t g_file_dec_once = PTHREAD_ONCE_INIT;
static int g_file_dec_enabled = 1;

static void fd_init_fp_mtx(void) {
  pthread_mutexattr_t attr;
  pthread_mutexattr_init(&attr);
  pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_RECURSIVE);
  pthread_mutex_init(&g_fp_mtx, &attr);
  pthread_mutexattr_destroy(&attr);
}

static void fd_init_save_ud_mtx(void) {
  pthread_mutexattr_t attr;
  pthread_mutexattr_init(&attr);
  pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_RECURSIVE);
  pthread_mutex_init(&g_save_ud_mtx, &attr);
  pthread_mutexattr_destroy(&attr);
}

static void fd_init_file_dec_enabled(void) {
  const char *env = getenv("EXVKR_NATIVE_FILE_DECODE");
  if (env && env[0] == '0' && env[1] == '\0') g_file_dec_enabled = 0;
}

static int fd_file_decode_enabled(void) {
  pthread_once(&g_file_dec_once, fd_init_file_dec_enabled);
  return g_file_dec_enabled;
}

int exvkr_h_fd_guard_fullpath(exvkr_ctx *c) {
  pthread_once(&g_fp_mtx_once, fd_init_fp_mtx);
  pthread_mutex_lock(&g_fp_mtx);
  exvkr_call_orig(c, fd_guard_fullpath);
  pthread_mutex_unlock(&g_fp_mtx);
  return 1;
}

/* JP 11.0.0: convert() and deleteLocalRefs() both use operator[] on
 * JniHelper::localRefs. Serialise just the unordered_map lookup/insertion
 * (including rehash). Each JNIEnv owns its own vector and map nodes stay
 * valid on rehash. Never hold this lock across a JNI call. */
int exvkr_h_fd_jni_refs(exvkr_ctx *c) {
  static pthread_mutex_t refs_lock = PTHREAD_MUTEX_INITIALIZER;
  pthread_mutex_lock(&refs_lock);
  exvkr_call_orig(c, fd_jni_refs);
  pthread_mutex_unlock(&refs_lock);
  return 1;
}

static __thread char *tl_strtok_save;
int exvkr_h_fd_strtok_tls(exvkr_ctx *c) {
  char *s = (char *)(uintptr_t)c->x[0];
  const char *delim = (const char *)(uintptr_t)c->x[1];
  char *res = strtok_r(s, delim, &tl_strtok_save);
  c->x[0] = (uint64_t)(uintptr_t)res;
  return 1;
}

/*
 * Hook for CommonUtils::decodeCStringForBase64WithNewCrypto(
 *   x0 = const char *b64_src,
 *   x1 = const char *key,
 *   x2 = std::__ndk1::string &out  (already initialized ref, verified via llvm-objdump @ 0x15a3cc0)
 * )
 * Falls back to original JNI path when EXVKR_NATIVE_DECODE=0 or on any error.
 */
int exvkr_h_fd_decode_cstring(exvkr_ctx *c) {
  static volatile unsigned g_hits;
  static volatile unsigned g_fallbacks;
  if (!exvkr_fd_is_enabled()) return 0;

  const char *b64 = (const char *)(uintptr_t)c->x[0];
  const char *key = (const char *)(uintptr_t)c->x[1];
  void *out_str = (void *)(uintptr_t)c->x[2];
  if (!b64 || !key || !out_str) return 0;

  size_t b64_len = strlen(b64);
  if (b64_len == 0) {
    exvkr_str_assign(out_str, "");
    c->x[0] = 1;
    return 1;
  }

  size_t out_cap = b64_len + 64u;
  char *out_buf = (char *)malloc(out_cap);
  if (!out_buf) {
    __atomic_add_fetch(&g_fallbacks, 1, __ATOMIC_RELAXED);
    return 0;
  }
  size_t out_len = 0;
  int rc = exvkr_fd_decode_cstring(b64, b64_len, key, EXVKR_FD_JP_IV, out_buf, out_cap, &out_len);
  if (rc != 0) {
    free(out_buf);
    unsigned fb = __atomic_add_fetch(&g_fallbacks, 1, __ATOMIC_RELAXED);
    if (fb <= 3 || (fb & 4095u) == 0) {
      EXVKR_LOG("EXVKR_NATIVE_DECODE cstr fallback=%u reason=%d", fb, rc);
    }
    return 0;
  }
  exvkr_str_assign(out_str, out_buf);
  free(out_buf);
  c->x[0] = 1;
  unsigned h = __atomic_add_fetch(&g_hits, 1, __ATOMIC_RELAXED);
  if (h <= 3 || (h & 4095u) == 0) {
    EXVKR_LOG("EXVKR_NATIVE_DECODE cstr hits=%u fallbacks=%u", h, g_fallbacks);
  }
  return 1;
}

static int fd_build_cache_dir(char *out, size_t cap) {
  const char *files = exvkr_files_dir();
  if (!files || !*files) return -1;
  size_t flen = strlen(files);
  while (flen > 0 && files[flen - 1] == '/') flen--;
  if (flen < 6 || files[flen - 6] != '/' || memcmp(files + flen - 5, "files", 5) != 0) return -1;
  size_t base_len = flen - 5;
  int n = snprintf(out, cap, "%.*scache/fastdecode_v1/", (int)base_len, files);
  return (n > 0 && (size_t)n < cap) ? 0 : -1;
}

static int fd_open_cache(const char *cdir, const char *base, uint32_t ph,
                         int64_t len, int64_t mtime, uint32_t kh) {
  char cpath[1024];
  int n = snprintf(cpath, sizeof cpath, "%s%s_%x_%lld_%lld_%x.txt",
                   cdir, base, ph, (long long)len, (long long)mtime, kh);
  if (n <= 0 || (size_t)n >= sizeof cpath) return -1;
  return open(cpath, O_RDONLY);
}

int exvkr_h_fd_decode_file(exvkr_ctx *c) {
  static volatile unsigned g_file_hits;
  static volatile unsigned g_file_fallbacks;
  static volatile uint64_t g_file_read_ns;
  static __thread uint64_t tl_prev_file_ns;
  static __thread char tl_prev_file_name[64];

  if (!fd_file_decode_enabled()) return 0;
  const char *path = (const char *)(uintptr_t)c->x[0];
  const char *key = (const char *)(uintptr_t)c->x[1];
  void *out_str = (void *)(uintptr_t)c->x[2];
  if (!path || !*path || !key || !out_str) return 0;

  const char *base = strrchr(path, '/');
  base = base ? base + 1 : path;
  uint64_t t_now = fd_now_ns();
  uint64_t prev_t = tl_prev_file_ns;
  tl_prev_file_ns = t_now;
  if (prev_t && t_now > prev_t) {
    double dt_ms = (double)(t_now - prev_t) / 1e6;
    if (dt_ms >= 150.0 && dt_ms < 10000.0) {
      EXVKR_LOG("EXVKR_MST_SLOW prev=%s dt_ms=%.1f", tl_prev_file_name[0] ? tl_prev_file_name : "-", dt_ms);
    }
  }
  snprintf(tl_prev_file_name, sizeof tl_prev_file_name, "%s", base);

  uint32_t ph = 0, kh = 0;
  size_t plen = strlen(path), klen = strlen(key);
  if (fd_java_hash_ascii(path, plen, &ph) != 0) return 0;
  if (fd_java_hash_ascii(key, klen, &kh) != 0) return 0;
  kh = kh * 31u + 0u; /* '\0' separator */
  for (size_t i = 0; i < sizeof(EXVKR_FD_JP_IV) - 1; i++)
    kh = kh * 31u + (unsigned char)EXVKR_FD_JP_IV[i];

  char cdir[512];
  if (fd_build_cache_dir(cdir, sizeof cdir) != 0) return 0;

  struct stat st;
  if (stat(path, &st) != 0 || st.st_size <= 0) return 0;

  int64_t mtime_ms = fd_stat_mtime_sec(&st) * 1000LL + (fd_stat_mtime_nsec(&st) / 1000000LL);
  int fd = fd_open_cache(cdir, base, ph, (int64_t)st.st_size, mtime_ms, kh);
  if (fd < 0 && errno == ENOENT && fd_stat_mtime_nsec(&st) >= 1000000L) {
    int64_t mtime_sec = fd_stat_mtime_sec(&st) * 1000LL;
    fd = fd_open_cache(cdir, base, ph, (int64_t)st.st_size, mtime_sec, kh);
  }
  if (fd < 0) {
    unsigned fb = __atomic_add_fetch(&g_file_fallbacks, 1, __ATOMIC_RELAXED);
    if (fb <= 3) EXVKR_LOG("EXVKR_NATIVE_DECODE file fallback=%u reason=%d name=%s", fb, errno, base);
    return 0;
  }

  struct stat cst;
  if (fstat(fd, &cst) != 0 || cst.st_size <= 0 || cst.st_size > 64 * 1024 * 1024) {
    close(fd);
    return 0;
  }
  size_t sz = (size_t)cst.st_size;
  char *buf = (char *)malloc(sz + 1u);
  if (!buf) {
    close(fd);
    return 0;
  }
  size_t off = 0;
  while (off < sz) {
    ssize_t r = read(fd, buf + off, sz - off);
    if (r < 0) {
      if (errno == EINTR) continue;
      free(buf);
      close(fd);
      return 0;
    }
    if (r == 0) break;
    off += (size_t)r;
  }
  close(fd);
  if (off != sz) {
    free(buf);
    return 0;
  }
  if (memchr(buf, 0, sz) != NULL) { free(buf); return 0; }
  buf[sz] = '\0';
  exvkr_str_assign(out_str, buf);
  free(buf);

  uint64_t dt = fd_now_ns() - t_now;
  uint64_t tot_ns = __atomic_add_fetch(&g_file_read_ns, dt, __ATOMIC_RELAXED);
  unsigned hits = __atomic_add_fetch(&g_file_hits, 1, __ATOMIC_RELAXED);
  if (hits == 1 || (hits % 30u) == 0 || hits == 120u) {
    EXVKR_LOG("EXVKR_NATIVE_DECODE file hits=%u fallbacks=%u read_ms=%.1f",
              hits, __atomic_load_n(&g_file_fallbacks, __ATOMIC_RELAXED), (double)tot_ns / 1e6);
  }
  c->x[0] = 1;
  return 1;
}

int exvkr_h_fd_prof_save_ud(exvkr_ctx *c) {
  static volatile unsigned g_save_ud_calls;
  static volatile uint64_t g_save_ud_ns;
  uint64_t t0 = fd_now_ns();
  pthread_once(&g_save_ud_mtx_once, fd_init_save_ud_mtx);
  pthread_mutex_lock(&g_save_ud_mtx);
  exvkr_call_orig(c, fd_prof_save_ud);
  pthread_mutex_unlock(&g_save_ud_mtx);
  uint64_t dt = fd_now_ns() - t0;
  uint64_t tot = __atomic_add_fetch(&g_save_ud_ns, dt, __ATOMIC_RELAXED);
  unsigned n = __atomic_add_fetch(&g_save_ud_calls, 1, __ATOMIC_RELAXED);
  double last_ms = (double)dt / 1e6;
  if (n == 1 || (n % 30u) == 0 || last_ms >= 10.0) {
    EXVKR_LOG("EXVKR_SAVE_UD calls=%u total_ms=%.1f last_ms=%.1f",
              n, (double)tot / 1e6, last_ms);
  }
  return 1;
}
#endif
