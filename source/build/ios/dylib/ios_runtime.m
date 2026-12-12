#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <WebKit/WebKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>
#import <pthread.h>
#import <stdarg.h>
#import <stdio.h>
#import <stdlib.h>
#import <string.h>
#include <unistd.h>
#import <fcntl.h>

#include "exvkr.h"
#include "speed_btn_assets.h"

static NSURL *exv_engine_base_url(void) {
    static NSURL *baseURL;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        NSString *s = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"ExvEngineURL"];
        if (![s isKindOfClass:[NSString class]] || s.length == 0) {
            s = @"http://127.0.0.1:18080";
        }
        baseURL = [NSURL URLWithString:s];
    });
    return baseURL;
}

static NSURLSession *exv_bypass_session(void) {
    static NSURLSession *session;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
        NSMutableArray<Class> *classes = [NSMutableArray array];
        Class protoCls = NSClassFromString(@"ExvURLProtocol");
        for (Class c in cfg.protocolClasses) {
            if (c != protoCls) [classes addObject:c];
        }
        cfg.protocolClasses = classes;
        cfg.timeoutIntervalForRequest = 30.0;
        cfg.timeoutIntervalForResource = 60.0;
        cfg.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
        session = [NSURLSession sessionWithConfiguration:cfg];
    });
    return session;
}

static dispatch_queue_t exv_log_queue(void) {
    static dispatch_queue_t q;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        q = dispatch_queue_create("com.exvius.ios.logq", DISPATCH_QUEUE_SERIAL);
    });
    return q;
}

static pthread_mutex_t g_log_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_log_fd = -1;
static int g_in_remote_log = 0;

void exvkr_ios_log(const char *fmt, ...) {
    char msg[1024];
    va_list ap;
    va_start(ap, fmt);
    if (fmt) {
        vsnprintf(msg, sizeof(msg), fmt, ap);
    } else {
        msg[0] = 0;
    }
    va_end(ap);

    @autoreleasepool {
        NSLog(@"[exvkr] %s", msg);

        pthread_mutex_lock(&g_log_lock);
        if (g_log_fd < 0) {
            NSString *docs = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;
            if (docs.length > 0) {
                [[NSFileManager defaultManager] createDirectoryAtPath:docs withIntermediateDirectories:YES attributes:nil error:nil];
                NSString *logPath = [docs stringByAppendingPathComponent:@"exvkr.log"];
                NSDictionary *attrs = [[NSFileManager defaultManager] attributesOfItemAtPath:logPath error:nil];
                int openFlags = O_WRONLY | O_CREAT | ((attrs && [attrs fileSize] > (2ULL * 1024ULL * 1024ULL)) ? O_TRUNC : O_APPEND);
                g_log_fd = open(logPath.UTF8String, openFlags, 0644);
            }
        }
        if (g_log_fd >= 0) {
            struct timespec ts;
            clock_gettime(CLOCK_REALTIME, &ts);
            dprintf(g_log_fd, "[%ld.%03ld] %s\n", (long)ts.tv_sec, ts.tv_nsec / 1000000L, msg);
        }
        pthread_mutex_unlock(&g_log_lock);

        BOOL allowRemoteLog = [[[NSBundle mainBundle] objectForInfoDictionaryKey:@"ExvRemoteLog"] boolValue];
        if (allowRemoteLog && !exvkr_ios_py_is_active() &&
            !__atomic_load_n(&g_in_remote_log, __ATOMIC_RELAXED)) {
            NSString *line = [NSString stringWithUTF8String:msg];
            if (line) {
                NSURL *url = [[exv_engine_base_url() URLByAppendingPathComponent:@"__log"] copy];
                NSData *body = [line dataUsingEncoding:NSUTF8StringEncoding];
                dispatch_async(exv_log_queue(), ^{
                    __atomic_store_n(&g_in_remote_log, 1, __ATOMIC_RELAXED);
                    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                                   timeoutInterval:2.0];
                    req.HTTPMethod = @"POST";
                    req.HTTPBody = body;
                    [req setValue:@"text/plain; charset=utf-8" forHTTPHeaderField:@"Content-Type"];
                    [req setValue:@"1" forHTTPHeaderField:@"X-Exv-Forwarded"];
                    [NSURLProtocol setProperty:@YES forKey:@"ExvHandled" inRequest:req];
                    NSURLSessionDataTask *task = [exv_bypass_session() dataTaskWithRequest:req
                                                                         completionHandler:^(NSData *d, NSURLResponse *r, NSError *e) {
                        (void)d; (void)r; (void)e;
                        __atomic_store_n(&g_in_remote_log, 0, __ATOMIC_RELAXED);
                    }];
                    [task resume];
                });
            }
        }
    }
}

static void exv_copy_seed_tree(NSString *srcDir, NSString *dstDir, BOOL onlyIfMissing, BOOL preserveInstalledTrees) {
    NSFileManager *fm = [NSFileManager defaultManager];
    [fm createDirectoryAtPath:dstDir withIntermediateDirectories:YES attributes:nil error:nil];
    NSArray<NSString *> *items = [fm contentsOfDirectoryAtPath:srcDir error:nil];
    for (NSString *item in items) {
        NSString *s = [srcDir stringByAppendingPathComponent:item];
        NSString *d = [dstDir stringByAppendingPathComponent:item];
        BOOL isDir = NO;
        if (![fm fileExistsAtPath:s isDirectory:&isDir]) continue;
        if (isDir) {
            BOOL childOnly = onlyIfMissing || (preserveInstalledTrees && ([item isEqualToString:@"ui_ko"] || [item isEqualToString:@"data"]));
            exv_copy_seed_tree(s, d, childOnly, preserveInstalledTrees);
        } else {
            NSDictionary *sa = [fm attributesOfItemAtPath:s error:nil];
            NSDictionary *da = [fm attributesOfItemAtPath:d error:nil];
            if (onlyIfMissing && da) {
                continue;
            }
            if (sa && da && [sa fileSize] == [da fileSize]) {
                continue;
            }
            if (da) {
                [fm removeItemAtPath:d error:nil];
            }
            [fm copyItemAtPath:s toPath:d error:nil];
        }
    }
}

