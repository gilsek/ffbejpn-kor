#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_cow_carve.h"

#ifdef __ANDROID__
#include <android/log.h>
#define CARVE_LOG(...) __android_log_print(ANDROID_LOG_INFO, "EXVKR_COW", __VA_ARGS__)
#else
#define CARVE_LOG(...) EXVKR_LOG(__VA_ARGS__)
#endif

#if EXVKR_COW_CARVE && defined(__aarch64__)
__asm__(".section .rodata.exvkr_cow_blob,\"a\",%progbits\n"
        ".balign 16\n"
        ".hidden exvkr_cow_blob\n"
        ".globl exvkr_cow_blob\n"
        "exvkr_cow_blob:\n"
        ".incbin \"" EXVKR_COW_BLOB_PATH "\"\n"
        ".previous\n");
extern const unsigned char exvkr_cow_blob[];

static uintptr_t g_base;
static int g_state;

#ifdef EXVKR_COW_JP_FONT_GOT
static const char *g_font_paths[EXVKR_COW_JP_FONT_COUNT + 1];

static int cow_page_prot(uintptr_t addr) {
  char buf[4096 + 128];
  size_t len = 0;
  int fd = open("/proc/self/maps", O_RDONLY | O_CLOEXEC), prot = -1;
  if (fd < 0) return -1;
  for (;;) {
    const char *p = buf;
    const char *nl;
    ssize_t n = read(fd, buf + len, sizeof buf - 1 - len);
    if (n < 0) break;
    len += (size_t)n;
    buf[len] = '\0';
    while ((nl = strchr(p, '\n')) != NULL) {
      unsigned long a = 0, b = 0;
      char perms[8] = {0};
      if (sscanf(p, "%lx-%lx %7s", &a, &b, perms) == 3 && addr >= (uintptr_t)a && addr < (uintptr_t)b) {
        int pr = 0;
        if (perms[0] == 'r') pr |= PROT_READ;
        if (perms[1] == 'w') pr |= PROT_WRITE;
        if (perms[2] == 'x') pr |= PROT_EXEC;
        prot = pr ? pr : PROT_READ;
        break;
      }
      p = nl + 1;
    }
    if (prot >= 0) break;
    len -= (size_t)(p - buf);
    memmove(buf, p, len);
    if (n == 0) break;
  }
  close(fd);
  return prot;
}

static int cow_font_path_add(void) {
  const char **jp = (const char **)EXVKR_PTR(EXVKR_COW_JP_FONT_TABLE);
  void **got = (void **)EXVKR_PTR(EXVKR_COW_JP_FONT_GOT);
  size_t pg = (size_t)sysconf(_SC_PAGESIZE);
  uintptr_t page = (uintptr_t)got & ~(uintptr_t)(pg - 1);
  void *old_tbl = *got;
  int old_prot = cow_page_prot(page);
  memcpy(g_font_paths, jp, EXVKR_COW_JP_FONT_COUNT * sizeof g_font_paths[0]);
  g_font_paths[EXVKR_COW_JP_FONT_COUNT] = "font/total_score_bonus";
  if (mprotect((void *)page, pg, PROT_READ | PROT_WRITE)) {
    CARVE_LOG("carve: font table: mprotect rw failed");
    return -1;
  }
  *got = (void *)g_font_paths;
  if (mprotect((void *)page, pg, old_prot > 0 ? old_prot : PROT_READ)) {
    *got = old_tbl;
    if (mprotect((void *)page, pg, old_prot > 0 ? old_prot : PROT_READ))
      CARVE_LOG("carve: font table: page stays rw after rollback");
    CARVE_LOG("carve: font table: restore prot 0x%x failed -> GOT rolled back", old_prot);
    return -1;
  }
  CARVE_LOG("carve: JP font table +1 entry: id 0x%x = font/total_score_bonus (prot 0x%x %s)", EXVKR_COW_JP_FONT_COUNT,
            old_prot, old_prot > 0 ? "from maps" : "-> PROT_READ fallback");
  return 0;
}
#endif

static int cow_group_bind_cpk(const char *group, int flag) {
  void *loader = exvkr_cow_bind_res();
  exvkr_cow_group_bind(group);
  CARVE_LOG("carve: groupBindCpk(%s, %d) -> tfa_cow.cpk loader=%p + JP groupBindCpkAsync", group ? group : "(null)",
            flag, loader);
  return 1;
}

static void *cow_cxx_sym(const char *n);
int exvkr_cow_dvr_enter(void *self);
#include "jp_cow_md.inc"

#include "jp_cow_text.inc"

static uint8_t g_get_text_buf[24] __attribute__((aligned(8)));
static int g_get_text_inited;
static const void *(*g_jp_get_text)(void *, const void *);

