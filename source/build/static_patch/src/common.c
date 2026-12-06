// Shared helpers for the static patch shim (functions declared under "common.c" in exvkr.h).
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#ifndef __APPLE__
#include <jni.h>
#endif
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_icon_fallback.h"
#ifdef __APPLE__
#include "exvkr_ios_syms.h"
#endif

// ---- libgame exports --------------------------------------------------------------------------------------
#ifndef __APPLE__
static void *g_libgame;
static int g_sym_dlopen_logged;
#endif
static unsigned g_sym_misses;
static int g_sym_miss_logged;

void *exvkr_sym(const char *mangled) {
  void *p = NULL;
  if (!mangled) return NULL;
#ifdef __APPLE__
  for (size_t i = 0; i < sizeof EXVKR_IOS_SYMS / sizeof EXVKR_IOS_SYMS[0]; i++) {
    if (strcmp(EXVKR_IOS_SYMS[i].name, mangled) == 0) {
      return (void *)(exvkr_base() + EXVKR_IOS_SYMS[i].off);
    }
  }
  p = dlsym(RTLD_DEFAULT, mangled);
#else
  if (!g_libgame) {
    g_libgame = dlopen("libgame.so", RTLD_NOW | RTLD_NOLOAD);
    if (!g_libgame) {
      if (!g_sym_dlopen_logged) {
        g_sym_dlopen_logged = 1;
        EXVKR_LOG("EXVKR_SYM dlopen(libgame.so) failed: %s", dlerror() ? dlerror() : "?");
      }
      return NULL;
    }
  }
  p = dlsym(g_libgame, mangled);
#endif
  if (!p) {
    if (!g_sym_miss_logged || exvkr_should_log(++g_sym_misses)) {
      g_sym_miss_logged = 1;
      EXVKR_LOG("EXVKR_SYM missing %s", mangled);
    }
  }
  return p;
}

// ---- paths ------------------------------------------------------------------------------------------------
#ifdef __APPLE__
int exvkr_is_dev(void) { return 0; }

static char g_ffbe_dir[512];
static char g_ui_ko_dir[512];
static char g_exvius_dir[512];
#else
#define EXVKR_FILES_DEV "/data/data/com.exvius.jpkorean.app/files/"

int exvkr_is_dev(void) {
  const char *files = exvkr_files_dir();
  return files && strcmp(files, EXVKR_FILES_DEV) == 0;
}

static char g_ffbe_dir[192];
static char g_ui_ko_dir[208];
static char g_exvius_dir[192];
#endif

static pthread_mutex_t g_dirs_mu = PTHREAD_MUTEX_INITIALIZER;
static int g_dirs_done;

static void ensure_dirs(void) {
  pthread_mutex_lock(&g_dirs_mu);
  if (!g_dirs_done) {
    const char *files = exvkr_files_dir();
    if (files && files[0]) {
      if (exvkr_is_dev()) {
        snprintf(g_ffbe_dir, sizeof g_ffbe_dir, "/data/local/tmp/ffbe/");
        snprintf(g_ui_ko_dir, sizeof g_ui_ko_dir, "/data/local/tmp/ffbe/ui_ko/");
      } else {
        snprintf(g_ffbe_dir, sizeof g_ffbe_dir, "%sffbe/", files);
        snprintf(g_ui_ko_dir, sizeof g_ui_ko_dir, "%sexvius/ui_ko/", files);
      }
      snprintf(g_exvius_dir, sizeof g_exvius_dir, "%sexvius/", files);
      g_dirs_done = 1;
    }
  }
  pthread_mutex_unlock(&g_dirs_mu);
}

const char *exvkr_ffbe_dir(void) {
  ensure_dirs();
  return g_ffbe_dir[0] ? g_ffbe_dir : NULL;
}

const char *exvkr_ui_ko_dir(void) {
  ensure_dirs();
  return g_ui_ko_dir[0] ? g_ui_ko_dir : NULL;
}

const char *exvkr_exvius_dir(void) {
  ensure_dirs();
  return g_exvius_dir[0] ? g_exvius_dir : NULL;
}

