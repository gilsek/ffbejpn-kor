#define _POSIX_C_SOURCE 200809L
#include "shared/mst.h"
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sched.h>

static unsigned calls, starts, ends, count, error_at;
static void begin(void *p) { assert(p == &calls); ++starts; }
static void end(void *p) { assert(p == &calls); ++ends; }
static uint8_t field(void *p, int row, int i, const char *k, const char *v, bool last) {
    assert(p == &calls && row == 0 && (unsigned)i == calls % count);
    char key[10], value[64];
    snprintf(key, sizeof key, "%08d", i);
    snprintf(value, sizeof value, "%d:%d\n\t/\"\\", calls / count, i);
    assert(!strcmp(k, key) && !strcmp(v, value) && last == ((unsigned)i+1 == count));
    return ++calls != error_at;
}
static void rows(void) {
    char text[65536];
    MstReply r = {&calls, MST_IOS267_RESPONSE, MST_IOS267_RESPONSE, begin, field, end};
    unsigned schemas = 0;
    while (fgets(text, sizeof text, stdin)) {
        char *separator = strchr(text, 30);
        assert(separator);
        *separator = '\n';
        count = (unsigned)strtoul(text, NULL, 10);
        const char *body = strchr(text, ' ') + 1;
        for (int i = 0; i < 2; ++i) {
            calls = starts = ends = error_at = 0;
            r.method = r.expected = i ? MST_ANDROID_RESPONSE : MST_IOS267_RESPONSE;
            assert(mst_read_rows(&r, body, strlen(body)) == 1);
            assert(calls == count*2 && starts == 1 && ends == 1);
            calls = starts = ends = 0;
            error_at = count + 1;
            assert(!mst_read_rows(&r, body, strlen(body)) && calls == error_at && starts == 1 && !ends);
        }
        ++schemas;
    }
    assert(schemas == 123);
    starts = 0;
    const char *bad[] = {"{}", "{\"12345678\":\"a\",\"12345678\":\"b\"}",
        "{\"12345678\":1}", "{\"12345678\":\"\\u0031\"}", "{\"12345678\":\"bad",
        "{\"short\":\"x\"}", "{\"12345678\":\"x\"}\n{\"12345679\":\"x\"}",
        "{\"12345678\":\"x\"}\n!", "{\"12345678\":\"x\"}\n{\"12345678\":[]}"};
    for (size_t i=0; i<sizeof bad / sizeof *bad; ++i)
        assert(mst_read_rows(&r, bad[i], strlen(bad[i])) == MST_DEFER);
    r.method++;
    const char *plain = "{\"12345678\":\"x\"}";
    assert(mst_read_rows(&r, plain, strlen(plain)) == MST_DEFER && !starts);
    MstSchema schema = {0};
    char scratch[64];
    assert(mst_unpack(plain, strlen(plain), &schema, scratch));
    const char *empty[] = {"", "\n", "\r\n", "\r\n\n\r\n"};
    for (unsigned i=0;i<4;++i)
        assert(!mst_unpack(empty[i], strlen(empty[i]), &schema, scratch) && schema.rows == 1);
    const char *cr = "\r\n{\"12345678\":\"y\"}\r\n\r\n";
    assert(mst_unpack(cr, strlen(cr), &schema, scratch) && schema.rows == 2 && *scratch == 'y');
}