static const void *cow_get_text(void *self, const void *key_str) {
  const char *key = key_str ? exvkr_str_data(key_str, NULL) : NULL;
  const char *text = NULL;
  if (key) {
    for (size_t i = 0; i < sizeof COW_TEXTS / sizeof COW_TEXTS[0]; i++)
      if (!strcmp(COW_TEXTS[i].key, key)) {
        text = COW_TEXTS[i].ko[0] ? COW_TEXTS[i].ko : COW_TEXTS[i].en;
        break;
      }
  }
  if (text) {
    char fixed[96];
    if (key && !strcmp(key, "TFA_MAX_LEVEL")) {
      const char *pct = strstr(text, "%d");
      if (pct) {
        static const char rep[] = "<param=num>";
        size_t pre = (size_t)(pct - text), rep_len = sizeof rep - 1, post_len = strlen(pct + 2);
        if (pre + rep_len + post_len < sizeof fixed) {
          memcpy(fixed, text, pre);
          memcpy(fixed + pre, rep, rep_len);
          memcpy(fixed + pre + rep_len, pct + 2, post_len + 1);
          text = fixed;
        }
      }
    }
    if (!g_get_text_inited) {
      exvkr_str_init(g_get_text_buf, text);
      g_get_text_inited = 1;
    } else {
      exvkr_str_assign(g_get_text_buf, text);
    }
    return g_get_text_buf;
  }
  if (!g_jp_get_text)
    g_jp_get_text = (const void *(*)(void *, const void *))exvkr_sym(
        "_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE");
  if (g_jp_get_text) return g_jp_get_text(self, key_str);
  if (!g_get_text_inited) {
    exvkr_str_init(g_get_text_buf, "");
    g_get_text_inited = 1;
  }
  return g_get_text_buf;
}

static const struct {
  const char *name;
  void *fn;
} COW_OVERRIDES[] = {
    {"group_bind_cpk", (void *)cow_group_bind_cpk},
    {"md_initialize", (void *)cow_md_initialize},
    {"md_show_tutorial", (void *)cow_md_show_tutorial},
    {"md_update_rfm_params", (void *)cow_md_update_rfm_params},
    {"md_change_next_scene", (void *)cow_md_change_next_scene},
    {"md_confirm_pressed", (void *)cow_md_confirm_pressed},
    {"gambit_set_layout", (void *)cow_gambit_set_layout},
    {"gambit_refresh_ui", (void *)cow_gambit_refresh_ui},
    {"gambit_create_desc_label", (void *)cow_gambit_create_desc_label},
    {"gambit_compile", (void *)cow_gambit_compile},
    {"gambit_max_points", (void *)cow_gambit_max_points},
    {"todo_scene_ctor", (void *)cow_todo_scene_ctor},
    {"todo_popup_ctor", (void *)cow_todo_popup_ctor},
    {"noop", (void *)cow_noop},
    {"lc_get_object_b", (void *)cow_lc_get_object_b},
    {"mst_text_empty", (void *)cow_mst_text},
    {"game_get_text", (void *)cow_get_text},
    {"cow_level_to_tier", (void *)cow_level_to_tier},
};

static void *cow_override(const char *n) {
  for (size_t i = 0; i < sizeof COW_OVERRIDES / sizeof COW_OVERRIDES[0]; i++)
    if (!strcmp(COW_OVERRIDES[i].name, n)) return COW_OVERRIDES[i].fn;
  return NULL;
}

static void *cow_cxx_sym(const char *n) {
  void *p = dlsym(RTLD_DEFAULT, n);
  if (!p) {
    void *cxx = dlopen("libc++_shared.so", RTLD_NOW | RTLD_NOLOAD);
    if (cxx) p = dlsym(cxx, n);
  }
  return p;
}

static void *cow_jp_va(const char *n) {
  uint32_t va = (uint32_t)strtoul(n + 3, NULL, 16);
  for (int i = 0; i < EXVKR_COW_NJP_ANCHORS; i++)
    if (EXVKR_COW_JP_ANCHORS[i].va == va)
      return memcmp(EXVKR_PTR(va), EXVKR_COW_JP_ANCHORS[i].w, EXVKR_COW_JP_ANCHOR) ? NULL : EXVKR_PTR(va);
  return NULL;
}