const char *exvkr_ios_files_dir(void) {
    static char g_dir[512];
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        @autoreleasepool {
            NSFileManager *fm = [NSFileManager defaultManager];
            NSString *appSup = NSSearchPathForDirectoriesInDomains(NSApplicationSupportDirectory, NSUserDomainMask, YES).firstObject;
            NSString *lapis = [appSup stringByAppendingPathComponent:@"Lapis"];
            NSString *exvius = [lapis stringByAppendingPathComponent:@"exvius"];
            [fm createDirectoryAtPath:[lapis stringByAppendingPathComponent:@"ffbe/mst"] withIntermediateDirectories:YES attributes:nil error:nil];
            [fm createDirectoryAtPath:[lapis stringByAppendingPathComponent:@"ffbe/flat"] withIntermediateDirectories:YES attributes:nil error:nil];
            [fm createDirectoryAtPath:[exvius stringByAppendingPathComponent:@"ui_ko"] withIntermediateDirectories:YES attributes:nil error:nil];
            [fm createDirectoryAtPath:[exvius stringByAppendingPathComponent:@"state"] withIntermediateDirectories:YES attributes:nil error:nil];

            BOOL hasInstalled = [fm fileExistsAtPath:[exvius stringByAppendingPathComponent:@"data/installed.json"]];
            NSString *bundleVer = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"0";
            NSString *seedStampPath = [exvius stringByAppendingPathComponent:@".seed_version"];
            NSString *prevStamp = [NSString stringWithContentsOfFile:seedStampPath encoding:NSUTF8StringEncoding error:nil];
            BOOL seedSynced = hasInstalled && [prevStamp isEqualToString:[NSString stringWithFormat:@"%@", bundleVer]];

            if (!seedSynced) {
                NSString *seedDir = [[NSBundle mainBundle] pathForResource:@"exvius_seed" ofType:nil];
                if (seedDir.length > 0) {
                    exv_copy_seed_tree(seedDir, exvius, NO, hasInstalled);
                }

                // Sync bundled Korean CPK overrides from $APP/ios/cpk/*.cpk into <Lapis>/ and <Lapis>/ffbe/flat/
                NSString *bundleCpkDir = [[[NSBundle mainBundle] bundlePath] stringByAppendingPathComponent:@"ios/cpk"];
                NSArray<NSString *> *bundleCpks = [fm contentsOfDirectoryAtPath:bundleCpkDir error:nil];
                NSString *flatDir = [lapis stringByAppendingPathComponent:@"ffbe/flat"];
                for (NSString *item in bundleCpks) {
                    if (![item.pathExtension.lowercaseString isEqualToString:@"cpk"]) continue;
                    NSString *src = [bundleCpkDir stringByAppendingPathComponent:item];
                    NSDictionary *sa = [fm attributesOfItemAtPath:src error:nil];
                    if (!sa) continue;
                    unsigned long long srcSize = [sa fileSize];
                    for (NSString *dstDir in @[lapis, flatDir]) {
                        NSString *dst = [dstDir stringByAppendingPathComponent:item];
                        NSDictionary *da = [fm attributesOfItemAtPath:dst error:nil];
                        if (hasInstalled && da) continue;
                        if (!da || [da fileSize] != srcSize) {
                            if (da) {
                                [fm removeItemAtPath:dst error:nil];
                            }
                            [fm copyItemAtPath:src toPath:dst error:nil];
                        }
                    }
                }
                if (hasInstalled) {
                    [[NSString stringWithFormat:@"%@", bundleVer] writeToFile:seedStampPath
                                                                     atomically:YES
                                                                       encoding:NSUTF8StringEncoding
                                                                          error:nil];
                }
            }

            NSString *withSlash = [lapis hasSuffix:@"/"] ? lapis : [lapis stringByAppendingString:@"/"];
            snprintf(g_dir, sizeof(g_dir), "%s", withSlash.UTF8String);
        }
    });
    return g_dir;
}

char *exvkr_ios_bridge(const char *method, int nargs, const char *const *args) {
    if (!method || nargs < 0 || (nargs > 0 && !args)) return NULL;
    char *pyOut = exvkr_ios_py_bridge(method, nargs, args);
    if (pyOut || exvkr_ios_py_is_active()) {
        return pyOut;
    }
    __block char *out = NULL;
    @autoreleasepool {
        NSMutableArray<NSString *> *arr = [NSMutableArray arrayWithCapacity:(NSUInteger)nargs];
        for (int i = 0; i < nargs; i++) {
            NSString *s = args[i] ? [NSString stringWithUTF8String:args[i]] : @"";
            [arr addObject:(s ?: @"")];
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:@{@"args": arr} options:0 error:nil];
        if (!json) return NULL;
        NSURL *url = [[exv_engine_base_url() URLByAppendingPathComponent:@"__bridge"]
                      URLByAppendingPathComponent:[NSString stringWithUTF8String:method]];
        NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                           cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                       timeoutInterval:15.0];
        req.HTTPMethod = @"POST";
        req.HTTPBody = json;
        [req setValue:@"application/json; charset=utf-8" forHTTPHeaderField:@"Content-Type"];
        [req setValue:@"1" forHTTPHeaderField:@"X-Exv-Forwarded"];
        [NSURLProtocol setProperty:@YES forKey:@"ExvHandled" inRequest:req];

        dispatch_semaphore_t sem = dispatch_semaphore_create(0);
        [[exv_bypass_session() dataTaskWithRequest:req
                                 completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
            if (!err && [resp isKindOfClass:[NSHTTPURLResponse class]] &&
                ((NSHTTPURLResponse *)resp).statusCode == 200 && data) {
                NSString *text = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
                if (text) out = strdup(text.UTF8String);
            }
            dispatch_semaphore_signal(sem);
        }] resume];
        dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC));
    }
    return out;
}

static unsigned g_res_fetch_logs = 0;
static unsigned g_dl_files_done = 0;
static uint64_t g_dl_bytes_done = 0;
static uint64_t g_dl_gen = 0;
static int g_dl_active = 0;

static UIView *g_hud_box = nil;
static UILabel *g_hud_title = nil;
static UILabel *g_hud_detail = nil;
static UIProgressView *g_hud_bar = nil;

static UIWindow *exv_active_window(void) {
#if defined(__IPHONE_13_0)
    if (@available(iOS 13.0, *)) {
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:[UIWindowScene class]]) continue;
            UIWindowScene *ws = (UIWindowScene *)scene;
            if (ws.activationState != UISceneActivationStateForegroundActive &&
                ws.activationState != UISceneActivationStateForegroundInactive) {
                continue;
            }
            for (UIWindow *w in ws.windows) {
                if (w.isKeyWindow) return w;
            }
            if (ws.windows.firstObject) return ws.windows.firstObject;
        }
    }
#endif
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    UIWindow *kw = UIApplication.sharedApplication.keyWindow;
    if (kw) return kw;
    return UIApplication.sharedApplication.windows.firstObject;
#pragma clang diagnostic pop
}

