#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* IDs in wave6_sites.py. All game objects stay on the Cocos main thread. */
enum {
    W6_FIRST = 0x4200, W6_STEP = W6_FIRST, W6_GUARD_AFTER, W6_GUARD_BEFORE,
    W6_ERROR, W6_HIDE, W6_DESTROY, W6_POST_A, W6_POST_B,
    W6_MISSING, W6_OPEN, W6_HEADER, W6_VERSION, W6_BODY, W6_TRAILER, W6_HIT,
    W6_DELETE, W6_DELETED, W6_SAVED,
    W6_CREATE = W6_SAVED + 1, W6_CREATED = W6_CREATE + 5,
    W6_SHOW = W6_CREATED + 5, W6_DISMISS, W6_CONNECT_DONE,
    W6_HOME, W6_HOME_END, W6_BANNER, W6_BANNER_END, W6_LIMIT
};
int w6_dispatch(int id, uint64_t *x, uintptr_t sp, uintptr_t base);
void w6_manager_event(int id, const uint64_t *x);
void w6_exit(uintptr_t scene);
int w6_pending(uintptr_t scene);
void w6_login(void);
void w6_frame_begin(void);
void w6_frame_end(void);
void w6_home(void);
void w6_auto(unsigned stage, uint64_t waited, uint64_t elapsed);
void w6_invalidate(void);
uint64_t w6_epoch(void);
unsigned w6_request(void);
int w6_mission_name(const char *name);

/* Wave 4/5 bridges used only by the Wave 6 diagnostic. */
int w4_split_allowed(uintptr_t scene);
void w4_split_cancel(void);
int w5_move_input(void *from, void *to);
void w5_slices(uint64_t lines, uint64_t bytes);

#ifdef __cplusplus
}
#endif