// ---- files ------------------------------------------------------------------------------------------------
char *exvkr_read_file(const char *path, size_t *len) {
  int fd;
  size_t cap = 4096, n = 0;
  char *buf;
  if (len) *len = 0;
  if (!path) return NULL;
  fd = open(path, O_RDONLY);
  if (fd < 0) return NULL;
  buf = (char *)malloc(cap);
  if (!buf) {
    close(fd);
    return NULL;
  }
  for (;;) {
    ssize_t r;
    if (n + 1 >= cap) {
      char *nb;
      size_t nc = cap * 2;
      nb = (char *)realloc(buf, nc);
      if (!nb) {
        free(buf);
        close(fd);
        return NULL;
      }
      buf = nb;
      cap = nc;
    }
    r = read(fd, buf + n, cap - n - 1);
    if (r < 0) {
      if (errno == EINTR) continue;
      free(buf);
      close(fd);
      return NULL;
    }
    if (r == 0) break;
    n += (size_t)r;
  }
  close(fd);
  buf[n] = 0;
  if (len) *len = n;
  return buf;
}

int exvkr_file_exists(const char *path) { return path && access(path, F_OK) == 0; }

// ---- libc++ std::string -----------------------------------------------------------------------------------
#ifdef __APPLE__
// Apple ARM64 libc++ (_LIBCPP_ABI_ALTERNATE_STRING_LAYOUT), 24 bytes:
//   short: (p[23] & 0x80) == 0, size = p[23], data at p+0 (inline, capacity 22)
//   long : (p[23] & 0x80) != 0, p+0 = data, p+8 = size, p+16 = cap | (1ULL << 63)
#define EXVKR_STR_ASSIGN_SYM \
  "_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKc"
#define EXVKR_STR_DTOR_SYM "_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEED1Ev"

typedef void *(*exvkr_str_assign_fn)(void *, const char *);
typedef void (*exvkr_str_dtor_fn)(void *);

static exvkr_str_assign_fn g_str_assign;
static exvkr_str_dtor_fn g_str_dtor;
static int g_str_logged;

static int load_libcxx(void) {
  if (g_str_assign) return 1;
  if (g_str_logged) return 0;
  g_str_assign = (exvkr_str_assign_fn)dlsym(RTLD_DEFAULT, EXVKR_STR_ASSIGN_SYM);
  g_str_dtor = (exvkr_str_dtor_fn)dlsym(RTLD_DEFAULT, EXVKR_STR_DTOR_SYM);
  if (!g_str_assign) {
    g_str_logged = 1;
    EXVKR_LOG("EXVKR_STR dlsym(assign) failed: %s", dlerror() ? dlerror() : "?");
    return 0;
  }
  return 1;
}

const char *exvkr_str_data(const void *s, size_t *len) {
  const unsigned char *p = (const unsigned char *)s;
  if ((uintptr_t)s < 0x10000u) {
    if (len) *len = 0;
    return NULL;
  }
  if ((p[23] & 0x80u) == 0) {
    size_t n = (size_t)p[23];
    if (len) *len = n;
    return (const char *)p;
  }
  {
    const char *d;
    size_t n;
    memcpy(&d, p, sizeof d);
    memcpy(&n, p + 8, sizeof n);
    if (len) *len = n;
    return d;
  }
}

void exvkr_str_assign(void *s, const char *v) {
  if (!s || !load_libcxx()) return;
  g_str_assign(s, v ? v : "");
}

void exvkr_str_init(void *s, const char *v) {
  size_t n;
  const char *cstr = v ? v : "";
  if (!s) return;
  memset(s, 0, 24);
  n = strlen(cstr);
  if (n <= 22) {
    if (n) memcpy(s, cstr, n);
    ((unsigned char *)s)[n] = 0;
    ((unsigned char *)s)[23] = (unsigned char)n;
  } else {
    exvkr_str_assign(s, cstr);
  }
}

void exvkr_str_destroy(void *s) {
  if (!s) return;
  if ((((const unsigned char *)s)[23] & 0x80u) != 0 && load_libcxx() && g_str_dtor) {
    g_str_dtor(s);
  }
  memset(s, 0, 24);
}
#else
// NDK libc++ (std::__ndk1), 24 bytes:
//   short: byte0 bit0 == 0, size = byte0>>1, data at +1 (inline, capacity 22)
//   long : word0 = cap|1, word1 = size, word2 = data pointer
// Writing goes through the game's own libc++_shared.so so allocation and destruction pair up.
#define EXVKR_STR_ASSIGN_SYM \
  "_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKc"
