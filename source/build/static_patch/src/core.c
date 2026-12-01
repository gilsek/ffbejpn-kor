// exvkr_dispatch: entry point the libgame cave calls (dlsym'd once on Android; constructor slot on iOS).
#ifdef __APPLE__
#include <mach-o/dyld.h>
#ifndef EXVKR_IOS_SLOT_FN_OFF
#define EXVKR_IOS_SLOT_FN_OFF 0x15f6a60
#endif
#else
#include <dlfcn.h>
#include <fcntl.h>
#include <unistd.h>
#endif
#include <pthread.h>
#include <stdio.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

extern const exvkr_handler exvkr_table[EXVKR_SITE_COUNT + 1];
__attribute__((visibility("default"))) int exvkr_dispatch(int id, exvkr_ctx *c);

static uintptr_t g_base;
#ifdef __APPLE__
static char g_files[512];
#else
static char g_files[160];
#endif
static pthread_once_t g_files_once = PTHREAD_ONCE_INIT;

uintptr_t exvkr_base(void) { return g_base; }

int exvkr_should_log(unsigned n) { return n <= 5 || (n & (n - 1)) == 0; }

static void init_files_dir(void) {
#ifdef __APPLE__
  const char *d = exvkr_ios_files_dir();
  if (d) snprintf(g_files, sizeof g_files, "%s", d);
#else
  char pkg[128] = {0};
  int fd = open("/proc/self/cmdline", O_RDONLY);
  if (fd >= 0) { ssize_t n = read(fd, pkg, sizeof pkg - 1); close(fd); if (n < 0) pkg[0] = 0; }
  char *colon = strchr(pkg, ':'); if (colon) *colon = 0;
  snprintf(g_files, sizeof g_files, "/data/data/%s/files/", pkg[0] ? pkg : "unknown");
#endif
}

const char *exvkr_files_dir(void) {
  pthread_once(&g_files_once, init_files_dir);
  return g_files;
}

#ifdef __APPLE__
__attribute__((constructor)) static void exvkr_ios_ctor(void) {
  g_base = (uintptr_t)_dyld_get_image_header(0);
  if (g_base) *(uintptr_t *)(g_base + EXVKR_IOS_SLOT_FN_OFF) = (uintptr_t)&exvkr_dispatch;
  jp_crash_dump_init();
  EXVKR_LOG("SHIM_READY_IOS base=%p sites=%d files=%s", (void *)g_base, EXVKR_SITE_COUNT, exvkr_files_dir());
}
#endif

__attribute__((visibility("default"))) int exvkr_dispatch(int id, exvkr_ctx *c) {
  if (!g_base) {  // the caller is the cave inside libgame.so
#ifdef __APPLE__
    g_base = (uintptr_t)_dyld_get_image_header(0);
#else
    Dl_info info;
    if (dladdr(__builtin_return_address(0), &info) && info.dli_fbase) g_base = (uintptr_t)info.dli_fbase;
#endif
    jp_crash_dump_init();
    EXVKR_LOG("SHIM_READY base=%p sites=%d files=%s", (void *)g_base, EXVKR_SITE_COUNT, exvkr_files_dir());
  }
  if (!g_base || id <= 0 || id > EXVKR_SITE_COUNT || !exvkr_table[id]) return 0;
  return exvkr_table[id](c);
}