static void exv_hud_update_on_main(NSString *detailText) {
    UIWindow *win = exv_active_window();
    if (!win) return;
    CGSize sz = win.bounds.size;
    CGFloat w = sz.width > 40.0 ? MIN(sz.width - 40.0, 340.0) : 280.0;
    CGFloat h = 92.0;
    CGFloat x = (sz.width - w) * 0.5;
    CGFloat y = sz.height - h - 72.0;
    if (y < 40.0) y = (sz.height - h) * 0.5;

    if (!g_hud_box) {
        g_hud_box = [[UIView alloc] initWithFrame:CGRectMake(x, y, w, h)];
        g_hud_box.backgroundColor = [UIColor colorWithWhite:0.06 alpha:0.86];
        g_hud_box.layer.cornerRadius = 12.0;
        g_hud_box.layer.borderWidth = 1.0;
        g_hud_box.layer.borderColor = [UIColor colorWithWhite:1.0 alpha:0.25].CGColor;
        g_hud_box.userInteractionEnabled = NO;

        g_hud_title = [[UILabel alloc] initWithFrame:CGRectMake(14.0, 12.0, w - 28.0, 22.0)];
        g_hud_title.font = [UIFont boldSystemFontOfSize:13.5];
        g_hud_title.textColor = [UIColor whiteColor];
        g_hud_title.textAlignment = NSTextAlignmentCenter;
        [g_hud_box addSubview:g_hud_title];

        g_hud_bar = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleDefault];
        g_hud_bar.frame = CGRectMake(16.0, 44.0, w - 32.0, 4.0);
        g_hud_bar.progressTintColor = [UIColor colorWithRed:0.25 green:0.78 blue:1.0 alpha:1.0];
        g_hud_bar.trackTintColor = [UIColor colorWithWhite:1.0 alpha:0.22];
        [g_hud_box addSubview:g_hud_bar];

        g_hud_detail = [[UILabel alloc] initWithFrame:CGRectMake(14.0, 56.0, w - 28.0, 20.0)];
        g_hud_detail.font = [UIFont systemFontOfSize:11.0];
        g_hud_detail.textColor = [UIColor colorWithWhite:0.82 alpha:1.0];
        g_hud_detail.textAlignment = NSTextAlignmentCenter;
        g_hud_detail.lineBreakMode = NSLineBreakByTruncatingMiddle;
        [g_hud_box addSubview:g_hud_detail];
    } else {
        g_hud_box.frame = CGRectMake(x, y, w, h);
        g_hud_title.frame = CGRectMake(14.0, 12.0, w - 28.0, 22.0);
        g_hud_bar.frame = CGRectMake(16.0, 44.0, w - 32.0, 4.0);
        g_hud_detail.frame = CGRectMake(14.0, 56.0, w - 28.0, 20.0);
    }

    if (g_hud_box.superview != win) {
        [win addSubview:g_hud_box];
    }
    [win bringSubviewToFront:g_hud_box];
    g_hud_box.hidden = NO;

    unsigned doneCount = __atomic_load_n(&g_dl_files_done, __ATOMIC_RELAXED);
    uint64_t doneBytes = __atomic_load_n(&g_dl_bytes_done, __ATOMIC_RELAXED);
    g_hud_title.text = [NSString stringWithFormat:@"게임 데이터 다운로드 중... (%u개 / %.1f MB)",
                        doneCount, (double)doneBytes / (1024.0 * 1024.0)];
    g_hud_bar.progress = (float)(doneCount % 100) / 100.0f;
    if (detailText.length > 0) {
        g_hud_detail.text = detailText;
    }
    [g_hud_box setNeedsLayout];
    [g_hud_box layoutIfNeeded];
    [CATransaction flush];
}

static void exv_hud_show(NSString *detailText) {
    if ([NSThread isMainThread]) {
        exv_hud_update_on_main(detailText);
    } else {
        NSString *copy = [detailText copy];
        dispatch_async(dispatch_get_main_queue(), ^{
            exv_hud_update_on_main(copy);
        });
    }
}

static void exv_hud_schedule_hide(uint64_t expectedGen) {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.4 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        if (__atomic_load_n(&g_dl_gen, __ATOMIC_RELAXED) == expectedGen &&
            __atomic_load_n(&g_dl_active, __ATOMIC_RELAXED) == 0 &&
            g_hud_box) {
            g_hud_box.hidden = YES;
        }
    });
}

int exvkr_ios_fetch_resource(const char *rel, const char *dst_path) {
    if (!rel || !rel[0] || !dst_path || !dst_path[0]) return 0;

    // Do not start the embedded Python engine before the updater has finished downloading/installing data.
    // Background callers may block until the updater is ready; the main thread must never block (the updater
    // UI runs there), so it safely misses instead of deadlocking the download screen.
    if (!exvkr_ios_updater_is_ready()) {
        if ([NSThread isMainThread]) {
            static unsigned g_res_defer_logs = 0;
            unsigned n = __atomic_add_fetch(&g_res_defer_logs, 1, __ATOMIC_RELAXED);
            if (n <= 8) {
                exvkr_ios_log("IOS_RES_FETCH defer (updater not ready, main thread) rel=%s", rel);
            }
            return 0;
        }
        exvkr_ios_updater_wait_until_ready();
    }

    __block int ok = 0;
    @autoreleasepool {
        NSString *relStr = [NSString stringWithUTF8String:rel];
        NSString *dstStr = [NSString stringWithUTF8String:dst_path];
        if (!relStr || !dstStr) return 0;

        while ([relStr hasPrefix:@"/"]) {
            relStr = [relStr substringFromIndex:1];
        }

        int pyStatus = 0;
        NSDictionary *pyHeaders = nil;
        NSData *pyBody = nil;
        NSString *resPath = [NSString stringWithFormat:@"/lapis/resource/%@", relStr];
        if (exvkr_ios_py_handle_http(@"GET", resPath, @{}, nil, &pyStatus, &pyHeaders, &pyBody)) {
            if (pyStatus == 200 && pyBody.length > 0) {
                NSString *parent = [dstStr stringByDeletingLastPathComponent];
                NSFileManager *fm = [NSFileManager defaultManager];
                [fm createDirectoryAtPath:parent withIntermediateDirectories:YES attributes:nil error:nil];
                if ([pyBody writeToFile:dstStr options:NSDataWritingAtomic error:nil]) {
                    ok = 1;
                    unsigned n = __atomic_add_fetch(&g_res_fetch_logs, 1, __ATOMIC_RELAXED);
                    if (n <= 32 || (n % 25) == 0) {
                        exvkr_ios_log("IOS_RES_FETCH ok (py) rel=%s (%lu B) total=%u",
                                      rel, (unsigned long)pyBody.length, n);
                    }
                }
            } else {
                unsigned n = __atomic_add_fetch(&g_res_fetch_logs, 1, __ATOMIC_RELAXED);
                if (n <= 32) {
                    exvkr_ios_log("IOS_RES_FETCH miss (py) status=%d rel=%s", pyStatus, rel);
                }
            }
            return ok;
        }

        NSString *baseStr = exv_engine_base_url().absoluteString;
        while ([baseStr hasSuffix:@"/"]) {
            baseStr = [baseStr substringToIndex:baseStr.length - 1];
        }
        NSURL *url = [NSURL URLWithString:[NSString stringWithFormat:@"%@/lapis/resource/%@", baseStr, relStr]];
        if (!url) return 0;

        __atomic_add_fetch(&g_dl_active, 1, __ATOMIC_RELAXED);
        __atomic_add_fetch(&g_dl_gen, 1, __ATOMIC_RELAXED);
        exv_hud_show([NSString stringWithFormat:@"수신 중: %@", relStr]);

        NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                           cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                       timeoutInterval:60.0];
        req.HTTPMethod = @"GET";
        [req setValue:@"1" forHTTPHeaderField:@"X-Exv-Forwarded"];
        [NSURLProtocol setProperty:@YES forKey:@"ExvHandled" inRequest:req];

        dispatch_semaphore_t sem = dispatch_semaphore_create(0);
        [[exv_bypass_session() dataTaskWithRequest:req
                                 completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
            NSInteger status = [resp isKindOfClass:[NSHTTPURLResponse class]]
                                   ? ((NSHTTPURLResponse *)resp).statusCode
                                   : 0;
            if (!err && status == 200 && data.length > 0) {
                NSString *parent = [dstStr stringByDeletingLastPathComponent];
                NSFileManager *fm = [NSFileManager defaultManager];
                [fm createDirectoryAtPath:parent withIntermediateDirectories:YES attributes:nil error:nil];
                if ([data writeToFile:dstStr options:NSDataWritingAtomic error:nil]) {
                    ok = 1;
                    __atomic_add_fetch(&g_dl_files_done, 1, __ATOMIC_RELAXED);
                    __atomic_add_fetch(&g_dl_bytes_done, (uint64_t)data.length, __ATOMIC_RELAXED);
                    unsigned n = __atomic_add_fetch(&g_res_fetch_logs, 1, __ATOMIC_RELAXED);
                    if (n <= 32 || (n % 25) == 0) {
                        exvkr_ios_log("IOS_RES_FETCH ok rel=%s (%lu B) total=%u", rel, (unsigned long)data.length, n);
                    }
                }
            } else {
                unsigned n = __atomic_add_fetch(&g_res_fetch_logs, 1, __ATOMIC_RELAXED);
                if (n <= 32) {
                    exvkr_ios_log("IOS_RES_FETCH miss status=%ld rel=%s", (long)status, rel);
                }
            }
            dispatch_semaphore_signal(sem);
        }] resume];

        dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 60 * NSEC_PER_SEC));

        if (ok) {
            exv_hud_show([NSString stringWithFormat:@"완료: %@", relStr]);
        }
        uint64_t endGen = __atomic_add_fetch(&g_dl_gen, 1, __ATOMIC_RELAXED);
        if (__atomic_sub_fetch(&g_dl_active, 1, __ATOMIC_RELAXED) <= 0) {
            exv_hud_schedule_hide(endGen);
        }
    }
    return ok;
}

