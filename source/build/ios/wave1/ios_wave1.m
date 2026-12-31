#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#include "ios_wave1.h"
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static pthread_once_t once = PTHREAD_ONCE_INIT;
static pthread_mutex_t output = PTHREAD_MUTEX_INITIALIZER;
static int fd = -1;
static uint64_t epoch;
static unsigned lines, seen, pending;
static _Thread_local unsigned current_request;

#if WAVE6
#include "ios_wave6.h"
uint64_t w6_epoch(void) { return epoch; }
unsigned w6_request(void) { return current_request; }
#endif

uint64_t w1_now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
}

static void open_trace(void) {
    epoch = w1_now();
    @autoreleasepool {
        NSString *path = [NSHomeDirectory() stringByAppendingPathComponent:@"Documents/ios_wave1.tsv"];
        fd = open(path.fileSystemRepresentation, O_CREAT | O_APPEND | O_WRONLY | O_CLOEXEC, 0600);
    }
}

/* A single append per event, no file names, arguments, URLs or game data. */
static void record_event(unsigned req, const char *tag, int64_t a, int64_t b, int64_t c) {
    if (req > 24) return;
    pthread_once(&once, open_trace);
    if (fd < 0) return;
    uint64_t now = w1_now();
    uint64_t tid = 0;
    pthread_threadid_np(NULL, &tid);
    pthread_mutex_lock(&output);
    enum { limit = 2048 };
    if (lines < limit) {
        if (lines + 1 == limit) {
            req = 0;
            tag = "trace_truncated";
            a = b = c = 0;
        }
        char row[256];
        int n = snprintf(row, sizeof(row), "W1\t%llu-%d\t%u\t%llu\t%llu\t%u\t%s\t%lld\t%lld\t%lld\n",
                         (unsigned long long)epoch, getpid(), ++lines, (unsigned long long)(now - epoch),
                         (unsigned long long)tid, req, tag, (long long)a, (long long)b, (long long)c);
        if (n > 0 && (size_t)n < sizeof(row)) (void)write(fd, row, (size_t)n);
    }
    pthread_mutex_unlock(&output);
}

void w1_emit(const char *tag, int64_t a, int64_t b, int64_t c) {
    record_event(current_request, tag, a, b, c);
}

unsigned w1_bind(unsigned req) {
    unsigned previous = current_request;
    current_request = req;
    return previous;
}

void w1_restore(unsigned *req) { current_request = *req; }

void w1_boot(void) {
    @autoreleasepool {
        w1_emit("boot", 270, NSProcessInfo.processInfo.thermalState, 2);
    }
}

/* Only a build explicitly requesting --fast-startup calls the configurator. */
static int shorten, trial;
static UITapGestureRecognizer *observer;
static __weak UIWindow *observed_window;

@interface W1InputObserver : NSObject <UIGestureRecognizerDelegate>
@end
@implementation W1InputObserver
- (BOOL)gestureRecognizer:(UIGestureRecognizer *)recognizer shouldReceiveTouch:(UITouch *)touch {
    W1("trial_input");
    return NO;  // Always decline, without reading coordinates or delaying the game.
}
- (void)changed:(NSNotification *)notification {
    W1("trial_changed");
}
@end
static W1InputObserver *watcher;

int w1_shorten_logos(void) { return shorten; }
int w1_needs_window(void) { return trial && !observer; }

void w1_configure_startup(void) {
    shorten = 1;
    const char *value = getenv("EXVKR_W1_TRIAL");
    unsigned batch, slot;
    char arm, extra;
    if (value && sscanf(value, "%9u-%2u-%c%c", &batch, &slot, &arm, &extra) == 3
            && batch > 0 && batch <= 999999999 && slot >= 1 && slot <= 14 && (arm == 'A' || arm == 'B')) {
        trial = 1;
        shorten = arm == 'B';
        w1_emit("trial", batch, slot, shorten);
        NSProcessInfo *info = NSProcessInfo.processInfo;
        w1_emit("trial_power", info.thermalState, info.lowPowerModeEnabled, 0);
        NSString *path = [NSBundle.mainBundle.privateFrameworksPath
                          stringByAppendingPathComponent:@"libexvkr_ios.dylib"];
        NSDictionary *file = [NSFileManager.defaultManager attributesOfItemAtPath:path error:nil];
        w1_emit("trial_image", file.fileSystemFileNumber, file.fileSize,
                (int64_t)file.fileModificationDate.timeIntervalSince1970);
        watcher = [W1InputObserver new];
        for (NSString *name in @[UIApplicationWillResignActiveNotification,
                                 UIApplicationDidEnterBackgroundNotification,
                                 NSProcessInfoThermalStateDidChangeNotification,
                                 NSProcessInfoPowerStateDidChangeNotification]) {
            [NSNotificationCenter.defaultCenter addObserver:watcher selector:@selector(changed:)
                                                      name:name object:nil];
        }
    }
    if (shorten) W1("fast_startup");
}

