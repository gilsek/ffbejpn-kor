#include "mst.h"
#include <stdlib.h>

typedef struct {
    unsigned short len, size;
    char key[MST_FRAME_LIMIT], value[MST_FRAME_LIMIT];
} Frame;

static _Thread_local Frame *slots;
static _Thread_local unsigned depth;
static _Thread_local bool in_callback, pending_end;

void mst_frames_begin(void) { ++depth; }
void mst_frames_end(void) {
    /* Scene teardown during the callback consumes the owner only after
     * the last use of the pinned slot. Repeated teardown is idempotent. */
    if (in_callback && depth == 2) { pending_end = true; return; }
    if (depth && --depth == 0) { free(slots); slots = NULL; }
}

void mst_frames_unpin(void) {
    if (!in_callback) return;
    --depth;
    in_callback = false;
    if (pending_end) {
        pending_end = false;
        mst_frames_end();
    }
}

int mst_frames_sort(const MstOps *ops, void *out, void *input, const char *key, size_t n) {
    if (in_callback || depth != 1 || !key || !n || n > MST_FRAME_LIMIT || !out || !input ||
        !ops || !ops->sort || !ops->make_string) return 0;
    if (!slots && !(slots = calloc(MST_FRAME_SLOTS, sizeof *slots))) return 0;
    uint32_t h = 0;
    for (size_t i = 0; i < n; ++i) h = 31u * h + (unsigned char)key[i];
    Frame *s = slots + h % MST_FRAME_SLOTS;
    if (s->len == n && !memcmp(s->key, key, n)) {
        in_callback = true;
        ++depth;
        ops->make_string(out, s->value, s->size);
        mst_frames_unpin();
        return 1;
    }
    /* The original sort may mutate its by-value argument. */
    char before[MST_FRAME_LIMIT];
    memcpy(before, key, n);
    size_t size = 0;
    in_callback = true;
    ++depth;
    const char *value = ops->sort(ops->ctx, out, input, &size);
    if (in_callback && slots && value && size <= MST_FRAME_LIMIT && !memchr(value, 0, size)) {
        memcpy(s->key, before, n);
        memcpy(s->value, value, size);
        s->size = (unsigned short)size;
        s->len = (unsigned short)n;
    }
    mst_frames_unpin();
    return 1;
}