@interface ExvURLProtocol : NSURLProtocol
@property (nonatomic, strong) NSURLSessionDataTask *dataTask;
@property (nonatomic, assign) BOOL exvCancelled;
@end

static unsigned g_http_logs = 0;

@implementation ExvURLProtocol

+ (BOOL)canInitWithRequest:(NSURLRequest *)request {
    if ([NSURLProtocol propertyForKey:@"ExvHandled" inRequest:request]) return NO;
    if ([request valueForHTTPHeaderField:@"X-Exv-Forwarded"]) return NO;
    NSURL *url = request.URL;
    NSString *scheme = url.scheme.lowercaseString;
    if (![scheme isEqualToString:@"http"] && ![scheme isEqualToString:@"https"]) return NO;
    NSString *host = url.host.lowercaseString;
    if (!host) return NO;
    if ([host isEqualToString:@"exvius.com"] || [host hasSuffix:@".exvius.com"] ||
        [host isEqualToString:@"square-enix.com"] || [host hasSuffix:@".square-enix.com"]) {
        return YES;
    }
    return NO;
}

+ (NSURLRequest *)canonicalRequestForRequest:(NSURLRequest *)request {
    return request;
}

static NSData *exv_read_request_body(NSURLRequest *request) {
    if (request.HTTPBody) return request.HTTPBody;
    NSInputStream *stream = request.HTTPBodyStream;
    if (!stream) return nil;
    NSMutableData *data = [NSMutableData data];
    uint8_t buf[8192];
    [stream open];
    while ([stream hasBytesAvailable]) {
        NSInteger n = [stream read:buf maxLength:sizeof(buf)];
        if (n <= 0) break;
        [data appendBytes:buf length:(NSUInteger)n];
    }
    [stream close];
    return data;
}

- (void)exv_beginForwardRequest:(NSMutableURLRequest *)mut origURL:(NSURL *)origURL reqNum:(unsigned)n {
    @synchronized (self) {
        if (self.exvCancelled) return;
    }
    __weak typeof(self) weakSelf = self;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        ExvURLProtocol *pySelf = weakSelf;
        if (!pySelf) return;
        @synchronized (pySelf) {
            if (pySelf.exvCancelled) return;
        }

        NSURLComponents *origComp = [NSURLComponents componentsWithURL:origURL resolvingAgainstBaseURL:NO];
        NSString *p = origComp.percentEncodedPath;
        if (p.length == 0) p = @"/";
        NSString *q = origComp.percentEncodedQuery;
        NSString *pathAndQuery = (q.length > 0) ? [NSString stringWithFormat:@"%@?%@", p, q] : p;

        int pyStatus = 0;
        NSDictionary *pyHeaders = nil;
        NSData *pyBody = nil;
        if (exvkr_ios_py_handle_http(mut.HTTPMethod ?: @"GET", pathAndQuery,
                                     mut.allHTTPHeaderFields, mut.HTTPBody,
                                     &pyStatus, &pyHeaders, &pyBody)) {
            @synchronized (pySelf) {
                if (pySelf.exvCancelled) return;
                if (n <= 40) {
                    exvkr_ios_log("HTTP_PY #%u status=%d len=%lu %s", n, pyStatus,
                                  (unsigned long)pyBody.length, origURL.path.UTF8String);
                }
                NSHTTPURLResponse *fixed = [[NSHTTPURLResponse alloc] initWithURL:origURL
                                                                       statusCode:(NSInteger)pyStatus
                                                                      HTTPVersion:@"HTTP/1.1"
                                                                     headerFields:pyHeaders ?: @{}];
                [pySelf.client URLProtocol:pySelf didReceiveResponse:fixed cacheStoragePolicy:NSURLCacheStorageNotAllowed];
                if (pyBody.length > 0) {
                    [pySelf.client URLProtocol:pySelf didLoadData:pyBody];
                }
                [pySelf.client URLProtocolDidFinishLoading:pySelf];
            }
            return;
        }

        @synchronized (pySelf) {
            if (pySelf.exvCancelled) return;
            NSURLSession *sess = exv_bypass_session();
            pySelf.dataTask = [sess dataTaskWithRequest:mut completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
                if (err) {
                    exvkr_ios_log("HTTP_ERR %s : %s", origURL.path.UTF8String, err.localizedDescription.UTF8String);
                    [pySelf.client URLProtocol:pySelf didFailWithError:err];
                    return;
                }
                if ([resp isKindOfClass:[NSHTTPURLResponse class]]) {
                    NSHTTPURLResponse *hr = (NSHTTPURLResponse *)resp;
                    if (n <= 40) {
                        exvkr_ios_log("HTTP_RSP #%u status=%ld len=%lu %s", n, (long)hr.statusCode,
                                      (unsigned long)data.length, origURL.path.UTF8String);
                    }
                    NSHTTPURLResponse *fixed = [[NSHTTPURLResponse alloc] initWithURL:origURL
                                                                           statusCode:hr.statusCode
                                                                          HTTPVersion:@"HTTP/1.1"
                                                                         headerFields:hr.allHeaderFields];
                    [pySelf.client URLProtocol:pySelf didReceiveResponse:fixed cacheStoragePolicy:NSURLCacheStorageNotAllowed];
                } else if (resp) {
                    [pySelf.client URLProtocol:pySelf didReceiveResponse:resp cacheStoragePolicy:NSURLCacheStorageNotAllowed];
                }
                if (data.length > 0) {
                    [pySelf.client URLProtocol:pySelf didLoadData:data];
                }
                [pySelf.client URLProtocolDidFinishLoading:pySelf];
            }];
            [pySelf.dataTask resume];
        }
    });
}

