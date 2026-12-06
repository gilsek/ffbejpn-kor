// Host unit-test stub for <android/log.h> when compiling Android (#else) paths on macOS/Linux.
#pragma once
#define ANDROID_LOG_INFO 4
int __android_log_print(int prio, const char *tag, const char *fmt, ...);
