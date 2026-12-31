#pragma once
#include <stdint.h>

/* Private 267 diagnostics. Site order must match master267.SITES. */
enum { W4_BEGIN = 0x4000, W4_END, W4_PARSE, W4_LINE };

void w4_current(void);
void w4_manual(void);
void w4_disable(void);
void w4_enter(unsigned char *scene);
void w4_leave(void);
int w4_dispatch(int id, const uint64_t *x, uintptr_t sp, uintptr_t base);

#ifdef __cplusplus
extern "C"
#endif
unsigned w4_read_line(void *stream, void *line);