- (void)startLoading {
    NSURL *origURL = self.request.URL;
    NSURL *engineURL = exv_engine_base_url();
    NSURLComponents *comp = [NSURLComponents componentsWithURL:origURL resolvingAgainstBaseURL:NO];
    comp.scheme = engineURL.scheme;
    comp.host = engineURL.host;
    comp.port = engineURL.port;
    NSURL *fwdURL = comp.URL;

    NSMutableURLRequest *mut = [self.request mutableCopy];
    mut.URL = fwdURL;
    mut.HTTPBody = exv_read_request_body(self.request);
    [mut setValue:origURL.absoluteString forHTTPHeaderField:@"X-Exv-Orig-URL"];
    [mut setValue:@"1" forHTTPHeaderField:@"X-Exv-Forwarded"];
    [NSURLProtocol setProperty:@YES forKey:@"ExvHandled" inRequest:mut];

    unsigned n = __atomic_add_fetch(&g_http_logs, 1, __ATOMIC_RELAXED);
    if (n <= 40) {
        exvkr_ios_log("HTTP_FWD #%u %s %s -> %s", n,
                      (mut.HTTPMethod ?: @"GET").UTF8String,
                      origURL.absoluteString.UTF8String,
                      fwdURL.absoluteString.UTF8String);
    }

    if (exvkr_ios_updater_is_ready()) {
        [self exv_beginForwardRequest:mut origURL:origURL reqNum:n];
        return;
    }

    __weak typeof(self) weakSelf = self;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        exvkr_ios_updater_wait_until_ready();
        ExvURLProtocol *strongSelf = weakSelf;
        if (!strongSelf) return;
        [strongSelf exv_beginForwardRequest:mut origURL:origURL reqNum:n];
    });
}

- (void)stopLoading {
    @synchronized (self) {
        self.exvCancelled = YES;
        [self.dataTask cancel];
        self.dataTask = nil;
    }
}

@end

// Swizzle NSURLSessionConfiguration + NSURLSession so NSURLSession also routes through ExvURLProtocol.
static NSURLSessionConfiguration *exv_inject_protocol(NSURLSessionConfiguration *cfg) {
    if (!cfg) return cfg;
    Class cls = [ExvURLProtocol class];
    NSArray<Class> *existing = cfg.protocolClasses;
    if (![existing containsObject:cls]) {
        NSMutableArray<Class> *updated = [NSMutableArray arrayWithObject:cls];
        if (existing) [updated addObjectsFromArray:existing];
        cfg.protocolClasses = updated;
    }
    return cfg;
}

static IMP orig_defaultSessionConfig;
static IMP orig_ephemeralSessionConfig;
static IMP orig_sessionWithConfig;
static IMP orig_sessionWithConfigDelegate;

static NSURLSessionConfiguration *swz_defaultSessionConfig(id self, SEL _cmd) {
    NSURLSessionConfiguration *cfg = ((NSURLSessionConfiguration *(*)(id, SEL))orig_defaultSessionConfig)(self, _cmd);
    return exv_inject_protocol(cfg);
}

static NSURLSessionConfiguration *swz_ephemeralSessionConfig(id self, SEL _cmd) {
    NSURLSessionConfiguration *cfg = ((NSURLSessionConfiguration *(*)(id, SEL))orig_ephemeralSessionConfig)(self, _cmd);
    return exv_inject_protocol(cfg);
}

static NSURLSession *swz_sessionWithConfig(id self, SEL _cmd, NSURLSessionConfiguration *cfg) {
    if (cfg && cfg.identifier == nil && !cfg.HTTPAdditionalHeaders[@"X-Exv-Bypass"]) {
        exv_inject_protocol(cfg);
    }
    return ((NSURLSession *(*)(id, SEL, NSURLSessionConfiguration *))orig_sessionWithConfig)(self, _cmd, cfg);
}

static NSURLSession *swz_sessionWithConfigDelegate(id self, SEL _cmd, NSURLSessionConfiguration *cfg,
                                                   id delegate, NSOperationQueue *queue) {
    if (cfg && cfg.identifier == nil && !cfg.HTTPAdditionalHeaders[@"X-Exv-Bypass"]) {
        exv_inject_protocol(cfg);
    }
    return ((NSURLSession *(*)(id, SEL, NSURLSessionConfiguration *, id, NSOperationQueue *))
            orig_sessionWithConfigDelegate)(self, _cmd, cfg, delegate, queue);
}

static IMP orig_wkLoadRequest;

