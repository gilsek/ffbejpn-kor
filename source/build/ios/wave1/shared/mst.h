#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "mst_policy.h"
#ifdef __cplusplus
extern "C" {
#endif

#define MST_MAX_COLS 128
#define MST_MAX_BYTES (64u * 1024u * 1024u)
#define MST_MAX_LINE 65536u
#define MST_FRAME_SLOTS 1024
#define MST_FRAME_LIMIT 384
#define MST_IOS267_RESPONSE 0x1da2ccu
#define MST_ANDROID_RESPONSE 0x15e68f0u
#define MST_DEFER (-1)
#define MST_MAX_WORKERS 4

typedef struct {
    char key[MST_MAX_COLS][9];
    unsigned order[MST_MAX_COLS], cols, rows;
} MstSchema;
typedef struct {
    void *self;
    uintptr_t method, expected;
    void (*start)(void *);
    uint8_t (*field)(void *, int, int, const char *, const char *, bool);
    void (*finish)(void *);
} MstReply;
typedef struct MstAsync MstAsync;
typedef struct {
    MstRule rule;
    uintptr_t owner;
    void *snapshot;
    int result;
} MstJob;
typedef struct {
    void *ctx;
    void (*make_string)(void *out, const char *, size_t);
    const char *(*sort)(void *ctx, void *out, void *input, size_t *len);
    void *(*manager_new)(void *);
    void (*manager_delete)(void *, void *);
    void *(*pool_new)(void *, const char *);
    void (*pool_clear)(void *, void *);
    void (*pool_delete)(void *, void *);
    int (*load)(void *, MstJob *, const MstAsync *);
} MstOps;

static inline bool mst_ops_valid(const MstOps *ops) {
    return ops && ops->load && ops->manager_new && ops->manager_delete &&
           ops->pool_new && ops->pool_clear && ops->pool_delete;
}

bool mst_on_worker(void);
bool mst_worker_cancel(void);
int mst_unpack(const char *, size_t, MstSchema *, char *);
int mst_emit_row(const MstReply *, const MstSchema *, const char *);
int mst_read_rows(const MstReply *, const char *, size_t);
bool mst_eligible(const MstReply *);
void mst_frames_begin(void);
void mst_frames_end(void);
/* Also called by the C++ bridge when a callback throws. */
void mst_frames_unpin(void);
int mst_frames_sort(const MstOps *, void *, void *, const char *, size_t);
void *mst_pool_manager(void);
int mst_pool_open(const MstOps *);
void mst_pool_drain(void);
void mst_pool_close(void);
void mst_order(MstJob *, size_t);
int mst_threads(void);
MstAsync *mst_async_start(const MstOps *, MstJob *, size_t, int);
bool mst_cancelled(const MstAsync *);
bool mst_async_done(const MstAsync *);
void mst_async_join(MstAsync *, bool);
#ifdef __cplusplus
}
#endif
