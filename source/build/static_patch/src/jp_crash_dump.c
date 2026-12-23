#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

#ifdef __APPLE__
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach/mach.h>
#include <sys/ucontext.h>
#else
#include <dlfcn.h>
#include <link.h>
#include <ucontext.h>
#endif

#include "exvkr.h"

#define CRASH_ALTSTACK_SIZE (32 * 1024)
#define CRASH_MAX_FRAMES    20

static pthread_once_t g_init_once = PTHREAD_ONCE_INIT;
static volatile int g_in_crash = 0;

static char g_crash_path[640];
static uintptr_t g_game_base = 0;
static uintptr_t g_game_end  = 0;
static uintptr_t g_cave_base = 0;
static uintptr_t g_cave_end  = 0;
static uintptr_t g_exvkr_base = 0;
static uintptr_t g_exvkr_end  = 0;

static uint8_t g_altstack[CRASH_ALTSTACK_SIZE];

#ifndef __APPLE__
static int g_probe_pipe[2] = { -1, -1 };
#endif

#ifdef __APPLE__
static const int g_sigs[] = { SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGABRT };
#else
static const int g_sigs[] = { SIGSEGV, SIGBUS, SIGILL, SIGFPE };
#endif
#define NUM_SIGS ((int)(sizeof(g_sigs) / sizeof(g_sigs[0])))
static struct sigaction g_old_act[NUM_SIGS];

static int sig_slot(int sig) {
  for (int i = 0; i < NUM_SIGS; i++) {
    if (g_sigs[i] == sig) return i;
  }
  return -1;
}

static const char *sig_name(int sig) {
  switch (sig) {
    case SIGSEGV: return "SIGSEGV";
    case SIGABRT: return "SIGABRT";
    case SIGBUS:  return "SIGBUS";
    case SIGILL:  return "SIGILL";
    case SIGFPE:  return "SIGFPE";
    default:      return "SIGUNK";
  }
}

static void write_all(int fd, const char *buf, size_t len) {
  size_t off = 0;
  while (off < len) {
    ssize_t n = write(fd, buf + off, len - off);
    if (n > 0) {
      off += (size_t)n;
    } else if (n < 0 && errno == EINTR) {
      continue;
    } else {
      break;
    }
  }
}

static void write_str(int fd, const char *s) {
  size_t len = 0;
  while (s[len]) len++;
  write_all(fd, s, len);
}

static void write_hex64(int fd, uint64_t v) {
  static const char hex[] = "0123456789abcdef";
  char buf[18];
  buf[0] = '0';
  buf[1] = 'x';
  int started = 0;
  int pos = 2;
  for (int shift = 60; shift >= 0; shift -= 4) {
    unsigned d = (unsigned)((v >> shift) & 0xfU);
    if (d || started || shift == 0) {
      started = 1;
      buf[pos++] = hex[d];
    }
  }
  write_all(fd, buf, (size_t)pos);
}

static void write_dec64(int fd, int64_t v) {
  char buf[24];
  int pos = 23;
  uint64_t u;
  int neg = 0;
  if (v < 0) {
    neg = 1;
    u = (uint64_t)(-(v + 1)) + 1ULL;
  } else {
    u = (uint64_t)v;
  }
  do {
    buf[pos--] = (char)('0' + (u % 10ULL));
    u /= 10ULL;
  } while (u > 0 && pos >= 1);
  if (neg) buf[pos--] = '-';
  write_all(fd, buf + pos + 1, (size_t)(23 - pos));
}

static void write_mod_addr(int fd, uintptr_t addr) {
  if (g_game_base && addr >= g_game_base && addr < g_game_end) {
    write_str(fd, "game+");
    write_hex64(fd, (uint64_t)(addr - g_game_base));
  } else if (g_cave_base && addr >= g_cave_base && addr < g_cave_end) {
    write_str(fd, "cave+");
    write_hex64(fd, (uint64_t)(addr - g_cave_base));
  } else if (g_exvkr_base && addr >= g_exvkr_base && addr < g_exvkr_end) {
    write_str(fd, "exvkr+");
    write_hex64(fd, (uint64_t)(addr - g_exvkr_base));
  } else {
    write_str(fd, "other+");
    write_hex64(fd, (uint64_t)addr);
  }
}