static void exv_parse_content_type(NSDictionary *headers, NSString **outMime, NSString **outCharset) {
    NSString *mime = @"text/html";
    NSString *charset = @"utf-8";
    NSString *raw = nil;
    for (id k in headers) {
        if ([k isKindOfClass:[NSString class]] &&
            [(NSString *)k caseInsensitiveCompare:@"Content-Type"] == NSOrderedSame) {
            id v = headers[k];
            if ([v isKindOfClass:[NSString class]]) raw = (NSString *)v;
            break;
        }
    }
    if (raw.length > 0) {
        NSArray<NSString *> *parts = [raw componentsSeparatedByString:@";"];
        NSString *first = [parts.firstObject stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        if (first.length > 0) mime = first;
        for (NSUInteger i = 1; i < parts.count; i++) {
            NSString *part = [parts[i] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
            if ([[part lowercaseString] hasPrefix:@"charset="]) {
                NSString *cs = [[part substringFromIndex:8] stringByTrimmingCharactersInSet:
                                [NSCharacterSet characterSetWithCharactersInString:@"\"' \t\r\n"]];
                if (cs.length > 0) charset = cs;
            }
        }
    }
    *outMime = mime;
    *outCharset = charset;
}

static WKNavigation *swz_wkLoadRequest(WKWebView *self, SEL _cmd, NSURLRequest *request) {
    NSURL *origURL = request.URL;
    NSString *scheme = origURL.scheme.lowercaseString;
    NSString *host = origURL.host.lowercaseString;
    if (origURL && ([scheme isEqualToString:@"http"] || [scheme isEqualToString:@"https"]) &&
        host && ([host isEqualToString:@"exvius.com"] || [host hasSuffix:@".exvius.com"] ||
                 [host isEqualToString:@"square-enix.com"] || [host hasSuffix:@".square-enix.com"])) {
        NSURLComponents *comp = [NSURLComponents componentsWithURL:origURL resolvingAgainstBaseURL:NO];
        NSString *p = comp.percentEncodedPath;
        if (p.length == 0) p = @"/";
        NSString *q = comp.percentEncodedQuery;
        NSString *pathAndQuery = (q.length > 0) ? [NSString stringWithFormat:@"%@?%@", p, q] : p;
        NSString *method = request.HTTPMethod ?: @"GET";
        NSDictionary *headers = [request.allHTTPHeaderFields copy] ?: @{};
        NSData *reqBody = exv_read_request_body(request);
        NSURLRequest *reqCopy = [request copy];
        __weak WKWebView *weakWeb = self;

        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            exvkr_ios_updater_wait_until_ready();
            int pyStatus = 0;
            NSDictionary *pyHeaders = nil;
            NSData *pyBody = nil;
            BOOL handled = exvkr_ios_py_handle_http(method, pathAndQuery, headers, reqBody,
                                                    &pyStatus, &pyHeaders, &pyBody);
            dispatch_async(dispatch_get_main_queue(), ^{
                WKWebView *strongWeb = weakWeb;
                if (!strongWeb) return;
                if (handled && pyStatus >= 200 && pyStatus < 300 && pyBody.length > 0) {
                    NSString *mime = nil, *charset = nil;
                    exv_parse_content_type(pyHeaders, &mime, &charset);
                    exvkr_ios_log("WKWEBVIEW_PY status=%d mime=%s len=%lu %s", pyStatus,
                                  mime.UTF8String, (unsigned long)pyBody.length, pathAndQuery.UTF8String);
                    [strongWeb loadData:pyBody MIMEType:mime characterEncodingName:charset baseURL:origURL];
                } else {
                    ((WKNavigation *(*)(id, SEL, NSURLRequest *))orig_wkLoadRequest)(strongWeb, _cmd, reqCopy);
                }
            });
        });
        return nil;
    }
    return ((WKNavigation *(*)(id, SEL, NSURLRequest *))orig_wkLoadRequest)(self, _cmd, request);
}

static IMP orig_doCaller = NULL;
static BOOL s_paused_for_updater = NO;
static unsigned g_docaller_paused_frames = 0;

static void swz_doCaller(id self, SEL _cmd, id sender) {
    if (!exvkr_ios_updater_is_ready()) {
        if (!s_paused_for_updater) {
            s_paused_for_updater = YES;
            g_docaller_paused_frames = 0;
            exvkr_ios_log("CCDirectorCaller doCaller: paused (waiting for updater)");
        }
        g_docaller_paused_frames++;
        return;
    }
    if (s_paused_for_updater) {
        s_paused_for_updater = NO;
        SEL initSel = NSSelectorFromString(@"initLastDisplayTime");
        if (initSel && [self respondsToSelector:initSel]) {
            IMP initImp = [self methodForSelector:initSel];
            if (initImp) {
                ((void (*)(id, SEL))initImp)(self, initSel);
            }
        }
        exvkr_ios_log("CCDirectorCaller doCaller: resumed after %u paused frames", g_docaller_paused_frames);
    }
    if (orig_doCaller) {
        ((void (*)(id, SEL, id))orig_doCaller)(self, _cmd, sender);
    }
}

static void exvkr_ios_apply_pending_resume_clear(void) {
    @try {
        NSFileManager *fm = [NSFileManager defaultManager];
        NSString *appSup = NSSearchPathForDirectoriesInDomains(NSApplicationSupportDirectory, NSUserDomainMask, YES).firstObject;
        NSString *lapis = [appSup stringByAppendingPathComponent:@"Lapis"];
        NSString *exvius = [lapis stringByAppendingPathComponent:@"exvius"];
        NSString *stateDir = [exvius stringByAppendingPathComponent:@"state"];
        NSString *markerPath = [stateDir stringByAppendingPathComponent:@"local_fail_pending.json"];
        NSData *markerData = [NSData dataWithContentsOfFile:markerPath];
        if (!markerData) return;
        NSDictionary *pending = [NSJSONSerialization JSONObjectWithData:markerData options:0 error:nil];
        if (![pending isKindOfClass:[NSDictionary class]]) return;
        NSData *indexData = [NSData dataWithContentsOfFile:[[stateDir stringByAppendingPathComponent:@"accounts"] stringByAppendingPathComponent:@"index.json"]];
        NSDictionary *index = indexData ? [NSJSONSerialization JSONObjectWithData:indexData options:0 error:nil] : nil;
        id slotObj = [index isKindOfClass:[NSDictionary class]] ? index[@"active_id"] : nil;
        NSString *slot = [slotObj isKindOfClass:[NSString class]] ? slotObj : @"";
        id stampObj = pending[slot];
        if (!stampObj) return;
        BOOL expired = YES;
        if ([stampObj isKindOfClass:[NSNumber class]]) {
            double age = [[NSDate date] timeIntervalSince1970] - [stampObj doubleValue];
            expired = age < 0 || age > 1800;
        }
        NSArray<NSString *> *names = @[@"SuspendFieldMission", @"SuspendFieldMissionBattle", @"SuspendFieldMissionBattleReady",
                                       @"SuspendWaveMission", @"SuspendWaveMissionReady", @"SuspendColosseum", @"SuspendTown", @"MissionRepeat"];
        if (!expired) {
            for (NSString *base in @[lapis, exvius]) {
                for (NSString *name in names) {
                    [fm removeItemAtPath:[base stringByAppendingPathComponent:name] error:nil];
                }
            }
            NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
            [ud setObject:@"" forKey:@"keyplaying_map_event"];
            [ud setObject:@"" forKey:@"playing_map_event"];
            [ud synchronize];
        }
        NSMutableDictionary *rest = [pending mutableCopy];
        [rest removeObjectForKey:slot];
        if (rest.count == 0) {
            [fm removeItemAtPath:markerPath error:nil];
        } else {
            NSData *out = [NSJSONSerialization dataWithJSONObject:rest options:0 error:nil];
            if (out) [out writeToFile:markerPath atomically:YES];
        }
    } @catch (NSException *e) {
    }
}