#define EXVKR_STR_DTOR_SYM "_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEED1Ev"

typedef void *(*exvkr_str_assign_fn)(void *, const char *);
typedef void (*exvkr_str_dtor_fn)(void *);

static void *g_libcxx;
static exvkr_str_assign_fn g_str_assign;
static exvkr_str_dtor_fn g_str_dtor;
static int g_str_logged;

static int load_libcxx(void) {
  if (g_str_assign) return 1;
  if (g_str_logged) return 0;
  g_libcxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
  if (!g_libcxx) {
    g_str_logged = 1;
    EXVKR_LOG("EXVKR_STR dlopen(libc++_shared.so) failed: %s", dlerror() ? dlerror() : "?");
    return 0;
  }
  g_str_assign = (exvkr_str_assign_fn)dlsym(g_libcxx, EXVKR_STR_ASSIGN_SYM);
  g_str_dtor = (exvkr_str_dtor_fn)dlsym(g_libcxx, EXVKR_STR_DTOR_SYM);
  if (!g_str_assign) {
    g_str_logged = 1;
    EXVKR_LOG("EXVKR_STR dlsym(assign) failed: %s", dlerror() ? dlerror() : "?");
    return 0;
  }
  return 1;
}

const char *exvkr_str_data(const void *s, size_t *len) {
  const unsigned char *p = (const unsigned char *)s;
  if ((uintptr_t)s < 0x10000u) {
    if (len) *len = 0;
    return NULL;
  }
  if ((p[0] & 1) == 0) {
    size_t n = (size_t)(p[0] >> 1);
    if (len) *len = n;
    return (const char *)(p + 1);
  }
  {
    size_t n;
    const char *d;
    memcpy(&n, p + 8, sizeof n);
    memcpy(&d, p + 16, sizeof d);
    if (len) *len = n;
    return d;
  }
}

void exvkr_str_assign(void *s, const char *v) {
  if (!s || !load_libcxx()) return;
  g_str_assign(s, v ? v : "");
}

void exvkr_str_init(void *s, const char *v) {
  if (!s) return;
  memset(s, 0, 24);  // a zeroed 24-byte block is a valid empty short string in libc++'s layout
  exvkr_str_assign(s, v);
}

void exvkr_str_destroy(void *s) {
  if (!s) return;
  if ((((const unsigned char *)s)[0] & 1u) != 0 && load_libcxx() && g_str_dtor) {
    g_str_dtor(s);
  }
  memset(s, 0, 24);
}
#endif

// ---- Bridge (Android JNI / iOS runtime) -------------------------------------------------------------------
#ifdef __APPLE__
char *exvkr_bridge(const char *method, const char *signature, int nargs, const char *const *args) {
  (void)signature;
  return exvkr_ios_bridge(method, nargs, args);
}
void exvkr_open_account_manager(void) {
  exvkr_ios_open_account_manager();
}
#else
typedef struct {
  JNIEnv *env;
  jclass classID;
  jmethodID methodID;
} exvkr_jni_method_info;

typedef unsigned char (*exvkr_get_static_fn)(exvkr_jni_method_info *, const char *, const char *, const char *);

#define EXVKR_JNIHELPER_GET_STATIC_SYM \
  "_ZN7cocos2d9JniHelper19getStaticMethodInfoERNS_14JniMethodInfo_EPKcS4_S4_"

static exvkr_get_static_fn g_get_static;
static int g_bridge_logged;

static char *dup_string(const char *s) {
  size_t n = strlen(s) + 1;
  char *d = (char *)malloc(n);
  if (d) memcpy(d, s, n);
  return d;
}