static int in_patched_modules(uintptr_t pc) {
  if (g_game_base && pc >= g_game_base && pc < g_game_end) return 1;
  if (g_cave_base && pc >= g_cave_base && pc < g_cave_end) return 1;
  if (g_exvkr_base && pc >= g_exvkr_base && pc < g_exvkr_end) return 1;
  return 0;
}

static int probe_read16(uintptr_t addr, uint64_t out[2]) {
  if (!addr || (addr & 0xfU) != 0) return 0;
#ifdef __APPLE__
  vm_size_t got = 0;
  kern_return_t kr = vm_read_overwrite(
      mach_task_self(), (vm_address_t)addr, 16, (vm_address_t)out, &got);
  return (kr == KERN_SUCCESS && got == 16);
#else
  if (g_probe_pipe[0] < 0 || g_probe_pipe[1] < 0) return 0;
  ssize_t wn;
  do {
    wn = write(g_probe_pipe[1], (const void *)addr, 16);
  } while (wn < 0 && errno == EINTR);
  if (wn != 16) return 0;
  size_t total = 0;
  uint8_t *dst = (uint8_t *)out;
  while (total < 16) {
    ssize_t rn = read(g_probe_pipe[0], dst + total, 16 - total);
    if (rn > 0) {
      total += (size_t)rn;
    } else if (rn < 0 && errno == EINTR) {
      continue;
    } else {
      return 0;
    }
  }
  return 1;
#endif
}

static void chain_old_handler(int sig, siginfo_t *info, void *uctx) {
  int slot = sig_slot(sig);
  if (slot >= 0) {
    struct sigaction *old = &g_old_act[slot];
    if ((old->sa_flags & SA_SIGINFO) && old->sa_sigaction) {
      old->sa_sigaction(sig, info, uctx);
      return;
    }
    if (old->sa_handler != SIG_DFL && old->sa_handler != SIG_IGN && old->sa_handler != NULL) {
      old->sa_handler(sig);
      return;
    }
    sigaction(sig, old, NULL);
  } else {
    signal(sig, SIG_DFL);
  }
  raise(sig);
}

static uintptr_t exvkr_crash_read_pc(const void *uctx) {
  if (!uctx) return 0;
#ifdef __APPLE__
  const ucontext_t *uc = (const ucontext_t *)uctx;
#if defined(__arm64__) || defined(__aarch64__)
  return (uintptr_t)arm_thread_state64_get_pc(uc->uc_mcontext->__ss);
#else
  (void)uc;
  return 0;
#endif
#else
  const ucontext_t *uc = (const ucontext_t *)uctx;
#if defined(__aarch64__)
  return (uintptr_t)uc->uc_mcontext.pc;
#else
  (void)uc;
  return 0;
#endif
#endif
}

