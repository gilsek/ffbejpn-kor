#pragma once
#include <stdint.h>

/* Only compiled in the private iOS 267 timing build. Times are microseconds. */
void w1_emit(const char *tag, int64_t a, int64_t b, int64_t c);
void w1_forward(unsigned request, double timeout);
void w1_stop(unsigned request);
unsigned w1_bind(unsigned request);
void w1_restore(unsigned *request);
void w1_boot(void);
void w1_configure_startup(void);
int w1_shorten_logos(void);
#ifdef __OBJC__
@class UIWindow;
int w1_needs_window(void);
void w1_watch_window(UIWindow *window);
#endif
void w1_frame_done(void);
void w1_milestone(unsigned flag);
uint64_t w1_now(void);
void w1_master_done(uint64_t start);
void w1_master_summary(void);

enum { W1_TITLE = 1, W1_FOOTER = 2, W1_MENU = 4, W1_HOME = 8 };
#define W1(tag) w1_emit((tag), 0, 0, 0)
