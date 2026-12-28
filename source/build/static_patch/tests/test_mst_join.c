/* Run with test_mst_join.py. Deliberately hold ABILITY until MAGIC runs. */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef _Atomic int atomic_int;
#ifdef _WIN32
#include <windows.h>
typedef HANDLE pthread_t;
static int pthread_create(HANDLE *h, void *unused, void *(*fn)(void *), void *arg) {
  *h = CreateThread(NULL, 0, (LPTHREAD_START_ROUTINE)fn, arg, 0, NULL);
  return *h ? 0 : -1;
}
static void wait_worker(HANDLE h) {
  assert(WaitForSingleObject(h, 5000) == WAIT_OBJECT_0);
  CloseHandle(h);
}
#define yield_cpu() SwitchToThread()
#else
#include <pthread.h>
#include <sched.h>
static void wait_worker(pthread_t h) { assert(!pthread_join(h, NULL)); }
#define yield_cpu() sched_yield()
#endif
static int no_workers;
static int joins, fallback_count, post, fail, g_mst_worker_tid;
static atomic_int ability_started, ability_done, magic_done, drained, wl_done;
static int join_counted(pthread_t h, void *unused) { wait_worker(h); ++joins; return 0; }
#define pthread_join join_counted
#define EXVKR_LOG(...) ((void)0)
static int cur_tid(void) { return 1; }
static int mem_ok(const void *p, size_t size) { return p != NULL; }
static uint64_t mst_now_ns(void) { return 0; }
static int mst_init_slot_tls(uintptr_t base, int slot) { return 1; }
static void mst_drain_slot_tls(uintptr_t base, int slot) { if (slot) ++drained; }
static uint8_t original(void *loader) { assert(joins == (no_workers ? 0 : 3)); ++fallback_count; return 1; }
#include "loader.inc"

typedef struct { void **vt; const char *id; int i; } Item;
static const char *name(void *p) { return ((Item *)p)->id; }
static uint8_t needs(void *p) { return 1; }
static int load(void *p) {
  int i = ((Item *)p)->i;
  if (i == 0 || i == 2 || i == 4 || i == 8) {
    static const int order[] = {0, 2, 4, 8};
    assert(joins == 3 && drained == 3 && ability_done && magic_done && wl_done == 3);
    assert(post < 4 && i == order[post++]);
  } else if (i == 3) {
    while (!ability_started) yield_cpu();
    magic_done = 1;
  } else if (i == 1 || i == 5 || i == 6) {
    if (i == 1) {
      ability_started = 1;
      while (!magic_done) yield_cpu();
      ability_done = 1;
    }
    ++wl_done;
  } else {
    assert(i == 7 && !joins);
  }
  return i == fail;
}

#ifdef _WIN32
typedef INIT_ONCE pthread_once_t;
#define PTHREAD_ONCE_INIT INIT_ONCE_STATIC_INIT
static BOOL CALLBACK once_cb(PINIT_ONCE once, void *fn, void **context) {
  ((void (*)(void))fn)();
  return TRUE;
}
static int pthread_once(pthread_once_t *once, void (*fn)(void)) {
  return !InitOnceExecuteOnce(once, once_cb, (void *)fn, NULL);
}
#endif
typedef struct { uintptr_t x[9]; } exvkr_ctx;
typedef struct { const char *data; size_t size; } TestString;
static uintptr_t test_base;
static int force_defer, env_reads, orig_calls, init_calls;
static uintptr_t exvkr_base(void) { return test_base; }
static const char *exvkr_str_data(const void *p, size_t *n) {
  const TestString *s = p;
  *n = s->size;
  return s->data;
}
static void exvkr_str_init(void *p, const char *data) {
  ++init_calls;
  ((TestString *)p)->size = strlen(data);
}
static void construct(exvkr_ctx *c) {
  ++orig_calls;
  *(TestString *)c->x[8] = (TestString){NULL, 3};
}
static const char *rows_env(const char *name) {
  assert(!strcmp(name, "EXVKR_MST_ROWS"));
  return ++env_reads == 1 ? "1" : "0";
}
#define exvkr_call_orig(c, handler) construct(c)
#define getenv rows_env
#define EXVKR_HOST_TEST
#define EXVKR_TEST_ADAPTER
#include "rows.inc"
#undef getenv
static int fields, started, finished;
static void start(void *p) { ++started; }
static void finish(void *p) { ++finished; }
static uint8_t field(void *p, int row, int col, const char *k, const char *v, bool last) {
  assert(!row && col == (fields % 2) && last == (col == 1));
  assert(!strcmp(k, col ? "ZZZZZZZZ" : "AAAAAAAA"));
  ++fields;
  return 1;
}
static int sorts;
static const char *sort_miss(void *ctx, void *out, void *input, size_t *len) {
  ++sorts;
  memcpy(out, "1,2", 4);
  *len = 3;
  return out;
}
static void sort_hit(void *out, const char *s, size_t n) {
  memcpy(out, s, n);
  ((char *)out)[n] = 0;
}
static void check_frames(void) {
  const MstOps ops = {NULL, sort_hit, sort_miss};
  char key[] = "2,1", out[4];
  assert(!mst_frames_sort(&ops, out, key, key, 3));
  for (int session = 0; session < 2; ++session) {
    mst_frames_begin();
    for (int i = 0; i < 3; ++i) {
      memset(out, 0, sizeof out);
      assert(mst_frames_sort(&ops, out, key, key, 3));
      assert(!strcmp(out, "1,2") && sorts == session + 1);
    }
    mst_frames_end();
  }
}
static void check_rows(void) {
  MstReply r = {&fields, MST_ANDROID_RESPONSE, MST_ANDROID_RESPONSE, start, field, finish};
  const char row[] = "{\"ZZZZZZZZ\":\"1\",\"AAAAAAAA\":\"2\"}\n";
  assert(mst_read_rows(&r, row, sizeof row - 1) == 1);
  assert(mst_read_rows(&r, row, sizeof row - 4) == MST_DEFER);
  assert(fields == 2 && started == 1 && finished == 1);
}