static void crash_signal_handler(int sig, siginfo_t *info, void *uctx) {
  uintptr_t pc = 0, lr = 0, sp = 0, fp = 0;
  if (uctx) {
#ifdef __APPLE__
    ucontext_t *uc = (ucontext_t *)uctx;
#if defined(__arm64__) || defined(__aarch64__)
    pc = (uintptr_t)arm_thread_state64_get_pc(uc->uc_mcontext->__ss);
    lr = (uintptr_t)arm_thread_state64_get_lr(uc->uc_mcontext->__ss);
    sp = (uintptr_t)arm_thread_state64_get_sp(uc->uc_mcontext->__ss);
    fp = (uintptr_t)arm_thread_state64_get_fp(uc->uc_mcontext->__ss);
#endif
#else
    ucontext_t *uc = (ucontext_t *)uctx;
#if defined(__aarch64__)
    pc = (uintptr_t)uc->uc_mcontext.pc;
    lr = (uintptr_t)uc->uc_mcontext.regs[30];
    sp = (uintptr_t)uc->uc_mcontext.sp;
    fp = (uintptr_t)uc->uc_mcontext.regs[29];
#endif
#endif
  }

  if (sig == SIGSEGV && !in_patched_modules(pc) && !in_patched_modules(lr)) {
    chain_old_handler(sig, info, uctx);
    return;
  }

  if (__atomic_exchange_n(&g_in_crash, 1, __ATOMIC_ACQ_REL) != 0) {
    chain_old_handler(sig, info, uctx);
    return;
  }

  if (g_crash_path[0]) {
    int fd = open(g_crash_path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) {
      write_str(fd, "sig=");
      write_str(fd, sig_name(sig));
      write_str(fd, "\nsi_code=");
      write_dec64(fd, info ? (int64_t)info->si_code : 0);
      write_str(fd, "\nfault=");
      {
        uintptr_t fault_addr = info ? (uintptr_t)info->si_addr : 0;
        if (in_patched_modules(fault_addr)) {
          write_mod_addr(fd, fault_addr);
        } else {
          write_hex64(fd, (uint64_t)fault_addr);
        }
      }
      write_str(fd, "\npc=");
      write_mod_addr(fd, pc);
      write_str(fd, "\nlr=");
      write_mod_addr(fd, lr);
      write_str(fd, "\nsp=");
      write_hex64(fd, (uint64_t)sp);
      write_str(fd, "\nfp=");
      write_hex64(fd, (uint64_t)fp);
      write_str(fd, "\n");

      uintptr_t cur_fp = fp;
      for (int i = 0; i < CRASH_MAX_FRAMES; i++) {
        uint64_t pair[2] = { 0, 0 };
        if (!probe_read16(cur_fp, pair)) break;
        uintptr_t next_fp = (uintptr_t)pair[0];
        uintptr_t ret_lr  = (uintptr_t)pair[1];
        write_str(fd, "f");
        write_dec64(fd, i);
        write_str(fd, "=");
        write_mod_addr(fd, ret_lr);
        write_str(fd, "\n");
        if (next_fp <= cur_fp || (next_fp - cur_fp) > 0x100000U || (next_fp & 0xfU) != 0) {
          break;
        }
        cur_fp = next_fp;
      }
      close(fd);
    }
  }

  chain_old_handler(sig, info, uctx);
  if (exvkr_crash_read_pc(uctx) != pc) {
    if (g_crash_path[0]) unlink(g_crash_path);
    __atomic_store_n(&g_in_crash, 0, __ATOMIC_RELEASE);
  }
}

#ifdef __APPLE__
static void macho_text_range(const struct mach_header_64 *mh, uintptr_t *out_base, uintptr_t *out_end) {
  if (!mh || mh->magic != MH_MAGIC_64) return;
  uintptr_t base = (uintptr_t)mh;
  const uint8_t *p = (const uint8_t *)(mh + 1);
  for (uint32_t i = 0; i < mh->ncmds; i++) {
    const struct load_command *lc = (const struct load_command *)p;
    if (lc->cmdsize < sizeof(struct load_command)) break;
    if (lc->cmd == LC_SEGMENT_64) {
      const struct segment_command_64 *seg = (const struct segment_command_64 *)p;
      if (strcmp(seg->segname, "__TEXT") == 0) {
        *out_base = base;
        *out_end = base + (uintptr_t)seg->vmsize;
        return;
      }
    }
    p += lc->cmdsize;
  }
  *out_base = base;
  *out_end = base + 0x4000000U;
}