static _Thread_local unsigned sorted;
static void make_string(void *out, const char *p, size_t n) { memcpy(out, p, n); }
static const char *sort(void *context, void *out, void *input, size_t *n) {
    (void)context;
    ++sorted;
    *n = strlen(input);
    for (size_t i=0; i<*n; ++i) ((char *)out)[i] = ((char *)input)[*n-i-1];
    return out;
}
static atomic_int managers, pools, ran, hold, ready;
static _Thread_local int mgr, local;
static void *manager(void *p) {
    (void)p;
    assert(!mst_pool_manager());
    atomic_fetch_add(&managers, 1);
    return &mgr;
}
static void destroy(void *p, void *m) {
    (void)p;
    assert(m == &mgr && m == mst_pool_manager() && !local);
    atomic_fetch_sub(&managers, 1);
}
static void *create(void *p, const char *name) {
    (void)p;
    assert(name && *name && mst_pool_manager() == &mgr);
    atomic_fetch_add(&pools, 1);
    local = 1;
    return &local;
}
static void clear(void *p, void *m) {
    (void)p;
    assert(m == &local && local && mst_pool_manager() == &mgr);
}
static void close_pool(void *p, void *m) {
    clear(p,m);
    local = 0;
    atomic_fetch_sub(&pools, 1);
}
static int load(void *, MstJob *, const MstAsync *);
static const MstOps ops = {NULL, make_string, sort, manager, destroy, create, clear, close_pool, load};

static const char *nested_sort(void *context, void *out, void *in, size_t *n) {
    mst_frames_end();
    mst_frames_end();
    assert(!mst_frames_sort(&ops,out,in,in,2));
    mst_frames_begin();
    mst_frames_end();
    return sort(context,out,in,n);
}
static const char *unpinned_sort(void *context, void *out, void *in, size_t *n) {
    mst_frames_unpin();
    mst_frames_end();
    return sort(context,out,in,n);
}

static void contracts(void) {
    assert(!mst_cancelled(NULL) && mst_async_done(NULL));
    MstJob j = {mst_policy("F_UNIT_MST"),1,&j,-1};
    assert(!mst_pool_open(NULL) && !mst_async_start(NULL,&j,1,1));
    MstOps invalid[6] = {ops,ops,ops,ops,ops,ops};
    invalid[0].load = NULL; invalid[1].manager_new = NULL; invalid[2].manager_delete = NULL;
    invalid[3].pool_new = NULL; invalid[4].pool_clear = NULL; invalid[5].pool_delete = NULL;
    for (unsigned i=0;i<6;++i)
        assert(!mst_pool_open(invalid+i) && !mst_async_start(invalid+i,&j,1,1));
    MstOps api = ops;
    assert(mst_pool_open(&api));
    memset(&api,0,sizeof api);
    mst_pool_drain(); mst_pool_close();
    assert(!pools && !managers);
    api = ops; api.sort = nested_sort;
    char out[4] = {0};
    mst_frames_begin();
    assert(mst_frames_sort(&api,out,"xy","xy",2));
    assert(sorted == 1 && !strcmp(out,"yx"));
    /* The nested owner end is deferred until the slot has been written. */
    assert(!mst_frames_sort(&api,out,"xy","xy",2));
    mst_frames_begin();
    assert(mst_frames_sort(&ops,out,"xy","xy",2) && sorted == 2);
    assert(mst_frames_sort(&ops,out,"xy","xy",2) && sorted == 2);
    mst_frames_end();
    assert(!mst_frames_sort(&api,out,"xy","xy",2));
    api.sort = unpinned_sort;
    mst_frames_begin();
    assert(mst_frames_sort(&api,out,"xy","xy",2) && sorted == 3);
    mst_frames_begin();
    assert(mst_frames_sort(&ops,out,"xy","xy",2) && sorted == 4);
    mst_frames_end();
    const char *values[] = {"0","1","003","8","10000000000000000000000","-2","8x","+4",""};
    const int expected[] = {0,1,3,MST_MAX_WORKERS,MST_MAX_WORKERS,0,0,0,MST_MAX_WORKERS};
    for (unsigned i=0;i<sizeof values / sizeof *values;++i) {
#ifdef _WIN32
        _putenv_s("EXVKR_MST_THREADS", values[i]);
#else
        setenv("EXVKR_MST_THREADS", values[i], 1);
#endif
        assert(mst_threads() == expected[i]);
    }
}

