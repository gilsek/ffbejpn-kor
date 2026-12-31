#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Pinned RW zero-fill tail, immediately after 267's dispatch pointer. */
enum { W5_LINE_FLAG_RVA = 0x15f6a68 };

/* Order matches wave5_sites.py. The HomeScene ids are per exit edge. */
enum {
    W5_FIRST = 0x4100, W5_REGISTERED = W5_FIRST, W5_REBUILD, W5_DESTROY, W5_VERSION,
    W5_DECODE, W5_STREAM, W5_LINE,
    W5_JSON, W5_JSON_END, W5_APPLY, W5_APPLY_END,
    W5_MISSION_CACHE, W5_MISSION_CACHE_END, W5_MISSION_ROW, W5_MISSION_ROW_END,
    W5_MISSION_WRITE, W5_MISSION_WRITE_END,
    W5_POST_0, W5_POST_1, W5_POST_2, W5_POST_3, W5_POST_4, W5_POST_5, W5_POST_END,
    W5_CONVERT, W5_CONVERT_END, W5_HOME, W5_HOME_RETURN,
    W5_DECODE_END = W5_HOME_RETURN + 16, W5_LIMIT
};

void w5_current(void);
int w5_is_current(void);
void w5_data_invalidate(void);
void w5_title(uintptr_t base);
void w5_frame(void);
void w5_cancel(void);
void w5_begin(void);
void w5_table(uintptr_t object, uintptr_t vtable, uintptr_t method);
void w5_parser(uintptr_t parser, uintptr_t input);
void w5_end(void);
int w5_dispatch(int id, uint64_t *x, uintptr_t sp, uintptr_t base);
void w5_home_summary(void);

#ifdef __cplusplus
}
#endif