char *exvkr_bridge(const char *method, const char *signature, int nargs, const char *const *args) {
  exvkr_jni_method_info info;
  JNIEnv *env;
  jvalue *vals;
  jstring *refs;
  int nrefs = 0;
  char *out = NULL;
  jobject res;

  if (!method || !signature || nargs < 0 || (nargs > 0 && !args)) return NULL;
  if (!g_get_static) {
    g_get_static =
        (exvkr_get_static_fn)exvkr_sym(EXVKR_JNIHELPER_GET_STATIC_SYM);
    if (!g_get_static) return NULL;
  }
  memset(&info, 0, sizeof info);
  if (!g_get_static(&info, "com/exvius/local/LocalGameBridge", method, signature) || !info.env) {
    if (!g_bridge_logged) {
      g_bridge_logged = 1;
      EXVKR_LOG("EXVKR_BRIDGE unavailable %s%s", method, signature);
    }
    return NULL;
  }
  env = info.env;
  vals = (jvalue *)calloc((size_t)(nargs > 0 ? nargs : 1), sizeof *vals);
  refs = (jstring *)calloc((size_t)(nargs > 0 ? nargs : 1), sizeof *refs);
  if (!vals || !refs) goto cleanup;

  for (int i = 0; i < nargs; i++) {
    if (!args[i]) goto cleanup;
    refs[i] = (*env)->NewStringUTF(env, args[i]);
    if (!refs[i]) break;
    nrefs = i + 1;
    if ((*env)->ExceptionCheck(env)) break;
    vals[i].l = refs[i];
  }
  if ((*env)->ExceptionCheck(env)) {
    (*env)->ExceptionDescribe(env);
    (*env)->ExceptionClear(env);
    goto cleanup;
  }
  if (nrefs != nargs) goto cleanup;

  res = (*env)->CallStaticObjectMethodA(env, info.classID, info.methodID, vals);
  if ((*env)->ExceptionCheck(env)) {
    (*env)->ExceptionDescribe(env);
    (*env)->ExceptionClear(env);
    res = NULL;
  }
  if (res) {
    const char *chars = (*env)->GetStringUTFChars(env, (jstring)res, NULL);
    if (chars && !(*env)->ExceptionCheck(env)) {
      out = dup_string(chars);
      (*env)->ReleaseStringUTFChars(env, (jstring)res, chars);
    } else {
      if ((*env)->ExceptionCheck(env)) {
        (*env)->ExceptionDescribe(env);
        (*env)->ExceptionClear(env);
      }
      if (chars) (*env)->ReleaseStringUTFChars(env, (jstring)res, chars);
    }
    (*env)->DeleteLocalRef(env, res);
  }

cleanup:
  for (int i = 0; i < nrefs; i++) {
    if (refs[i]) (*env)->DeleteLocalRef(env, refs[i]);
  }
  if (info.classID && (*env)->GetObjectRefType(env, info.classID) == JNILocalRefType) {
    (*env)->DeleteLocalRef(env, info.classID);
  }
  free(vals);
  free(refs);
  return out;
}

void exvkr_open_account_manager(void) {
  exvkr_jni_method_info info;
  JNIEnv *env;
  if (!g_get_static) {
    g_get_static =
        (exvkr_get_static_fn)exvkr_sym(EXVKR_JNIHELPER_GET_STATIC_SYM);
    if (!g_get_static) return;
  }
  memset(&info, 0, sizeof info);
  if (!g_get_static(&info, "com/exvius/local/AccountManagerActivity", "open", "()V") || !info.env) {
    EXVKR_LOG("EXVKR_ACCOUNT_MANAGER unavailable");
    return;
  }
  env = info.env;
  (*env)->CallStaticVoidMethod(env, info.classID, info.methodID);
  if ((*env)->ExceptionCheck(env)) {
    (*env)->ExceptionDescribe(env);
    (*env)->ExceptionClear(env);
  }
  if (info.classID && (*env)->GetObjectRefType(env, info.classID) == JNILocalRefType) {
    (*env)->DeleteLocalRef(env, info.classID);
  }
}
#endif

// ---- shared state / tables --------------------------------------------------------------------------------
volatile int exvkr_in_gacha_subheader;

static int icon_cmp(const void *key, const void *elem) {
  const char *const *row = (const char *const *)elem;
  return strcmp((const char *)key, row[0]);
}

const char *exvkr_icon_fallback(const char *name) {
  const char *const *hit;
  if (!name) return NULL;
  hit = (const char *const *)bsearch(name, EXVKR_ICON_FALLBACK, EXVKR_ICON_FALLBACK_N,
                                     sizeof EXVKR_ICON_FALLBACK[0], icon_cmp);
  return hit ? hit[1] : NULL;
}

// ---- lockless local-load failure diagnostics (CRI/MST threads -> GL thread) --------------------------------
#define EXVKR_LOCAL_FAIL_TTL_SEC 30

static uint32_t g_missing_seq;
static char g_missing_asset[128];
static int64_t g_missing_ts;
static int g_mst_load_fail;
static int64_t g_mst_load_fail_ts;