static void frames(void) {
    char key[386], out[386];
    memset(key, 'x', 384); key[384] = 0;
    sorted = 0;
    assert(!mst_frames_sort(&ops,out,key,key,0));
    assert(!mst_frames_sort(&ops,out,key,key,385));
    assert(mst_frames_sort(&ops,out,key,key,384));
    assert(!memcmp(out,key,384));
    memset(out,0,sizeof out);
    assert(mst_frames_sort(&ops,out,key,key,384) && !memcmp(out,key,384) && sorted == 1);
    /* Aa and BB collide at h = h*31 + c. */
    assert(mst_frames_sort(&ops,out,"Aa","Aa",2) && !memcmp(out,"aA",2));
    assert(mst_frames_sort(&ops,out,"BB","BB",2) && !memcmp(out,"BB",2) && sorted == 3);
    assert(mst_frames_sort(&ops,out,"Aa","Aa",2) && sorted == 4);
}
static int load(void *p, MstJob *job, const MstAsync *s) {
    (void)p;
    (void)mst_async_done(s); /* race the creator's worker count under TSan */
    assert(mst_pool_manager() == &mgr && local == 1 && job->rule.kind != MST_MAIN);
    assert((job->rule.kind == MST_LEGACY) == !strcmp(job->rule.name,"F_MISSION_MST"));
    frames();
    atomic_fetch_add(&ran,1);
    atomic_fetch_add(&ready,1);
    while (atomic_load(&hold) && !mst_cancelled(s)) sched_yield();
    return 0;
}
static void parallel(void) {
    const char *names[] = {"F_EQUIP_ITEM_MST","F_TEAM_LV_MST","F_GUEST_UNIT_MST","F_UNIT_MST",
        "F_MISSION_MST","F_ABILITY_MST","F_LIMITBURST_MST","F_MAGIC_MST",
        "F_ABILITY_EXPLAIN_MST","F_UNIT_SERIES_LV_ACQUIRE_MST","F_SUMALLY_REWARD_MST",
        "F_SEASON_EVENT_REWARD_MST","F_EFFECT","F_SWITCH_MST","F_RESOURCE_MAP","UNKNOWN"};
    MstJob jobs[16];
    for (int i=0; i<16; ++i) jobs[i] = (MstJob){mst_policy(names[i]), i+1, &jobs[i], -1};
    mst_order(jobs,16);
    unsigned mask = 0;
    for (int i=0; i<16; ++i) {
        assert((i<8) == (jobs[i].rule.kind != MST_MAIN));
        assert((mask & jobs[i].rule.requires_mask) == jobs[i].rule.requires_mask);
        mask |= jobs[i].rule.produces;
    }
    assert(mask == MST_DICTIONARIES && !mst_async_start(&ops,jobs,16,0));
    uintptr_t old = jobs[1].owner;
    jobs[1].owner = jobs[0].owner;
    assert(!mst_async_start(&ops,jobs,16,4));
    jobs[1].owner = old;
    for (int i=0; i<400; ++i) {
        int threads = i % 10 ? 4 : 1;
        int cancel = i % 5 != 0;
        ran = ready = 0; hold = cancel;
        for (int k=0;k<16;k++) jobs[k].result = MST_DEFER;
        MstAsync *s = mst_async_start(&ops,jobs,16,threads);
        assert(s);
        if (cancel) {
            while (atomic_load(&ready)<threads) sched_yield();
            assert(!mst_async_done(s));
        } else while (!mst_async_done(s)) sched_yield();
        mst_async_join(s,cancel != 0);
        assert(!pools && !managers && !mst_pool_manager());
        if (!cancel) assert(ran == 8);
        for (int k=8;k<16;k++) assert(jobs[k].result == MST_DEFER);
    }
}
int main(void) {
    contracts();
    rows();
    mst_frames_begin(); frames(); mst_frames_end();
    parallel();
    puts("W7_NATIVE_OK schemas=123 platforms=2 stress=400 cancel=320");
}