static void check_adapter(void) {
  test_base = (uintptr_t)field - 0x1daf1b4;
  void *vt[] = {NULL, NULL, (void *)(test_base + MST_ANDROID_RESPONSE), field, start, finish};
  void **self = vt;
  TestString in = {NULL, 3}, out = {0};
  exvkr_ctx rows = {{(uintptr_t)&self, (uintptr_t)&in}};
  exvkr_ctx frames = {{[0] = (uintptr_t)&in, [8] = (uintptr_t)&out}};
  assert(!exvkr_h_fd_mst_rows(&rows) && !depth);
  mst_frames_begin();
  assert(!exvkr_h_fd_mst_frames(&frames));
  in = (TestString){"x", 0};
  assert(!exvkr_h_fd_mst_frames(&frames) && !exvkr_h_fd_mst_rows(&rows));
  char buf[MST_FRAME_LIMIT + 1];
  memset(buf, 'x', sizeof buf);
  in = (TestString){buf, sizeof buf};
  assert(!exvkr_h_fd_mst_frames(&frames) && !orig_calls);
  make_frame(&out, NULL, 1);
  make_frame(&out, buf, sizeof buf);
  assert(!init_calls);
  make_frame(&out, buf, MST_FRAME_LIMIT);
  assert(init_calls == 1 && out.size == MST_FRAME_LIMIT);
  in = (TestString){"2,1", 3};
  force_defer = 1;
  if (!exvkr_h_fd_mst_frames(&frames)) construct(&frames);
  assert(orig_calls == 1 && depth == 1 && !in_callback);
  force_defer = 0;
  mst_frames_end();
  assert(!slots && !depth);
  assert(!exvkr_h_fd_mst_rows(&rows) && !depth);
  const char row[] = "{\"ZZZZZZZZ\":\"1\",\"AAAAAAAA\":\"2\"}\n";
  in = (TestString){row, sizeof row - 1};
  assert(exvkr_h_fd_mst_rows(&rows) && rows.x[0] == 1 && !depth);
  assert(fields == 4 && started == 2 && finished == 2 && env_reads == 1);
}

int main(void) {
  void *vt[8] = {[2] = load, [5] = needs, [7] = name};
  const char *ids[] = {"8TtR1ezF","TK61DudV","S67QEJsz","6J8jwSDW","qRb73JSY",
                       "SsidX62G","c5T4PIyL","NCPTw2p0","VMIe9c6U"};
  Item items[9];
  void *nodes[9][8] = {0}, *loader[3] = {NULL, nodes[0], nodes[8]};
  for (int i = 0; i < 9; ++i) {
    items[i] = (Item){vt, ids[i], i};
    nodes[i][0] = i ? nodes[i - 1] : NULL;
    nodes[i][2] = i == 8 ? &loader[2] : nodes[i + 1];
    nodes[i][7] = &items[i];
  }
  assert(mst_item_prio(&items[3]) == 0 && mst_item_prio(&items[7]) == 0);
  for (int run = 0; run < 100; ++run) {
    fail = (int[]){-1,1,3,2}[run % 4];
    joins = fallback_count = post = 0;
    drained = ability_started = ability_done = magic_done = wl_done = 0;
    assert(mst_load_all_parallel(0, loader));
    assert(joins == 3 && fallback_count == (fail >= 0));
    assert(post == (fail < 0 ? 4 : fail == 2 ? 2 : 0));
  }
  no_workers = 1;
  joins = fallback_count = post = 0;
  for (int i = 0; i < 9; ++i) items[i].id = ids[i % 2 ? 7 : 0];
  assert(mst_load_all_parallel(0, loader));
  assert(fallback_count == 1 && !joins && !post);
  check_rows();
  check_frames();
  check_adapter();
  puts("PASS no workers: original loader; adapter: once, NULL, empty, 384/385, forced defer after sret, cleanup");
  puts("PASS 100 runs: 4 threads, join barrier, map order, producer/consumer failure, rows, frame cache");
}