static int64_t monotonic_sec(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 1;
  return (int64_t)ts.tv_sec + 1;
}

static int safe_asset_char(unsigned char ch) {
  return (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') ||
         ch == '_' || ch == '.' || ch == '/' || ch == '-' || ch == ':' || ch == '@';
}

void exvkr_note_missing_asset(const char *rel) {
  char clean[sizeof g_missing_asset];
  size_t n = 0;
  uint32_t seq;
  if (!rel || !rel[0]) return;
  for (const char *p = rel; *p && *p != '?' && *p != '#' && n + 1 < sizeof clean; p++) {
    unsigned char ch = (unsigned char)*p;
    if (safe_asset_char(ch)) clean[n++] = (char)ch;
  }
  clean[n] = '\0';
  if (n == 0) return;
  seq = __atomic_load_n(&g_missing_seq, __ATOMIC_RELAXED);
  if ((seq & 1u) != 0) return;
  if (!__atomic_compare_exchange_n(&g_missing_seq, &seq, seq + 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
    return;
  __atomic_thread_fence(__ATOMIC_RELEASE);
  memcpy(g_missing_asset, clean, n + 1);
  g_missing_ts = monotonic_sec();
  __atomic_store_n(&g_missing_seq, seq + 2u, __ATOMIC_RELEASE);
}

void exvkr_note_mst_load_fail(void) {
  __atomic_store_n(&g_mst_load_fail_ts, monotonic_sec(), __ATOMIC_RELEASE);
  __atomic_store_n(&g_mst_load_fail, 1, __ATOMIC_RELEASE);
}

void exvkr_snapshot_local_fail(char *out_missing, size_t cap, int *out_mst_fail, int consume) {
  int64_t now = monotonic_sec();
  uint32_t captured_seq = 0;
  int had_missing_ts = 0;

  if (out_mst_fail) *out_mst_fail = 0;
  if (out_missing && cap > 0) out_missing[0] = '\0';

  {
    int mst_val = consume ? __atomic_exchange_n(&g_mst_load_fail, 0, __ATOMIC_ACQ_REL)
                          : __atomic_load_n(&g_mst_load_fail, __ATOMIC_ACQUIRE);
    if (mst_val) {
      int64_t mst_ts = __atomic_load_n(&g_mst_load_fail_ts, __ATOMIC_ACQUIRE);
      if (mst_ts > 0 && now >= mst_ts && (now - mst_ts) <= EXVKR_LOCAL_FAIL_TTL_SEC) {
        if (out_mst_fail) *out_mst_fail = 1;
      }
    }
  }

  if (out_missing && cap > 0) {
    for (int tries = 0; tries < 4; tries++) {
      uint32_t s1 = __atomic_load_n(&g_missing_seq, __ATOMIC_ACQUIRE);
      if (s1 == 0) break;
      if ((s1 & 1u) != 0) continue;
      size_t copy_n = cap < sizeof g_missing_asset ? cap : sizeof g_missing_asset;
      int64_t ts;
      memcpy(out_missing, g_missing_asset, copy_n);
      out_missing[copy_n - 1] = '\0';
      ts = g_missing_ts;
      __atomic_thread_fence(__ATOMIC_ACQUIRE);
      uint32_t s2 = __atomic_load_n(&g_missing_seq, __ATOMIC_RELAXED);
      if (s1 == s2) {
        captured_seq = s1;
        had_missing_ts = (ts > 0);
        if (ts <= 0 || now < ts || (now - ts) > EXVKR_LOCAL_FAIL_TTL_SEC) {
          out_missing[0] = '\0';
        }
        break;
      }
      out_missing[0] = '\0';
    }
  }

  if (consume && (!out_missing || cap == 0 || had_missing_ts)) {
    uint32_t seq = captured_seq ? captured_seq : __atomic_load_n(&g_missing_seq, __ATOMIC_RELAXED);
    if (seq != 0 && (seq & 1u) == 0) {
      if (__atomic_compare_exchange_n(&g_missing_seq, &seq, seq + 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
        __atomic_thread_fence(__ATOMIC_RELEASE);
        g_missing_asset[0] = '\0';
        g_missing_ts = 0;
        __atomic_store_n(&g_missing_seq, seq + 2u, __ATOMIC_RELEASE);
      }
    }
  }
}
