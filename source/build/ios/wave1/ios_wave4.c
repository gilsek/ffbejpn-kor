#include "ios_wave4.h"
#include "ios_wave1.h"
#if WAVE5
#include "ios_wave5.h"
#endif
#if WAVE6
#include "ios_wave6.h"
#endif
#include <string.h>

#ifndef W4_ACCELERATE
#define W4_ACCELERATE 0
#endif

/* Build 267 only. Original LoginScene::procStateMstLoad remains in charge
 * of animation, decrement, success, error and retry transitions. */
enum { CURRENT = 1, MANUAL = 2, USED = 4, EXITED = 8, TOP = 8 };
static unsigned gate;
void w4_current(void) { __atomic_fetch_or(&gate, CURRENT, __ATOMIC_RELEASE); }
void w4_manual(void) { __atomic_fetch_or(&gate, MANUAL, __ATOMIC_RELEASE); }
void w4_disable(void) { __atomic_fetch_or(&gate, EXITED, __ATOMIC_RELEASE); }

typedef struct {
    uintptr_t table;
    uint64_t elapsed;
    int64_t parse;
} sample;

typedef struct {
    unsigned depth, remaining, active;
    uintptr_t scene, table, method, parser;
    uint64_t start, parse_start, elapsed, parsed, before_parse;
    unsigned tables, split, failures, incomplete, lines, fast;
    uint64_t bytes;
    sample top[TOP];
} tracker;

static _Thread_local tracker state;

#if WAVE6
/* Exclude time spent back in the frame loop from individual table timers. */
static _Thread_local uint64_t paused;
int w4_split_allowed(uintptr_t scene) {
    return state.depth == 1 && state.active && state.scene == scene &&
           __atomic_load_n(&gate, __ATOMIC_ACQUIRE) == (CURRENT | MANUAL | USED);
}
#endif

static uint32_t read32(const void *p) {
    uint32_t v;
    memcpy(&v, p, sizeof v);
    return v;
}

static uintptr_t vtable(uintptr_t object, uintptr_t base) {
    if (!object) return 0;
    uintptr_t v;
    memcpy(&v, (const void *)object, sizeof v);
    v -= base;
    return v >= 0x11fce20 && v < 0x1464c28 && !(v & 7) ? v : 0;
}

void w4_enter(unsigned char *scene) {
    tracker *s = &state;
    if (s->depth++) return;
#if WAVE6
    if (s->active) {
        if (paused) {
            uint64_t gap = w1_now() - paused;
            if (s->start) s->start += gap;
            if (s->parse_start) s->parse_start += gap;
            paused = 0;
        }
        return;
    }
#endif
    if (!scene || read32(scene + 0x4dc) != 9 || scene[0x512] != 0) {
        s->remaining = 0;
        return;
    }
    uint32_t left = read32(scene + 0x4e0);
    unsigned ready = CURRENT | MANUAL;
    if (left == 30 && __atomic_compare_exchange_n(&gate, &ready, ready | USED, 0,
                                                  __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        s->scene = (uintptr_t)scene;
        s->remaining = W4_ACCELERATE ? 2 : 30;
        if (W4_ACCELERATE) {
            left = s->remaining;
            memcpy(scene + 0x4e0, &left, sizeof left);
        }
        w1_emit("w4_wait", 30, left, W4_ACCELERATE);
    }
    if (!s->remaining || s->scene != (uintptr_t)scene || left != s->remaining ||
        __atomic_load_n(&gate, __ATOMIC_ACQUIRE) != (CURRENT | MANUAL | USED)) {
        s->remaining = 0;
        return;
    }
    s->active = --s->remaining == 0;
#if WAVE5
    if (s->active) w5_begin();
#endif
}

static void finish_table(tracker *s, int failed) {
    if (!s->start) { s->incomplete++; return; }
    uint64_t end = w1_now();
    sample value = {s->table, end - s->start, s->parse_start ? (int64_t)(end - s->parse_start) : -1};
    s->tables++;
    s->failures += failed;
    s->elapsed += value.elapsed;
    if (value.parse >= 0) {
        s->split++;
        s->before_parse += s->parse_start - s->start;
        s->parsed += value.parse;
    }
    for (unsigned i = 0; i < TOP; i++) {
        if (i == s->tables - 1 || s->top[i].elapsed < value.elapsed) {
            memmove(&s->top[i + 1], &s->top[i], (TOP - 1 - i) * sizeof(sample));
            s->top[i] = value;
            break;
        }
    }
    s->start = s->parse_start = s->parser = 0;
}

int w4_dispatch(int id, const uint64_t *x, uintptr_t sp, uintptr_t base) {
    tracker *s = &state;
    if (s->depth != 1 || !s->active) return 0;
    if (id == W4_BEGIN) {
        /* 0x2181dc..e8 just dereferenced x0 to obtain its virtual method in x8. */
        if (s->start) s->incomplete++;
        s->table = vtable(x[0], base);
        s->method = x[8] - base;
#if WAVE5
        w5_table(x[0], s->table, s->method);
#endif
        s->parser = s->parse_start = 0;
        s->start = w1_now();
    } else if (id == W4_END) {
        finish_table(s, (uint32_t)x[0] != 0);
#if WAVE5
        w5_table(0, 0, 0);
#endif
    } else if (id == W4_PARSE && s->start && !s->parse_start && s->method == 0x1d5720) {
        s->parse_start = w1_now();
#if WAVE5
        w5_parser(x[0], x[1]);
#endif
        /* TK61DudV only. Both the table and the factory-created parser must match. */
        if (s->table == 0x1361e40 && vtable(x[0], base) == 0x138ee18)
            s->parser = x[0];
    } else if (id == W4_LINE && s->parser && s->parser == x[19]) {
        s->lines++;
        if (W4_ACCELERATE && x[0] == sp + 0x48 && x[1] == sp + 0x30 && (uint8_t)x[2] == 10) {
            unsigned n = w4_read_line((void *)(uintptr_t)x[0], (void *)(uintptr_t)x[1]);
            if (n) {
                s->fast++;
                s->bytes += n;
                return 1;  /* x0 is still the original stream reference. */
            }
        }
    }
    return 0;
}

static void finish_load(tracker *s) {
#if WAVE6
    paused = 0;
    s->scene = s->parser = 0;
#endif
    s->active = 0;
#if WAVE5
    w5_end();
#endif
    w1_emit("w4_tables", s->tables, s->elapsed, s->parsed);
    w1_emit("w4_split", s->split, s->before_parse, s->elapsed - s->before_parse - s->parsed);
    w1_emit("w4_errors", s->failures, s->incomplete, s->start != 0);
    w1_emit("w4_rows", s->lines, s->fast, s->bytes);
    for (unsigned i = 0; i < TOP && i < s->tables; i++)
        w1_emit("w4_table", s->top[i].table, s->top[i].elapsed, s->top[i].parse);
}

void w4_leave(void) {
    tracker *s = &state;
    if (!s->depth || --s->depth || !s->active) return;
#if WAVE6
    if (w6_pending(s->scene)) {
        paused = w1_now();
        return;
    }
    if (!s->active) return;  /* a cancellation drained this frame */
#endif
    finish_load(s);
}

#if WAVE6
void w4_split_cancel(void) {
    /* A live scene can return directly to 21816c in this same callback.
     * Stop the probes now, leaving depth balanced by the paired leave. */
    if (!state.active) return;
#if WAVE5
    w5_table(0, 0, 0);  /* A cancelled table never reached W4_END. */
#endif
    finish_load(&state);
}
#endif