static void trial_environment(const char *tag) {
    NSProcessInfo *info = NSProcessInfo.processInfo;
    // The recognizer is on the window itself, not on a child view. Keep the
    // exact key window supplied by the frame callback for both observations.
    UIWindow *window = observed_window;
    BOOL active = window && observer.view == window && window.isKeyWindow && !window.hidden &&
                  UIApplication.sharedApplication.applicationState == UIApplicationStateActive;
    UIScreen *screen = window.windowScene.screen ?: window.screen;
    NSInteger cap = screen.maximumFramesPerSecond;
    w1_emit(tag, info.thermalState, info.lowPowerModeEnabled, active ? cap : 0);
    if (!active || cap <= 0) {
        w1_emit("trial_display_error", window != nil, observer.view == window, cap);
    }
}

void w1_watch_window(UIWindow *window) {
    if (!window.isKeyWindow || window.hidden || !NSThread.isMainThread ||
            UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
    observer = [[UITapGestureRecognizer alloc] initWithTarget:nil action:NULL];
    observer.delegate = watcher;
    observer.cancelsTouchesInView = NO;
    observer.delaysTouchesBegan = NO;
    observer.delaysTouchesEnded = NO;
    observed_window = window;
    [window addGestureRecognizer:observer];
    [NSNotificationCenter.defaultCenter addObserver:watcher selector:@selector(changed:)
                                              name:UIWindowDidResignKeyNotification object:window];
    trial_environment("trial_window");
}

static void finish_trial(void) {
    trial_environment("trial_title");
    [NSNotificationCenter.defaultCenter removeObserver:watcher];
    [observer.view removeGestureRecognizer:observer];
    observed_window = nil;
    observer = nil;
    watcher = nil;
    trial = 0;
}

void w1_forward(unsigned req, double timeout) {
    record_event(req, "forward", (int64_t)(timeout * 1000000), 0, 0);
    if (req == 7) w1_master_summary();
}

void w1_stop(unsigned req) {
    if (req) record_event(req, "stop", 0, 0, 0);
}

/* An existing Cocos callback returning is a frame proxy, not a display timestamp. */
void w1_milestone(unsigned flag) {
    if (__atomic_load_n(&seen, __ATOMIC_RELAXED) & flag) return;
    if (__atomic_fetch_or(&seen, flag, __ATOMIC_RELAXED) & flag) return;
    if (flag == W1_TITLE) W1("title_update");
    if (flag == W1_MENU) W1("menu_touch");
    if (flag == W1_HOME) W1("home_check");
    if (flag == W1_FOOTER) {
        W1("footer");
        w1_master_summary();
        w1_emit("thermal", NSProcessInfo.processInfo.thermalState, 0, 0);
    }
    __atomic_fetch_or(&pending, flag, __ATOMIC_RELEASE);
}

void w1_frame_done(void) {
    if (!__atomic_load_n(&pending, __ATOMIC_ACQUIRE)) return;
    unsigned flags = __atomic_exchange_n(&pending, 0, __ATOMIC_ACQ_REL);
    if (flags & W1_TITLE) {
        W1("title_frame");
        if (trial) finish_trial();
    }
    if (flags & W1_FOOTER) W1("footer_frame");
    if (flags & W1_MENU) W1("menu_frame");
    if (flags & W1_HOME) W1("home_frame");
}

static pthread_mutex_t master = PTHREAD_MUTEX_INITIALIZER;
static uint64_t first, last, total, calls;

void w1_master_done(uint64_t start) {
    uint64_t end = w1_now();
    pthread_mutex_lock(&master);
    if (!calls || start < first) first = start;
    if (end > last) last = end;
    total += end - start;
    ++calls;
    pthread_mutex_unlock(&master);
}

void w1_master_summary(void) {
    pthread_mutex_lock(&master);
    if (calls) {
        w1_emit("master", calls, total, last - first);
        w1_emit("master_bounds", first - epoch, last - epoch, calls);
    }
    pthread_mutex_unlock(&master);
}
