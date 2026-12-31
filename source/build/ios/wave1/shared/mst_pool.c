#include "mst.h"

static _Thread_local void *manager, *pool;
static _Thread_local MstOps active_ops;
static _Thread_local bool has_active;

void *mst_pool_manager(void) { return manager; }

int mst_pool_open(const MstOps *ops) {
    if (has_active || !mst_ops_valid(ops)) return 0;
    active_ops = *ops;
    has_active = true;
    manager = active_ops.manager_new(active_ops.ctx);
    if (!manager) { has_active = false; return 0; }
    /* Both the constructor and destructor call getInstance(). */
    pool = active_ops.pool_new(active_ops.ctx, "MST worker");
    if (!pool) { mst_pool_close(); return 0; }
    return 1;
}

void mst_pool_drain(void) {
    if (pool) active_ops.pool_clear(active_ops.ctx, pool);
}

void mst_pool_close(void) {
    if (!has_active) return;
    if (pool) {
        mst_pool_drain();
        active_ops.pool_delete(active_ops.ctx, pool);
        pool = NULL;
    }
    active_ops.manager_delete(active_ops.ctx, manager);
    manager = NULL;
    active_ops = (MstOps){0};
    has_active = false;
}