static int cow_load(void) {
  size_t pg = (size_t)sysconf(_SC_PAGESIZE);
  uint8_t *res = mmap(NULL, EXVKR_COW_SPAN, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  uintptr_t *sym;
  int missing = 0, fatal = 0;

  if (res == MAP_FAILED) {
    CARVE_LOG("carve: reserve 0x%x failed", EXVKR_COW_SPAN);
    return -1;
  }
  g_base = (uintptr_t)res;
  for (int i = 0; i < EXVKR_COW_NCHUNKS; i++) {
    const exvkr_cow_chunk *c = &EXVKR_COW_CHUNKS[i];
    uintptr_t a = (g_base + c->va) & ~(pg - 1), b = (g_base + c->va + c->len + pg - 1) & ~(pg - 1);
    if (mprotect((void *)a, b - a, PROT_READ | PROT_WRITE)) {
      CARVE_LOG("carve: mprotect rw chunk %d failed", i);
      return -1;
    }
    if (c->blob >= 0) memcpy((void *)(g_base + c->va), exvkr_cow_blob + c->blob, c->len);
  }

  sym = mmap(NULL, sizeof(uintptr_t) * EXVKR_COW_NNAMES, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (sym == MAP_FAILED) return -1;
  for (int i = 0; i < EXVKR_COW_NNAMES; i++) {
    const exvkr_cow_name *n = &EXVKR_COW_NAMES[i];
    void *p = n->kind == 0   ? exvkr_sym(n->name)
              : n->kind == 3 ? cow_override(n->name)
              : n->kind == 4 ? cow_jp_va(n->name)
                             : cow_cxx_sym(n->name);
    if (!p && n->kind == 2 && n->fallback) p = (void *)(g_base + (uintptr_t)n->fallback);
    if (!p && missing++ < 20) CARVE_LOG("carve: unresolved %s (kind %d)", n->name, (int)n->kind);
    if (!p && n->kind >= 3) fatal = 1;
    sym[i] = (uintptr_t)p;
  }
  if (fatal) {
    CARVE_LOG("carve: stand-in unresolved -> not loading");
    munmap(sym, sizeof(uintptr_t) * EXVKR_COW_NNAMES);
    return -1;
  }
  for (int i = 0; i < EXVKR_COW_NFIXES; i++) {
    const exvkr_cow_fix *f = &EXVKR_COW_FIXES[i];
    uintptr_t v = f->name < 0 ? g_base : sym[f->name];
    *(uintptr_t *)(g_base + f->va) = v ? v + (uintptr_t)f->add : 0;
  }
  munmap(sym, sizeof(uintptr_t) * EXVKR_COW_NNAMES);

  for (int i = 0; i < EXVKR_COW_NCHUNKS; i++) {
    const exvkr_cow_chunk *c = &EXVKR_COW_CHUNKS[i];
    uintptr_t a = (g_base + c->va) & ~(pg - 1), b = (g_base + c->va + c->len + pg - 1) & ~(pg - 1);
    for (uintptr_t p = a; p < b; p += pg) {
      int fl = 0;
      for (int j = 0; j < EXVKR_COW_NCHUNKS; j++) {
        const exvkr_cow_chunk *d = &EXVKR_COW_CHUNKS[j];
        if (g_base + d->va < p + pg && g_base + d->va + d->len > p) fl |= (int)d->prot;
      }
      int pr = PROT_READ | ((fl & 2) ? PROT_WRITE : 0) | ((fl & 4) ? PROT_EXEC : 0);
      if (mprotect((void *)p, pg, pr)) {
        CARVE_LOG("carve: mprotect 0x%x page %p failed", pr, (void *)p);
        return -1;
      }
    }
    if (c->prot & 4) __builtin___clear_cache((char *)(g_base + c->va), (char *)(g_base + c->va + c->len));
  }
#ifdef EXVKR_COW_JP_FONT_GOT
  if (cow_font_path_add()) {
    CARVE_LOG("carve: not loading (font table extension failed)");
    return -1;
  }
#endif
  CARVE_LOG("carve: loaded base=%p span=0x%x chunks=%d fixups=%d names=%d unresolved=%d", (void *)g_base,
            EXVKR_COW_SPAN, EXVKR_COW_NCHUNKS, EXVKR_COW_NFIXES, EXVKR_COW_NNAMES, missing);
  return 1;
}

static int cow_ready(void) {
  if (!g_state) g_state = cow_load();
  return g_state > 0;
}

void *exvkr_cow_fn(const char *mangled) {
  if (!mangled || !cow_ready()) return NULL;
  for (int i = 0; i < EXVKR_COW_NEXPORTS; i++)
    if (!strcmp(EXVKR_COW_EXPORTS[i].name, mangled)) return (void *)(g_base + EXVKR_COW_EXPORTS[i].off);
  CARVE_LOG("carve: no export %s", mangled);
  return NULL;
}

unsigned exvkr_cow_size(const char *what) {
  if (!strcmp(what, "boss_level_popup")) return EXVKR_COW_SIZE_BOSS_LEVEL_POPUP;
  return 0;
}
#else
void *exvkr_cow_fn(const char *mangled) {
  (void)mangled;
  return NULL;
}
unsigned exvkr_cow_size(const char *what) {
  (void)what;
  return 0;
}
void *exvkr_cow_new_manage_difficulty(void) { return NULL; }
#endif