__attribute__((constructor(101))) static void exvkr_ios_runtime_init(void) {
    @autoreleasepool {
        exvkr_ios_apply_pending_resume_clear();
        [NSURLProtocol registerClass:[ExvURLProtocol class]];

        // Initialize bypass session before swizzling default/ephemeral session configurations
        (void)exv_bypass_session();

        Class cfgMeta = object_getClass([NSURLSessionConfiguration class]);
        Method m1 = class_getClassMethod([NSURLSessionConfiguration class], @selector(defaultSessionConfiguration));
        if (m1) {
            orig_defaultSessionConfig = method_setImplementation(m1, (IMP)swz_defaultSessionConfig);
        }
        Method m2 = class_getClassMethod([NSURLSessionConfiguration class], @selector(ephemeralSessionConfiguration));
        if (m2) {
            orig_ephemeralSessionConfig = method_setImplementation(m2, (IMP)swz_ephemeralSessionConfig);
        }
        (void)cfgMeta;

        Method m3 = class_getClassMethod([NSURLSession class], @selector(sessionWithConfiguration:));
        if (m3) {
            orig_sessionWithConfig = method_setImplementation(m3, (IMP)swz_sessionWithConfig);
        }
        Method m4 = class_getClassMethod([NSURLSession class], @selector(sessionWithConfiguration:delegate:delegateQueue:));
        if (m4) {
            orig_sessionWithConfigDelegate = method_setImplementation(m4, (IMP)swz_sessionWithConfigDelegate);
        }

        Method m5 = class_getInstanceMethod([WKWebView class], @selector(loadRequest:));
        if (m5) {
            orig_wkLoadRequest = method_setImplementation(m5, (IMP)swz_wkLoadRequest);
        }

        Class ccCaller = NSClassFromString(@"CCDirectorCaller");
        SEL doCallerSel = NSSelectorFromString(@"doCaller:");
        Method m6 = (ccCaller && doCallerSel) ? class_getInstanceMethod(ccCaller, doCallerSel) : NULL;
        if (m6) {
            orig_doCaller = method_setImplementation(m6, (IMP)swz_doCaller);
            exvkr_ios_log("CCDirectorCaller doCaller: swizzled");
        } else {
            exvkr_ios_log("CCDirectorCaller doCaller: NOT FOUND (cls=%p)", (__bridge void *)ccCaller);
        }

        dispatch_async(dispatch_get_main_queue(), ^{
            exvkr_ios_updater_start();
        });
    }
}

// ---- Battle Speed Overlay UI (1x / 2x / 4x) ---------------------------------

static NSString *const kExvSpeedMultKey = @"exv_battle_speed_mult";
static NSString *const kExvSpeedXKey    = @"exv_battle_speed_x";
static NSString *const kExvSpeedYKey    = @"exv_battle_speed_y";

@interface ExvBattleSpeedButton : UIButton
@property (nonatomic, strong) CAGradientLayer *gradLayer;
@property (nonatomic, assign) int speedMult;
@end

@implementation ExvBattleSpeedButton
- (void)layoutSubviews {
    [super layoutSubviews];
    if (self.gradLayer) {
        self.gradLayer.frame = self.bounds;
    }
}
@end

static ExvBattleSpeedButton *g_ios_speed_btn = nil;
static BOOL g_ios_in_battle = NO;

static UIColor *exv_rgb(uint32_t hex, CGFloat alpha) {
    return [UIColor colorWithRed:((hex >> 16) & 0xFF) / 255.0
                           green:((hex >> 8) & 0xFF) / 255.0
                            blue:(hex & 0xFF) / 255.0
                           alpha:alpha];
}

static UIImage *exv_speed_image(int mult, BOOL pressed) {
    const unsigned char *data = NULL;
    unsigned int len = 0;
    if (mult == 4) {
        if (pressed) { data = exv_speed_x4_btn2_png; len = exv_speed_x4_btn2_png_len; }
        else { data = exv_speed_x4_btn1_png; len = exv_speed_x4_btn1_png_len; }
    } else if (mult == 2) {
        if (pressed) { data = exv_speed_x2_btn2_png; len = exv_speed_x2_btn2_png_len; }
        else { data = exv_speed_x2_btn1_png; len = exv_speed_x2_btn1_png_len; }
    } else {
        if (pressed) { data = exv_speed_x1_btn2_png; len = exv_speed_x1_btn2_png_len; }
        else { data = exv_speed_x1_btn1_png; len = exv_speed_x1_btn1_png_len; }
    }
    NSData *d = [NSData dataWithBytes:data length:len];
    return [UIImage imageWithData:d];
}

static void exv_speed_button_frame(UIWindow *win, CGRect *outFrame) {
    CGFloat ns = win.screen.nativeScale;
    if (ns <= 0) ns = 2;
    CGSize bounds = win.bounds.size;
    CGFloat w = bounds.width * ns;
    CGFloat h = bounds.height * ns;
    CGFloat designH;
    int policy;
    if (h <= 480.0) {
        designH = 960.0; policy = 2;
    } else if (h <= 960.0) {
        designH = 1136.0; policy = 1;
    } else {
        int ratio = (int)(h * 100.0 / w);
        designH = (ratio > 199) ? 1385.0 : 1136.0; policy = 1;
    }
    CGFloat scale;
    if (policy == 2) {
        scale = fmin(w / 640.0, h / designH);
    } else {
        scale = fmax(w / 640.0, h / designH);
    }
    CGFloat offX = (w - 640.0 * scale) / 2.0;
    CGFloat offY = (h - designH * scale) / 2.0;
    CGFloat designY = 880.0 + (designH - 960.0);
    CGFloat bw = 82.0 * scale / ns;
    CGFloat bh = 80.0 * scale / ns;
    CGFloat x = (offX + 389.0 * scale) / ns;
    CGFloat y = (offY + designY * scale) / ns;
    *outFrame = CGRectMake(x, y, bw, bh);
}

