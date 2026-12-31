#include "mst.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>

struct MstAsync {
    MstOps ops;
    MstJob *jobs;
    size_t count;
    atomic_size_t next;
    atomic_bool cancel;
    atomic_uint finished;
    atomic_uint created;
    pthread_t thread[MST_MAX_WORKERS];
};

bool mst_cancelled(const MstAsync *s) {
    return s && atomic_load_explicit(&s->cancel, memory_order_acquire);
}
bool mst_async_done(const MstAsync *s) {
    return !s || atomic_load_explicit(&s->finished, memory_order_acquire) == s->created;
}

/* Lifecycle hooks can re-enter from a worker, even during pool teardown.
 * Signal its own group, but leave joining and reclamation to the owner. */
static _Thread_local MstAsync *current;
bool mst_worker_cancel(void) {
    if (!current) return false;
    atomic_store_explicit(&current->cancel, true, memory_order_release);
    return true;
}
bool mst_on_worker(void) { return current != NULL; }

static void *worker(void *arg) {
    MstAsync *s = arg;
    current = s;
    if (mst_pool_open(&s->ops)) {
        while (!mst_cancelled(s)) {
            size_t i = atomic_fetch_add(&s->next, 1);
            if (i >= s->count) break;
            MstJob *job = s->jobs + i;
            if (!job->snapshot || job->rule.kind == MST_MAIN) continue;
            mst_frames_begin();
            job->result = s->ops.load(s->ops.ctx, job, s);
            mst_frames_end();
            mst_pool_drain();
        }
        mst_pool_close();
    }
    current = NULL;
    atomic_fetch_add_explicit(&s->finished, 1, memory_order_acq_rel);
    return NULL;
}

MstAsync *mst_async_start(const MstOps *ops, MstJob *jobs, size_t n, int threads) {
    if (!mst_ops_valid(ops) || !jobs || !n || threads < 1 || threads > MST_MAX_WORKERS) return NULL;
    size_t count = 0;
    while (count < n && jobs[count].rule.tier < 2) {
        /* Reject aliasing even across two different table names. */
        if (!jobs[count].owner || jobs[count].rule.requires_mask) return NULL;
        for (size_t k = 0; k < n; ++k)
            if (k != count && jobs[k].owner == jobs[count].owner) return NULL;
        ++count;
    }
    if (!count) return NULL;
    MstAsync *s = calloc(1, sizeof *s);
    if (!s) return NULL;
    s->ops = *ops;
    s->jobs = jobs;
    s->count = count;
    atomic_init(&s->cancel, false);
    atomic_init(&s->finished, 0);
    atomic_init(&s->created, 0);
    atomic_init(&s->next, 0);
    pthread_attr_t attr;
    if (pthread_attr_init(&attr)) { free(s); return NULL; }
    if (!pthread_attr_setstacksize(&attr, 2u * 1024 * 1024)) {
        for (int i = 0; i < threads && (size_t)i < count; ++i) {
            if (pthread_create(&s->thread[i], &attr, worker, s)) break;
            ++s->created;
        }
    }
    pthread_attr_destroy(&attr);
    if (!s->created) { free(s); return NULL; }
    return s;
}

/* The adapter transfers exclusive ownership and drops its lock before joining. */
void mst_async_join(MstAsync *s, bool cancel) {
    if (!s) return;
    if (cancel) atomic_store_explicit(&s->cancel, true, memory_order_release);
    for (unsigned i = 0; i < s->created; ++i)
        if (pthread_join(s->thread[i], NULL)) abort(); /* never free a live snapshot */
    free(s);
}