static void macho_exvcave_range(const struct mach_header_64 *mh, uintptr_t *out_base, uintptr_t *out_end) {
  if (!mh || mh->magic != MH_MAGIC_64) return;
  const uint8_t *p = (const uint8_t *)(mh + 1);
  const uint8_t *end = p + mh->sizeofcmds;
  int has_text = 0;
  int has_cave = 0;
  uint64_t text_vmaddr = 0;
  uint64_t cave_vmaddr = 0;
  uint64_t cave_vmsize = 0;
  for (uint32_t i = 0; i < mh->ncmds; i++) {
    if (p > end || (size_t)(end - p) < sizeof(struct load_command)) break;
    const struct load_command *lc = (const struct load_command *)p;
    if (lc->cmdsize < sizeof(struct load_command) || (size_t)(end - p) < lc->cmdsize) break;
    if (lc->cmd == LC_SEGMENT_64 && lc->cmdsize >= sizeof(struct segment_command_64)) {
      const struct segment_command_64 *seg = (const struct segment_command_64 *)p;
      if (strncmp(seg->segname, "__TEXT", 16) == 0) {
        has_text = 1;
        text_vmaddr = seg->vmaddr;
      } else if (strncmp(seg->segname, "__EXVCAVE", 16) == 0) {
        has_cave = 1;
        cave_vmaddr = seg->vmaddr;
        cave_vmsize = seg->vmsize;
      }
    }
    p += lc->cmdsize;
  }
  if (has_text && has_cave) {
    uintptr_t slide = (uintptr_t)mh - (uintptr_t)text_vmaddr;
    *out_base = (uintptr_t)cave_vmaddr + slide;
    *out_end = *out_base + (uintptr_t)cave_vmsize;
  }
}
#else
static int phdr_cb(struct dl_phdr_info *info, size_t size, void *data) {
  (void)size;
  (void)data;
  if (!info || !info->dlpi_name) return 0;
  int is_game  = (strstr(info->dlpi_name, "libgame.so") != NULL);
  int is_exvkr = (strstr(info->dlpi_name, "libexvkr.so") != NULL);
  if (!is_game && !is_exvkr) return 0;
  uintptr_t lo = UINTPTR_MAX;
  uintptr_t hi = 0;
  for (int i = 0; i < info->dlpi_phnum; i++) {
    const ElfW(Phdr) *ph = &info->dlpi_phdr[i];
    if (ph->p_type != PT_LOAD) continue;
    uintptr_t s = (uintptr_t)info->dlpi_addr + (uintptr_t)ph->p_vaddr;
    uintptr_t e = s + (uintptr_t)ph->p_memsz;
    if (s < lo) lo = s;
    if (e > hi) hi = e;
  }
  if (lo < hi) {
    if (is_game)  { g_game_base  = lo; g_game_end  = hi; }
    if (is_exvkr) { g_exvkr_base = lo; g_exvkr_end = hi; }
  }
  return 0;
}
#endif

static void do_crash_dump_init(void) {
  const char *fdir = exvkr_files_dir();
  if (fdir && fdir[0]) {
    size_t flen = strlen(fdir);
    static const char fname[] = "exvkr_crash_pending.txt";
    if (flen + sizeof(fname) < sizeof(g_crash_path)) {
      memcpy(g_crash_path, fdir, flen);
      memcpy(g_crash_path + flen, fname, sizeof(fname));
    }
  }

#ifdef __APPLE__
  const struct mach_header_64 *main_mh = (const struct mach_header_64 *)_dyld_get_image_header(0);
  macho_text_range(main_mh, &g_game_base, &g_game_end);
  macho_exvcave_range(main_mh, &g_cave_base, &g_cave_end);
  Dl_info di;
  if (dladdr((const void *)&jp_crash_dump_init, &di) && di.dli_fbase) {
    macho_text_range((const struct mach_header_64 *)di.dli_fbase, &g_exvkr_base, &g_exvkr_end);
  }
#else
  dl_iterate_phdr(phdr_cb, NULL);
  if (!g_game_base) {
    uintptr_t b = exvkr_base();
    if (b) {
      g_game_base = b;
      g_game_end  = b + 0x4000000U;
    }
  }
  if (pipe(g_probe_pipe) == 0) {
    fcntl(g_probe_pipe[0], F_SETFL, O_NONBLOCK);
    fcntl(g_probe_pipe[1], F_SETFL, O_NONBLOCK);
    fcntl(g_probe_pipe[0], F_SETFD, FD_CLOEXEC);
    fcntl(g_probe_pipe[1], F_SETFD, FD_CLOEXEC);
  }
#endif

  stack_t ss;
  memset(&ss, 0, sizeof(ss));
  ss.ss_sp = g_altstack;
  ss.ss_size = sizeof(g_altstack);
  sigaltstack(&ss, NULL);

  struct sigaction sa;
  memset(&sa, 0, sizeof(sa));
  sa.sa_sigaction = crash_signal_handler;
  sigemptyset(&sa.sa_mask);
  sa.sa_flags = SA_SIGINFO | SA_ONSTACK;

  for (int i = 0; i < NUM_SIGS; i++) {
    sigaction(g_sigs[i], &sa, &g_old_act[i]);
  }
}

void jp_crash_dump_init(void) {
  pthread_once(&g_init_once, do_crash_dump_init);
}