static void exv_apply_speed_style(ExvBattleSpeedButton *btn, int mult) {
    btn.speedMult = mult;
    UIImage *imgN = exv_speed_image(mult, NO);
    if (imgN) {
        [btn setBackgroundImage:imgN forState:UIControlStateNormal];
        [btn setBackgroundImage:exv_speed_image(mult, YES) forState:UIControlStateHighlighted];
        [btn setTitle:nil forState:UIControlStateNormal];
        btn.alpha = 1.0;
        btn.layer.cornerRadius = 0;
        btn.layer.borderWidth = 0;
        btn.clipsToBounds = NO;
        return;
    }
    uint32_t top, bot, stroke, txt;
    CGFloat alpha;
    NSString *label;
    if (mult == 4) {
        top = 0x6B420E; bot = 0x2E1904; stroke = 0xFFD24C; txt = 0xFFF2B2;
        alpha = 0.98; label = @"4x";
    } else if (mult == 2) {
        top = 0x1A4B7A; bot = 0x0B2240; stroke = 0x63C5FF; txt = 0xFFFFFF;
        alpha = 0.95; label = @"2x";
    } else {
        top = 0x1B3A4B; bot = 0x0A1822; stroke = 0x8DA4B2; txt = 0xFFFFFF;
        alpha = 0.90; label = @"1x";
    }
    btn.speedMult = mult;
    btn.layer.cornerRadius = 8.0;
    btn.layer.borderWidth = 2.0;
    btn.clipsToBounds = YES;
    btn.gradLayer.colors = @[
        (id)exv_rgb(top, 1.0).CGColor,
        (id)exv_rgb(bot, 1.0).CGColor,
    ];
    btn.layer.borderColor = exv_rgb(stroke, 1.0).CGColor;
    [btn setTitle:label forState:UIControlStateNormal];
    [btn setTitleColor:exv_rgb(txt, 1.0) forState:UIControlStateNormal];
    btn.alpha = alpha;
}

static UIWindow *exv_key_window(void) {
    if (@available(iOS 13.0, *)) {
        for (UIScene *scene in [UIApplication sharedApplication].connectedScenes) {
            if (scene.activationState == UISceneActivationStateForegroundActive &&
                [scene isKindOfClass:[UIWindowScene class]]) {
                UIWindowScene *ws = (UIWindowScene *)scene;
                for (UIWindow *w in ws.windows) {
                    if (w.isKeyWindow) return w;
                }
                if (ws.windows.count > 0) return ws.windows.firstObject;
            }
        }
    }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    return [UIApplication sharedApplication].keyWindow;
#pragma clang diagnostic pop
}

@interface ExvBattleSpeedHandler : NSObject
+ (void)onTap:(ExvBattleSpeedButton *)btn;
+ (void)onPan:(UIPanGestureRecognizer *)pan;
@end

@implementation ExvBattleSpeedHandler
+ (void)onTap:(ExvBattleSpeedButton *)btn {
    int cur = btn.speedMult;
    int nxt = (cur == 1) ? 2 : (cur == 2 ? 4 : 1);
    [[NSUserDefaults standardUserDefaults] setInteger:nxt forKey:kExvSpeedMultKey];
    exv_apply_speed_style(btn, nxt);
    exvkr_battle_speed_set_mult(nxt);
}

+ (void)onPan:(UIPanGestureRecognizer *)pan {
    UIView *v = pan.view;
    UIView *superv = v.superview;
    if (!v || !superv) return;
    CGPoint delta = [pan translationInView:superv];
    [pan setTranslation:CGPointZero inView:superv];
    CGRect sb = superv.bounds;
    CGRect f = v.frame;
    CGFloat nx = fmax(0.0, fmin(f.origin.x + delta.x, sb.size.width - f.size.width));
    CGFloat ny = fmax(0.0, fmin(f.origin.y + delta.y, sb.size.height - f.size.height));
    f.origin.x = nx;
    f.origin.y = ny;
    v.frame = f;
    if (pan.state == UIGestureRecognizerStateEnded ||
        pan.state == UIGestureRecognizerStateCancelled) {
        NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
        [ud setDouble:(double)nx forKey:kExvSpeedXKey];
        [ud setDouble:(double)ny forKey:kExvSpeedYKey];
    }
}
@end

static void exv_ensure_speed_button(UIWindow *win) {
    if (!win) return;
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    NSInteger saved = [ud integerForKey:kExvSpeedMultKey];
    int cave = exvkr_battle_speed_mult();
    int mult;
    if (exvkr_battle_speed_touched()) {
        mult = (cave == 2 || cave == 4) ? cave : 1;
    } else {
        mult = (saved == 2 || saved == 4) ? (int)saved : 1;
    }

    CGRect frame;
    exv_speed_button_frame(win, &frame);
    if (!g_ios_speed_btn) {
        CGFloat scale = frame.size.width / 82.0;

        ExvBattleSpeedButton *btn = [[ExvBattleSpeedButton alloc] initWithFrame:frame];
        btn.titleLabel.font = [UIFont boldSystemFontOfSize:22.0 * scale];
        btn.titleLabel.shadowColor = [UIColor blackColor];
        btn.titleLabel.shadowOffset = CGSizeMake(1.0 * scale, 1.0 * scale);
        btn.layer.cornerRadius = 8.0 * scale;
        btn.layer.borderWidth = fmax(1.5, 2.2 * scale);
        btn.clipsToBounds = YES;

        CAGradientLayer *grad = [CAGradientLayer layer];
        grad.startPoint = CGPointMake(0.5, 0.0);
        grad.endPoint = CGPointMake(0.5, 1.0);
        grad.frame = btn.bounds;
        [btn.layer insertSublayer:grad atIndex:0];
        btn.gradLayer = grad;

        [btn addTarget:[ExvBattleSpeedHandler class]
                action:@selector(onTap:)
      forControlEvents:UIControlEventTouchUpInside];
        g_ios_speed_btn = btn;
    } else {
        g_ios_speed_btn.frame = frame;
    }
    if (g_ios_speed_btn.superview != win) {
        [win addSubview:g_ios_speed_btn];
    }
    [win bringSubviewToFront:g_ios_speed_btn];
    exv_apply_speed_style(g_ios_speed_btn, mult);
}

void exvkr_ios_set_in_battle(int active) {
    BOOL inBattle = (active != 0);
    g_ios_in_battle = inBattle;
    if (inBattle) {
        if (!exvkr_battle_speed_touched()) {
            NSInteger saved = [[NSUserDefaults standardUserDefaults] integerForKey:kExvSpeedMultKey];
            int mult = (saved == 2 || saved == 4) ? (int)saved : 1;
            exvkr_battle_speed_set_mult(mult);
        } else {
            int cave = exvkr_battle_speed_mult();
            int mult = (cave == 2 || cave == 4) ? cave : 1;
            [[NSUserDefaults standardUserDefaults] setInteger:mult forKey:kExvSpeedMultKey];
        }
    }
    dispatch_async(dispatch_get_main_queue(), ^{
        if (g_ios_in_battle) {
            UIWindow *win = exv_key_window();
            exv_ensure_speed_button(win);
            g_ios_speed_btn.hidden = NO;
        } else if (g_ios_speed_btn) {
            g_ios_speed_btn.hidden = YES;
        }
    });
}
