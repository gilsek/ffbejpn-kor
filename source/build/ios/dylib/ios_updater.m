#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <CommonCrypto/CommonDigest.h>
#import <zlib.h>
#import <fcntl.h>
#import <pthread.h>
#import <unistd.h>
#import <errno.h>
#import <sys/stat.h>
#import <dlfcn.h>

#include "exvkr.h"

#define EXV_DEFAULT_LATEST_URL  @"https://raw.githubusercontent.com/gilsek/ffbejpn-kor/main/data/latest.json"
#define EXV_DEFAULT_ASSETS_URL  @"https://github.com/gilsek/ffbejpn-kor/releases/download/"
#define EXV_DEFAULT_REPORT_URL  @"https://ffbekr.gilsek.me"
#define EXV_UPD_MAX_REPORTS     4

// ---- synchronization & global state -------------------------------------------------------------------------
static pthread_mutex_t g_upd_mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t  g_upd_cond  = PTHREAD_COND_INITIALIZER;
static int g_upd_started = 0;
static int g_upd_ready   = 0;
// 0 = not_skippable, 1 = skippable, 2 = committed (extraction started), 3 = skipped
// Guarded by g_upd_mutex.
static int g_skip_state  = 0;
static volatile int g_ui_can_skip = 0;
static uint64_t g_check_overlay_gen = 0;

static pthread_mutex_t g_report_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_report_count = 0;
static NSMutableSet<NSString *> *g_reported_fps = nil;

static dispatch_queue_t g_upd_queue = nil;
static dispatch_semaphore_t g_user_action_sem = nil;
static volatile int g_user_action_kind = 0; // 1 = retry, 2 = skip, 3 = continue_after_app_prompt
// Set only by the "do you want to download?" alert's own buttons, so an answer meant for another
// prompt (e.g. the app-update alert on a fresh install) cannot be mistaken for it.
static volatile int g_dl_prompt_answered = 0;

// Forward declarations for UI and downloader cancellation
@protocol ExvCancellableTransfer <NSObject>
- (void)cancelTransfer;
@end
static __weak id<ExvCancellableTransfer> g_active_downloader = nil;

static void exv_upd_mark_ready(void);
static BOOL exv_upd_was_skipped(void);

// ---- helper functions ---------------------------------------------------------------------------------------
static NSString *exv_upd_latest_url(void) {
    NSString *s = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"ExvManifestURL"];
    if ([s isKindOfClass:[NSString class]]) {
        s = [s stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        if (s.length > 0) return s;
    }
    return EXV_DEFAULT_LATEST_URL;
}

static NSString *exv_upd_assets_prefix(void) {
    NSString *s = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"ExvAssetsPrefix"];
    if ([s isKindOfClass:[NSString class]]) {
        s = [s stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        if (s.length > 0) {
            return [s hasSuffix:@"/"] ? s : [s stringByAppendingString:@"/"];
        }
    }
    return EXV_DEFAULT_ASSETS_URL;
}

static int exv_upd_app_version_code(void) {
    id v = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleVersion"];
    if ([v respondsToSelector:@selector(intValue)]) return [v intValue];
    return 0;
}

static NSString *exv_upd_app_version_str(void) {
    NSBundle *b = [NSBundle mainBundle];
    for (NSString *key in @[@"ExvAppVersion", @"CFBundleShortVersionString"]) {
        id v = [b objectForInfoDictionaryKey:key];
        if ([v isKindOfClass:[NSString class]]) {
            NSString *s = [(NSString *)v stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
            if (s.length > 0) {
                return s.length > 32 ? [s substringToIndex:32] : s;
            }
        }
    }
    return @"unknown";
}

static NSString *exv_upd_sha256_hex(NSString *text, NSUInteger maxLen) {
    NSData *d = [(text ?: @"") dataUsingEncoding:NSUTF8StringEncoding];
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(d.bytes, (CC_LONG)d.length, digest);
    char hex[65];
    for (int i = 0; i < CC_SHA256_DIGEST_LENGTH; i++) {
        snprintf(hex + i * 2, 3, "%02x", digest[i]);
    }
    hex[64] = 0;
    NSString *full = [NSString stringWithUTF8String:hex];
    if (maxLen > 0 && maxLen < full.length) {
        return [full substringToIndex:maxLen];
    }
    return full;
}

static NSString *exv_upd_sanitize_id(NSString *raw, NSUInteger maxLen) {
    if (![raw isKindOfClass:[NSString class]] || raw.length == 0) return @"";
    NSMutableString *out = [NSMutableString stringWithCapacity:MIN(raw.length, maxLen)];
    for (NSUInteger i = 0; i < raw.length && out.length < maxLen; i++) {
        unichar c = [raw characterAtIndex:i];
        BOOL ok = ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                   (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-');
        if (ok) [out appendFormat:@"%C", c];
    }
    return out;
}

static NSString *exv_upd_clamp_str(NSString *raw, NSUInteger maxLen) {
    if (![raw isKindOfClass:[NSString class]]) return @"";
    NSString *s = [[raw stringByReplacingOccurrencesOfString:@"\r" withString:@" "]
                   stringByReplacingOccurrencesOfString:@"\n" withString:@" "];
    s = [s stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (s.length > maxLen) return [s substringToIndex:maxLen];
    return s;
}

static NSURLSession *exv_upd_session_with_delegate(id<NSURLSessionDataDelegate> delegate, NSTimeInterval reqTimeout, NSTimeInterval resTimeout) {
    NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    NSMutableArray<Class> *classes = [NSMutableArray array];
    Class protoCls = NSClassFromString(@"ExvURLProtocol");
    for (Class c in cfg.protocolClasses) {
        if (c != protoCls) [classes addObject:c];
    }
    cfg.protocolClasses = classes;
    cfg.HTTPAdditionalHeaders = @{@"X-Exv-Bypass": @"1"};
    cfg.timeoutIntervalForRequest = reqTimeout;
    cfg.timeoutIntervalForResource = resTimeout;
    cfg.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
    return [NSURLSession sessionWithConfiguration:cfg delegate:delegate delegateQueue:nil];
}

static NSString *exv_upd_lapis_dir(void) {
    const char *raw = exvkr_ios_files_dir();
    if (!raw || !raw[0]) return nil;
    NSString *s = [NSString stringWithUTF8String:raw];
    while (s.length > 1 && [s hasSuffix:@"/"]) {
        s = [s substringToIndex:s.length - 1];
    }
    return s;
}

static BOOL exv_is_valid_pack_id(NSString *s) {
    if (![s isKindOfClass:[NSString class]] || s.length < 1 || s.length > 80) return NO;
    for (NSUInteger i = 0; i < s.length; i++) {
        unichar c = [s characterAtIndex:i];
        BOOL ok = ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                   (c >= '0' && c <= '9') || c == '_' || c == '-');
        if (!ok) return NO;
    }
    return YES;
}

static BOOL exv_is_valid_sha256(NSString *s) {
    if (![s isKindOfClass:[NSString class]] || s.length != 64) return NO;
    for (NSUInteger i = 0; i < 64; i++) {
        unichar c = [s characterAtIndex:i];
        BOOL ok = ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'));
        if (!ok) return NO;
    }
    return YES;
}

static BOOL exv_write_atomic_utf8(NSString *path, NSString *text, NSError **errOut) {
    NSString *parent = [path stringByDeletingLastPathComponent];
    NSFileManager *fm = [NSFileManager defaultManager];
    if (![fm createDirectoryAtPath:parent withIntermediateDirectories:YES attributes:nil error:errOut]) {
        return NO;
    }
    NSString *tmp = [path stringByAppendingString:@".new"];
    NSData *data = [text dataUsingEncoding:NSUTF8StringEncoding];
    if (![data writeToFile:tmp options:NSDataWritingAtomic error:errOut]) {
        return NO;
    }
    if (rename(tmp.UTF8String, path.UTF8String) != 0) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:@{
                NSLocalizedDescriptionKey: @"업데이트 상태 파일을 저장하지 못했습니다."
            }];
        }
        unlink(tmp.UTF8String);
        return NO;
    }
    return YES;
}

static NSDictionary *exv_read_json_dict(NSString *path) {
    NSData *data = [NSData dataWithContentsOfFile:path];
    if (!data || data.length == 0 || data.length > 524288) return nil;
    id obj = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    return [obj isKindOfClass:[NSDictionary class]] ? (NSDictionary *)obj : nil;
}

static BOOL exv_upd_is_env_nserror(NSError *err) {
    NSError *cur = err;
    for (int depth = 0; cur && depth < 4; depth++) {
        if ([cur.domain isEqualToString:NSPOSIXErrorDomain] && cur.code == ENOSPC) {
            return YES;
        }
        if ([cur.domain isEqualToString:NSURLErrorDomain]) {
            NSInteger c = cur.code;
            if (c == NSURLErrorTimedOut ||
                c == NSURLErrorCannotFindHost ||
                c == NSURLErrorCannotConnectToHost ||
                c == NSURLErrorNetworkConnectionLost ||
                c == NSURLErrorDNSLookupFailed ||
                c == NSURLErrorNotConnectedToInternet ||
                c == NSURLErrorDataNotAllowed ||
                c == NSURLErrorSecureConnectionFailed) { // -1200; keep cert errors (-1201..-1206) reportable
                return YES;
            }
        }
        id next = cur.userInfo[NSUnderlyingErrorKey];
        cur = [next isKindOfClass:[NSError class]] ? (NSError *)next : nil;
    }
    return NO;
}

static BOOL exv_upd_is_env_diag(NSString *detailMsg, NSArray<NSString *> *extraFrames) {
    if ([detailMsg isEqualToString:@"no_space"]) return YES;
    NSString *enospcSuffix = [NSString stringWithFormat:@"errno=%d", ENOSPC];
    if (detailMsg && [detailMsg hasSuffix:enospcSuffix]) return YES;
    for (id item in extraFrames) {
        if ([item isKindOfClass:[NSString class]] && [(NSString *)item hasSuffix:enospcSuffix]) {
            return YES;
        }
    }
    return NO;
}

static void exv_upd_report_error(NSString *lapisDir, NSString *stage, NSString *packId,
                                 NSString *detailMsg, NSArray<NSString *> *extraFrames) {
    if (exv_upd_is_env_diag(detailMsg, extraFrames)) return;
    NSString *serverUrl = EXV_DEFAULT_REPORT_URL;
    if (lapisDir.length > 0) {
        NSString *cfgPath = [lapisDir stringByAppendingPathComponent:@"exvius/state/sync_config.json"];
        NSDictionary *cfg = exv_read_json_dict(cfgPath);
        if (cfg) {
            id crObj = cfg[@"crash_report"];
            if (crObj && [crObj respondsToSelector:@selector(boolValue)] && ![crObj boolValue]) {
                return;
            }
            id urlObj = cfg[@"server_url"];
            if ([urlObj isKindOfClass:[NSString class]]) {
                NSString *u = [(NSString *)urlObj stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if ([u hasPrefix:@"http://"] || [u hasPrefix:@"https://"]) {
                    serverUrl = u;
                }
            }
        }
    }

    NSString *safeStage = exv_upd_sanitize_id(stage, 40);
    if (safeStage.length == 0) safeStage = @"unknown";
    NSString *safePack = exv_upd_sanitize_id(packId, 64);
    NSString *appVer = exv_upd_app_version_str();
    NSOperatingSystemVersion osv = [[NSProcessInfo processInfo] operatingSystemVersion];
    NSString *osVer = exv_upd_clamp_str(
        [NSString stringWithFormat:@"iOS %ld.%ld.%ld",
         (long)osv.majorVersion, (long)osv.minorVersion, (long)osv.patchVersion], 48);
    NSString *excType = exv_upd_clamp_str([NSString stringWithFormat:@"Updater:%@", safeStage], 64);
    NSString *cleanDetail = exv_upd_clamp_str(detailMsg, 120);
    NSString *summaryRaw = safePack.length > 0
        ? [NSString stringWithFormat:@"%@ [%@] %@", excType, safePack, cleanDetail]
        : [NSString stringWithFormat:@"%@ %@", excType, cleanDetail];
    NSString *summary = exv_upd_clamp_str(summaryRaw, 160);

    NSString *fpSeed = [NSString stringWithFormat:@"updater|ios|%@|%@|%@|%@",
                        appVer, safeStage, safePack, cleanDetail];
    NSString *fp = exv_upd_sha256_hex(fpSeed, 16);

    pthread_mutex_lock(&g_report_lock);
    if (!g_reported_fps) g_reported_fps = [NSMutableSet set];
    if (g_report_count >= EXV_UPD_MAX_REPORTS || [g_reported_fps containsObject:fp]) {
        pthread_mutex_unlock(&g_report_lock);
        return;
    }
    [g_reported_fps addObject:fp];
    g_report_count++;
    pthread_mutex_unlock(&g_report_lock);

    NSMutableArray<NSString *> *frames = [NSMutableArray array];
    if (safePack.length > 0) {
        [frames addObject:[NSString stringWithFormat:@"pack=%@", safePack]];
    }
    for (id item in extraFrames) {
        if (frames.count >= 10) break;
        if (![item isKindOfClass:[NSString class]]) continue;
        NSString *f = exv_upd_clamp_str((NSString *)item, 160);
        if (f.length > 0 && ![frames containsObject:f]) {
            [frames addObject:f];
        }
    }
    NSArray<NSString *> *recentReqs = safePack.length > 0 ? @[safePack] : @[];

    NSDictionary *payload = @{
        @"kind": @"python",
        @"app_version": appVer,
        @"platform": @"ios",
        @"os_version": osVer,
        @"fingerprint": fp,
        @"summary": summary,
        @"detail": @{
            @"exc_type": excType,
            @"frames": frames,
            @"recent_reqs": recentReqs,
        },
    };
    NSData *body = [NSJSONSerialization dataWithJSONObject:payload options:0 error:nil];
    if (!body || body.length == 0 || body.length > 16384) return;

    while ([serverUrl hasSuffix:@"/"]) {
        serverUrl = [serverUrl substringToIndex:serverUrl.length - 1];
    }
    NSURL *url = [NSURL URLWithString:[serverUrl stringByAppendingString:@"/v1/crash-report"]];
    if (!url) return;

    NSString *ua = [NSString stringWithFormat:@"ExviusKR/%@", appVer];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        @autoreleasepool {
            NSURLSession *sess = exv_upd_session_with_delegate(nil, 8.0, 10.0);
            NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                               cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                           timeoutInterval:8.0];
            req.HTTPMethod = @"POST";
            [req setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
            [req setValue:ua forHTTPHeaderField:@"User-Agent"];
            req.HTTPBody = body;
            NSURLSessionDataTask *task = [sess dataTaskWithRequest:req completionHandler:^(NSData *d, NSURLResponse *r, NSError *e) {
                (void)d; (void)r; (void)e;
            }];
            [task resume];
            [sess finishTasksAndInvalidate];
        }
    });
}

// ---- Full-screen native UIKit overlay -----------------------------------------------------------------------
static UIWindow *exv_upd_active_window(void) {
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

static UIViewController *exv_upd_top_vc(UIWindow *win) {
    UIViewController *vc = win.rootViewController;
    while (vc.presentedViewController && !vc.presentedViewController.isBeingDismissed) {
        vc = vc.presentedViewController;
    }
    return vc;
}

@interface ExvUpdaterOverlayView : UIView
@property (nonatomic, strong) UIView *card;
@property (nonatomic, strong) UILabel *titleLabel;
@property (nonatomic, strong) UILabel *statusLabel;
@property (nonatomic, strong) UILabel *detailLabel;
@property (nonatomic, strong) UIProgressView *progressView;
@property (nonatomic, strong) UIButton *retryButton;
@property (nonatomic, strong) UIButton *updateAppButton;
@property (nonatomic, strong) UIButton *skipButton;
@end

static ExvUpdaterOverlayView *g_overlay = nil;
static BOOL g_overlay_wanted = NO;
static BOOL g_ui_show_retry = NO;
static BOOL g_ui_show_update_btn = NO;
static NSString *g_ui_status = @"게임 데이터를 준비하는 중...";
static NSString *g_ui_detail = @"";
static float g_ui_progress = 0.0f;
static NSDictionary *g_pending_ios_app = nil;

static void exv_upd_prompt_app_update(NSDictionary *iosApp);

@implementation ExvUpdaterOverlayView

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.backgroundColor = [UIColor colorWithRed:0.05 green:0.06 blue:0.09 alpha:0.96];
        self.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        self.userInteractionEnabled = YES;

        _card = [[UIView alloc] initWithFrame:CGRectZero];
        _card.backgroundColor = [UIColor colorWithRed:0.10 green:0.12 blue:0.17 alpha:0.98];
        _card.layer.cornerRadius = 16.0;
        _card.layer.borderWidth = 1.0;
        _card.layer.borderColor = [UIColor colorWithWhite:1.0 alpha:0.16].CGColor;
        [self addSubview:_card];

        _titleLabel = [[UILabel alloc] initWithFrame:CGRectZero];
        _titleLabel.text = @"Exvius KR";
        _titleLabel.font = [UIFont boldSystemFontOfSize:26.0];
        _titleLabel.textColor = [UIColor whiteColor];
        _titleLabel.textAlignment = NSTextAlignmentCenter;
        [_card addSubview:_titleLabel];

        _statusLabel = [[UILabel alloc] initWithFrame:CGRectZero];
        _statusLabel.font = [UIFont systemFontOfSize:15.0 weight:UIFontWeightMedium];
        _statusLabel.textColor = [UIColor colorWithWhite:0.93 alpha:1.0];
        _statusLabel.textAlignment = NSTextAlignmentCenter;
        _statusLabel.numberOfLines = 4;
        [_card addSubview:_statusLabel];

        _progressView = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleDefault];
        _progressView.progressTintColor = [UIColor colorWithRed:0.25 green:0.78 blue:1.0 alpha:1.0];
        _progressView.trackTintColor = [UIColor colorWithWhite:1.0 alpha:0.18];
        _progressView.layer.cornerRadius = 2.0;
        _progressView.clipsToBounds = YES;
        [_card addSubview:_progressView];

        _detailLabel = [[UILabel alloc] initWithFrame:CGRectZero];
        _detailLabel.font = [UIFont systemFontOfSize:12.5];
        _detailLabel.textColor = [UIColor colorWithWhite:0.72 alpha:1.0];
        _detailLabel.textAlignment = NSTextAlignmentCenter;
        _detailLabel.numberOfLines = 2;
        _detailLabel.lineBreakMode = NSLineBreakByTruncatingMiddle;
        [_card addSubview:_detailLabel];

        _retryButton = [UIButton buttonWithType:UIButtonTypeSystem];
        [_retryButton setTitle:@"다시 시도" forState:UIControlStateNormal];
        [_retryButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
        _retryButton.titleLabel.font = [UIFont boldSystemFontOfSize:15.0];
        _retryButton.backgroundColor = [UIColor colorWithRed:0.18 green:0.55 blue:0.95 alpha:1.0];
        _retryButton.layer.cornerRadius = 10.0;
        _retryButton.hidden = YES;
        [_retryButton addTarget:self action:@selector(onRetry:) forControlEvents:UIControlEventTouchUpInside];
        [_card addSubview:_retryButton];

        _updateAppButton = [UIButton buttonWithType:UIButtonTypeSystem];
        [_updateAppButton setTitle:@"새 앱(.ipa) 업데이트..." forState:UIControlStateNormal];
        [_updateAppButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
        _updateAppButton.titleLabel.font = [UIFont boldSystemFontOfSize:14.0];
        _updateAppButton.backgroundColor = [UIColor colorWithRed:0.22 green:0.65 blue:0.42 alpha:1.0];
        _updateAppButton.layer.cornerRadius = 10.0;
        _updateAppButton.hidden = YES;
        [_updateAppButton addTarget:self action:@selector(onUpdateApp:) forControlEvents:UIControlEventTouchUpInside];
        [_card addSubview:_updateAppButton];

        _skipButton = [UIButton buttonWithType:UIButtonTypeSystem];
        [_skipButton setTitle:@"건너뛰기 (현재 데이터로 시작)" forState:UIControlStateNormal];
        [_skipButton setTitleColor:[UIColor colorWithWhite:0.75 alpha:1.0] forState:UIControlStateNormal];
        _skipButton.titleLabel.font = [UIFont systemFontOfSize:13.0];
        _skipButton.layer.cornerRadius = 8.0;
        _skipButton.layer.borderWidth = 1.0;
        _skipButton.layer.borderColor = [UIColor colorWithWhite:1.0 alpha:0.20].CGColor;
        _skipButton.hidden = (__atomic_load_n(&g_ui_can_skip, __ATOMIC_ACQUIRE) == 0);
        [_skipButton addTarget:self action:@selector(onSkip:) forControlEvents:UIControlEventTouchUpInside];
        [_card addSubview:_skipButton];
    }
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGSize sz = self.bounds.size;
    CGFloat cw = sz.width > 48.0 ? MIN(sz.width - 36.0, 360.0) : MAX(sz.width - 16.0, 220.0);
    CGFloat x = 20.0;
    CGFloat bw = cw - 40.0;
    CGFloat y = 26.0;

    _titleLabel.frame = CGRectMake(x, y, bw, 32.0);
    y += 42.0;

    _statusLabel.frame = CGRectMake(x, y, bw, 68.0);
    y += 76.0;

    _progressView.frame = CGRectMake(x, y, bw, 6.0);
    y += 14.0;

    _detailLabel.frame = CGRectMake(x, y, bw, 36.0);
    y += 44.0;

    if (!_retryButton.hidden) {
        _retryButton.frame = CGRectMake(x, y, bw, 42.0);
        y += 50.0;
    }
    if (!_updateAppButton.hidden) {
        _updateAppButton.frame = CGRectMake(x, y, bw, 40.0);
        y += 48.0;
    }

    if (!_skipButton.hidden) {
        _skipButton.frame = CGRectMake(x, y, bw, 36.0);
        y += 44.0;
    }
    y += 16.0;

    _card.frame = CGRectMake((sz.width - cw) * 0.5, MAX(24.0, (sz.height - y) * 0.5), cw, y);
}

- (void)onRetry:(id)sender {
    (void)sender;
    g_ui_show_retry = NO;
    _retryButton.hidden = YES;
    _statusLabel.text = @"다시 연결하는 중...";
    [self setNeedsLayout];
    g_user_action_kind = 1;
    if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
}

- (void)onUpdateApp:(id)sender {
    (void)sender;
    if (g_pending_ios_app) {
        exv_upd_prompt_app_update(g_pending_ios_app);
    }
}

- (void)onSkip:(id)sender {
    (void)sender;
    int prevState = 0;
    BOOL didSkip = NO;
    pthread_mutex_lock(&g_upd_mutex);
    prevState = g_skip_state;
    if (g_skip_state == 1) {
        g_skip_state = 3;
        __atomic_store_n(&g_ui_can_skip, 0, __ATOMIC_RELEASE);
        didSkip = YES;
    }
    pthread_mutex_unlock(&g_upd_mutex);
    if (!didSkip) {
        exvkr_ios_log("UPDATER onSkip ignored (skip_state=%d)", prevState);
        return;
    }
    _skipButton.hidden = YES;
    [self setNeedsLayout];
    id<ExvCancellableTransfer> dl = g_active_downloader;
    if (dl) {
        // Cancel active transfer cleanly; partial download stays in updates/*.part for later resume
        [dl cancelTransfer];
    }
    g_user_action_kind = 2;
    if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
    exvkr_ios_log("UPDATER user skipped -> proceeding with current data");
    exv_upd_mark_ready();
}

@end

static void exv_upd_refresh_ui_on_main(void) {
    if (!g_overlay_wanted) {
        if (g_overlay) {
            g_overlay.hidden = YES;
            [g_overlay removeFromSuperview];
        }
        [UIApplication sharedApplication].idleTimerDisabled = NO;
        return;
    }

    UIWindow *win = exv_upd_active_window();
    if (!win) {
        // Window may not be created yet during earliest startup; retry shortly on main queue.
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.1 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            if (g_overlay_wanted) exv_upd_refresh_ui_on_main();
        });
        return;
    }

    if (!g_overlay) {
        g_overlay = [[ExvUpdaterOverlayView alloc] initWithFrame:win.bounds];
    }
    g_overlay.frame = win.bounds;
    if (g_overlay.superview != win) {
        [win addSubview:g_overlay];
    }
    [win bringSubviewToFront:g_overlay];
    g_overlay.hidden = NO;
    g_overlay.statusLabel.text = g_ui_status ?: @"";
    g_overlay.detailLabel.text = g_ui_detail ?: @"";
    g_overlay.progressView.progress = g_ui_progress;
    g_overlay.retryButton.hidden = !g_ui_show_retry;
    g_overlay.updateAppButton.hidden = !g_ui_show_update_btn;
    g_overlay.skipButton.hidden = (__atomic_load_n(&g_ui_can_skip, __ATOMIC_ACQUIRE) == 0);
    [g_overlay setNeedsLayout];
    [g_overlay layoutIfNeeded];
    [UIApplication sharedApplication].idleTimerDisabled = YES;
}

static BOOL exv_upd_was_skipped(void) {
    pthread_mutex_lock(&g_upd_mutex);
    BOOL skipped = (g_skip_state == 3);
    pthread_mutex_unlock(&g_upd_mutex);
    return skipped;
}

static void exv_upd_set_can_skip(BOOL canSkip) {
    BOOL allowSkip = NO;
    pthread_mutex_lock(&g_upd_mutex);
    if (canSkip) {
        if (g_skip_state != 2 && g_skip_state != 3) {
            g_skip_state = 1;
            allowSkip = YES;
        }
    } else {
        if (g_skip_state == 1) {
            g_skip_state = 0;
        }
    }
    __atomic_store_n(&g_ui_can_skip, allowSkip ? 1 : 0, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&g_upd_mutex);
    dispatch_async(dispatch_get_main_queue(), ^{
        if (g_overlay) {
            g_overlay.skipButton.hidden = (__atomic_load_n(&g_ui_can_skip, __ATOMIC_ACQUIRE) == 0);
            [g_overlay setNeedsLayout];
        }
    });
}

// Atomically commits extraction under g_upd_mutex so onSkip: cannot race past the commit point.
// Returns NO if already skipped (state == 3), in which case extraction must abort immediately.
static BOOL exv_upd_try_commit_extract(void) {
    pthread_mutex_lock(&g_upd_mutex);
    if (g_skip_state == 3) {
        pthread_mutex_unlock(&g_upd_mutex);
        return NO;
    }
    g_skip_state = 2;
    __atomic_store_n(&g_ui_can_skip, 0, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&g_upd_mutex);
    dispatch_async(dispatch_get_main_queue(), ^{
        if (g_overlay) {
            g_overlay.skipButton.hidden = YES;
            [g_overlay setNeedsLayout];
        }
    });
    return YES;
}

static void exv_upd_set_ui(BOOL visible, NSString *status, NSString *detail, float progress, BOOL showRetry) {
    NSString *stCopy = [status copy];
    NSString *dtCopy = [detail copy];
    dispatch_async(dispatch_get_main_queue(), ^{
        g_overlay_wanted = visible;
        if (stCopy != nil) g_ui_status = stCopy;
        if (dtCopy != nil) g_ui_detail = dtCopy;
        if (progress >= 0.0f) g_ui_progress = MIN(1.0f, MAX(0.0f, progress));
        g_ui_show_retry = showRetry;
        exv_upd_refresh_ui_on_main();
    });
}

static void exv_upd_mark_ready(void) {
    pthread_mutex_lock(&g_upd_mutex);
    __atomic_store_n(&g_upd_ready, 1, __ATOMIC_RELEASE);
    pthread_cond_broadcast(&g_upd_cond);
    pthread_mutex_unlock(&g_upd_mutex);

    exvkr_ios_py_prewarm();

    dispatch_async(dispatch_get_main_queue(), ^{
        g_overlay_wanted = NO;
        exv_upd_refresh_ui_on_main();
    });
}

// ---- Download confirmation prompt helpers -------------------------------------------------------------------
static NSString *exv_upd_size_text(uint64_t bytes) {
    double mb = (double)bytes / 1048576.0;
    if (mb >= 1024.0) return [NSString stringWithFormat:@"%.2fGB", mb / 1024.0];
    return [NSString stringWithFormat:@"%.1fMB", mb];
}

static NSString *const EXV_UPD_CELLULAR_WARNING =
    @"현재 모바일 데이터로 연결돼 있습니다. 요금제에 따라 데이터 요금이 나올 수 있으니 Wi-Fi 연결을 권장합니다.";

// kSCNetworkReachabilityFlagsIsWWAN (SystemConfiguration, iPhone only).
#define EXV_SC_FLAG_IS_WWAN (1u << 18)

// SystemConfiguration is not linked into this dylib (-framework list in build/ios/ios_offline_build.py
// has only Foundation/UIKit/CoreGraphics/QuartzCore/Python/zlib), so resolve it at runtime instead of
// requiring a new link entry. If it cannot be resolved we report "not cellular" and skip the warning.
static BOOL exv_upd_is_cellular(void) {
    typedef void *(*ExvSCCreateFn)(CFAllocatorRef, const char *);
    typedef Boolean (*ExvSCGetFlagsFn)(void *, uint32_t *);
    static ExvSCCreateFn s_create = NULL;
    static ExvSCGetFlagsFn s_getFlags = NULL;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        void *handle = dlopen("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration",
                              RTLD_LAZY);
        if (handle) {
            s_create = (ExvSCCreateFn)dlsym(handle, "SCNetworkReachabilityCreateWithName");
            s_getFlags = (ExvSCGetFlagsFn)dlsym(handle, "SCNetworkReachabilityGetFlags");
        }
    });
    if (!s_create || !s_getFlags) return NO;

    BOOL cellular = NO;
    void *ref = s_create(kCFAllocatorDefault, "0.0.0.0");
    if (ref) {
        uint32_t flags = 0;
        if (s_getFlags(ref, &flags)) {
            cellular = (flags & EXV_SC_FLAG_IS_WWAN) != 0;
        }
        CFRelease((CFTypeRef)ref);
    }
    return cellular;
}

// ---- App (.ipa) update prompt (SideStore / AltStore / Safari) -----------------------------------------------
static NSString *exv_url_query_encode(NSString *raw) {
    NSMutableCharacterSet *allowed = [[NSCharacterSet URLQueryAllowedCharacterSet] mutableCopy];
    [allowed removeCharactersInString:@":/?#[]@!$&'()*+,;="];
    return [raw stringByAddingPercentEncodingWithAllowedCharacters:allowed] ?: raw;
}

static void exv_open_external_url(NSString *urlStr, NSString *fallbackStr) {
    NSURL *url = [NSURL URLWithString:urlStr];
    NSURL *fbURL = fallbackStr.length > 0 ? [NSURL URLWithString:fallbackStr] : nil;
    if (!url) return;
    [[UIApplication sharedApplication] openURL:url options:@{} completionHandler:^(BOOL success) {
        if (!success && fbURL) {
            [[UIApplication sharedApplication] openURL:fbURL options:@{} completionHandler:nil];
        }
    }];
}

static void exv_upd_prompt_app_update(NSDictionary *iosApp) {
    NSString *ipaUrl = [iosApp[@"url"] isKindOfClass:[NSString class]] ? iosApp[@"url"] : nil;
    if (ipaUrl.length == 0) return;
    NSString *verName = [iosApp[@"versionName"] isKindOfClass:[NSString class]] ? iosApp[@"versionName"] :
                        ([iosApp[@"version"] isKindOfClass:[NSString class]] ? iosApp[@"version"] : @"새 버전");
    int verCode = [iosApp[@"versionCode"] respondsToSelector:@selector(intValue)] ? [iosApp[@"versionCode"] intValue] : 0;
    id appSizeObj = iosApp[@"size"];
    long long appSize = [appSizeObj respondsToSelector:@selector(longLongValue)] ? [appSizeObj longLongValue] : 0;

    UIWindow *win = exv_upd_active_window();
    UIViewController *vc = win ? exv_upd_top_vc(win) : nil;
    if (!vc || [vc isKindOfClass:[UIAlertController class]]) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.3 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            exv_upd_prompt_app_update(iosApp);
        });
        return;
    }

    NSString *encoded = exv_url_query_encode(ipaUrl);
    NSString *sideURL = [NSString stringWithFormat:@"sidestore://install?url=%@", encoded];
    NSString *altURL  = [NSString stringWithFormat:@"altstore://install?url=%@", encoded];

    NSString *msg = [NSString stringWithFormat:@"새로운 iOS 앱 버전(%@, build %d)이 출시되었습니다.\n원하는 방식으로 업데이트를 진행해 주세요.",
                     verName, verCode];
    if (appSize > 0) {
        // Same wording as the Android prompt: append the IPA size only when the manifest knows it.
        NSString *appVer = [iosApp[@"versionName"] isKindOfClass:[NSString class]] ? iosApp[@"versionName"] :
                           ([iosApp[@"version"] isKindOfClass:[NSString class]] ? iosApp[@"version"] : nil);
        if (appVer.length > 0 && ![appVer hasPrefix:@"v"]) {
            appVer = [@"v" stringByAppendingString:appVer];
        }
        if (appVer.length > 0) {
            msg = [msg stringByAppendingFormat:@"\n\n새 앱 %@: %@", appVer, exv_upd_size_text((uint64_t)appSize)];
        } else {
            msg = [msg stringByAppendingFormat:@"\n\n새 앱: %@", exv_upd_size_text((uint64_t)appSize)];
        }
    }
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"앱 업데이트 알림"
                                                                   message:msg
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"SideStore로 업데이트" style:UIAlertActionStyleDefault
                                            handler:^(UIAlertAction *a) {
        (void)a;
        exv_open_external_url(sideURL, ipaUrl);
        g_user_action_kind = 3;
        if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:@"AltStore로 업데이트" style:UIAlertActionStyleDefault
                                            handler:^(UIAlertAction *a) {
        (void)a;
        exv_open_external_url(altURL, ipaUrl);
        g_user_action_kind = 3;
        if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:@"Safari에서 IPA 다운로드" style:UIAlertActionStyleDefault
                                            handler:^(UIAlertAction *a) {
        (void)a;
        exv_open_external_url(ipaUrl, nil);
        g_user_action_kind = 3;
        if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:@"나중에" style:UIAlertActionStyleCancel
                                            handler:^(UIAlertAction *a) {
        (void)a;
        g_user_action_kind = 3;
        if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
    }]];
    [vc presentViewController:alert animated:YES completion:nil];
}

// ---- "Do you want to download?" prompt (mobile-data confirmation) -------------------------------------------
// Called from the updater thread. The alert is built and presented on the main thread; the answer is
// handed back through g_user_action_kind + g_user_action_sem, like the other prompts in this file
// (kind 3 = proceed with the download, kind 2 = skip this update, kind 1 = retry from the overlay).
static void exv_upd_prompt_download_attempt(BOOL firstInstall, uint64_t dataBytes, int attempt) {
    dispatch_async(dispatch_get_main_queue(), ^{
        UIWindow *win = exv_upd_active_window();
        UIViewController *vc = win ? exv_upd_top_vc(win) : nil;
        // Another alert (e.g. the app-update prompt shown first on a fresh install) may still be up;
        // wait for it to disappear instead of trying to stack a second presentation on it.
        if (!vc || [vc isKindOfClass:[UIAlertController class]]) {
            if (!firstInstall && attempt >= 30) {
                exvkr_ios_log("UPDATER prompt_download gave up after %d retries (vc=%p); deferring update", attempt, vc);
                g_user_action_kind = 2;
                __atomic_store_n(&g_dl_prompt_answered, 1, __ATOMIC_RELEASE);
                if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
                return;
            }
            // Window may not be created yet during earliest startup; retry shortly on main queue.
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.3 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
                exv_upd_prompt_download_attempt(firstInstall, dataBytes, attempt + 1);
            });
            return;
        }

        NSMutableString *msg = [NSMutableString string];
        if (firstInstall) {
            if (dataBytes > 0) {
                [msg appendFormat:@"게임 데이터 %@를 내려받습니다.", exv_upd_size_text(dataBytes)];
            } else {
                [msg appendString:@"게임 데이터(약 14GB)를 내려받습니다."];
            }
            [msg appendString:@"\n받는 동안 앱을 닫지 마세요."];
        } else {
            [msg appendFormat:@"새 게임 데이터: %@", exv_upd_size_text(dataBytes)];
        }
        if (exv_upd_is_cellular()) {
            [msg appendFormat:@"\n\n%@", EXV_UPD_CELLULAR_WARNING];
        }

        UIAlertController *alert =
            [UIAlertController alertControllerWithTitle:(firstInstall ? @"게임 데이터 다운로드" : @"업데이트가 있습니다")
                                                message:msg
                                         preferredStyle:UIAlertControllerStyleAlert];
        void (^proceed)(UIAlertAction *) = ^(UIAlertAction *a) {
            (void)a;
            __atomic_store_n(&g_dl_prompt_answered, 1, __ATOMIC_RELEASE);
            g_user_action_kind = 3;
            if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
        };
        if (firstInstall) {
            [alert addAction:[UIAlertAction actionWithTitle:@"받기" style:UIAlertActionStyleDefault handler:proceed]];
            [alert addAction:[UIAlertAction actionWithTitle:@"종료" style:UIAlertActionStyleCancel
                                                    handler:^(UIAlertAction *a) {
                (void)a;
                // This dylib has no app-exit path, so keep the blocking screen up and let the
                // existing retry button bring the question back instead of downloading.
                exv_upd_set_ui(YES, @"게임 데이터를 받지 않으면 게임을 시작할 수 없습니다.",
                               @"다시 받으려면 아래 [다시 시도]를 눌러 주세요.", 0.0f, YES);
            }]];
        } else {
            [alert addAction:[UIAlertAction actionWithTitle:@"지금 받기" style:UIAlertActionStyleDefault handler:proceed]];
            [alert addAction:[UIAlertAction actionWithTitle:@"나중에" style:UIAlertActionStyleCancel
                                                    handler:^(UIAlertAction *a) {
                (void)a;
                __atomic_store_n(&g_dl_prompt_answered, 1, __ATOMIC_RELEASE);
                g_user_action_kind = 2;
                if (g_user_action_sem) dispatch_semaphore_signal(g_user_action_sem);
                exvkr_ios_log("UPDATER user deferred the update download");
            }]];
        }
        [vc presentViewController:alert animated:YES completion:nil];
    });
}

// ---- Streaming HTTP Range Downloader (POSIX fd write, zero RAM buffering) -----------------------------------
@interface ExvStreamDownloader : NSObject <NSURLSessionDataDelegate, ExvCancellableTransfer> {
    int _fd;
    uint64_t _existing;
    uint64_t _expected;
    uint64_t _done;
    uint64_t _baseBytes;
    uint64_t _totalBytes;
    uint64_t _lastUiBytes;
    NSTimeInterval _lastUiTime;
    int _packIdx;
    int _packCount;
    BOOL _cancelledByUser;
    dispatch_semaphore_t _sem;
    NSError *_error;
    NSURLSession *_session;
    NSURLSessionDataTask *_task;
    NSString *_partPath;
    NSString *_rangeHeader;
}
- (BOOL)downloadURL:(NSString *)urlStr
             toPart:(NSString *)partPath
       expectedSize:(uint64_t)expected
          baseBytes:(uint64_t)baseBytes
         totalBytes:(uint64_t)totalBytes
            packIdx:(int)packIdx
          packCount:(int)packCount
              error:(NSError **)errOut;
- (void)cancelTransfer;
@end

@implementation ExvStreamDownloader

- (void)cancelTransfer {
    _cancelledByUser = YES;
    [_task cancel];
}

- (void)closeFd {
    if (_fd >= 0) {
        fsync(_fd);
        close(_fd);
        _fd = -1;
    }
}

- (BOOL)downloadURL:(NSString *)urlStr
             toPart:(NSString *)partPath
       expectedSize:(uint64_t)expected
          baseBytes:(uint64_t)baseBytes
         totalBytes:(uint64_t)totalBytes
            packIdx:(int)packIdx
          packCount:(int)packCount
              error:(NSError **)errOut {
    _fd = -1;
    _partPath = partPath;
    _expected = expected;
    _baseBytes = baseBytes;
    _totalBytes = totalBytes;
    _packIdx = packIdx;
    _packCount = packCount;
    _cancelledByUser = NO;
    _error = nil;
    _lastUiTime = 0.0;
    _lastUiBytes = 0;

    struct stat st;
    _existing = (stat(partPath.UTF8String, &st) == 0 && st.st_size > 0) ? (uint64_t)st.st_size : 0;
    if (_expected > 0 && _existing == _expected) return YES;
    if (_expected > 0 && _existing > _expected) {
        unlink(partPath.UTF8String);
        _existing = 0;
    }

    NSURL *url = [NSURL URLWithString:urlStr];
    if (!url) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:1 userInfo:@{
                NSLocalizedDescriptionKey: @"다운로드 URL이 올바르지 않습니다."
            }];
        }
        return NO;
    }

    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                   timeoutInterval:30.0];
    req.HTTPMethod = @"GET";
    [req setValue:@"ExviusOfflineKR-iOS/0.1.2" forHTTPHeaderField:@"User-Agent"];
    if (_existing > 0) {
        _rangeHeader = [NSString stringWithFormat:@"bytes=%llu-", (unsigned long long)_existing];
        [req setValue:_rangeHeader forHTTPHeaderField:@"Range"];
    } else {
        _rangeHeader = nil;
    }

    _done = _existing;
    _sem = dispatch_semaphore_create(0);
    _session = exv_upd_session_with_delegate(self, 30.0, 3600.0);
    g_active_downloader = self;
    _task = [_session dataTaskWithRequest:req];
    if (exv_upd_was_skipped()) {
        if (g_active_downloader == self) g_active_downloader = nil;
        [_session invalidateAndCancel];
        _session = nil;
        _task = nil;
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:2 userInfo:@{
                NSLocalizedDescriptionKey: @"사용자가 다운로드를 건너뛰었습니다."
            }];
        }
        return NO;
    }
    [_task resume];

    dispatch_semaphore_wait(_sem, DISPATCH_TIME_FOREVER);
    if (g_active_downloader == self) g_active_downloader = nil;
    [_session finishTasksAndInvalidate];
    _session = nil;
    _task = nil;
    [self closeFd];

    if (_error) {
        if (errOut) *errOut = _error;
        return NO;
    }
    if (_cancelledByUser || exv_upd_was_skipped()) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:2 userInfo:@{
                NSLocalizedDescriptionKey: @"사용자가 다운로드를 건너뛰었습니다."
            }];
        }
        return NO;
    }
    if (_expected > 0 && _done < _expected) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:3 userInfo:@{
                NSLocalizedDescriptionKey: @"연결이 조기에 종료되었습니다."
            }];
        }
        return NO;
    }
    return YES;
}

- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task
willPerformHTTPRedirection:(NSHTTPURLResponse *)response
        newRequest:(NSURLRequest *)request
 completionHandler:(void (^)(NSURLRequest *))completionHandler {
    (void)session;
    (void)task;
    (void)response;
    if (_rangeHeader.length > 0 && ![request valueForHTTPHeaderField:@"Range"]) {
        NSMutableURLRequest *m = [request mutableCopy];
        [m setValue:_rangeHeader forHTTPHeaderField:@"Range"];
        completionHandler(m);
    } else {
        completionHandler(request);
    }
}

- (void)URLSession:(NSURLSession *)session dataTask:(NSURLSessionDataTask *)dataTask
didReceiveResponse:(NSURLResponse *)response
 completionHandler:(void (^)(NSURLSessionResponseDisposition))completionHandler {
    (void)session;
    (void)dataTask;
    NSHTTPURLResponse *hr = [response isKindOfClass:[NSHTTPURLResponse class]] ? (NSHTTPURLResponse *)response : nil;
    NSInteger code = hr ? hr.statusCode : 0;
    BOOL append = NO;
    if (code == 206 && _existing > 0) {
        append = YES;
        _done = _existing;
    } else if (code == 200) {
        append = NO;
        _done = 0;
    } else {
        _error = [NSError errorWithDomain:@"ExvUpdater" code:code userInfo:@{
            NSLocalizedDescriptionKey: [NSString stringWithFormat:@"서버 응답 오류 (HTTP %ld)", (long)code]
        }];
        completionHandler(NSURLSessionResponseCancel);
        return;
    }

    int flags = O_WRONLY | O_CREAT | (append ? O_APPEND : O_TRUNC);
    _fd = open(_partPath.UTF8String, flags, 0644);
    if (_fd < 0) {
        _error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:@{
            NSLocalizedDescriptionKey: @"임시 다운로드 파일을 열지 못했습니다."
        }];
        completionHandler(NSURLSessionResponseCancel);
        return;
    }
    completionHandler(NSURLSessionResponseAllow);
}

- (void)URLSession:(NSURLSession *)session dataTask:(NSURLSessionDataTask *)dataTask didReceiveData:(NSData *)data {
    (void)session;
    if (_fd < 0 || _error || _cancelledByUser) return;
    const uint8_t *bytes = (const uint8_t *)data.bytes;
    size_t left = data.length;
    size_t off = 0;
    while (left > 0) {
        ssize_t w = write(_fd, bytes + off, left);
        if (w < 0) {
            if (errno == EINTR) continue;
            _error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:@{
                NSLocalizedDescriptionKey: @"저장 공간 부족 또는 파일 쓰기 오류가 발생했습니다."
            }];
            [dataTask cancel];
            return;
        }
        off += (size_t)w;
        left -= (size_t)w;
    }

    _done += data.length;
    if (_expected > 0 && _done > _expected) {
        _error = [NSError errorWithDomain:@"ExvUpdater" code:4 userInfo:@{
            NSLocalizedDescriptionKey: @"받은 데이터 크기가 예상보다 큽니다."
        }];
        [dataTask cancel];
        return;
    }

    NSTimeInterval now = CFAbsoluteTimeGetCurrent();
    if (_done - _lastUiBytes >= (1024 * 1024) || (now - _lastUiTime) >= 0.15 || (_expected > 0 && _done == _expected)) {
        _lastUiBytes = _done;
        _lastUiTime = now;
        uint64_t overall = _baseBytes + _done;
        float prog = _totalBytes > 0 ? (float)((double)overall / (double)_totalBytes) : 0.0f;
        NSString *st = [NSString stringWithFormat:@"게임 데이터를 내려받는 중 (%d/%d)\n%llu / %llu MB",
                        _packIdx, _packCount,
                        (unsigned long long)(overall / 1048576ULL),
                        (unsigned long long)(_totalBytes / 1048576ULL)];
        NSString *dt = [NSString stringWithFormat:@"현재 팩: %llu / %llu MB",
                        (unsigned long long)(_done / 1048576ULL),
                        (unsigned long long)(_expected / 1048576ULL)];
        exv_upd_set_ui(YES, st, dt, prog, NO);
    }
}

- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task didCompleteWithError:(NSError *)error {
    (void)session;
    (void)task;
    [self closeFd];
    if (error && !_error && !_cancelledByUser) {
        _error = error;
    }
    dispatch_semaphore_signal(_sem);
}

@end

// ---- Streaming SHA-256 verification -------------------------------------------------------------------------
static NSString *exv_file_sha256(NSString *path, int packIdx, int packCount, uint64_t fileSize, float baseProg, NSError **errOut) {
    int fd = open(path.UTF8String, O_RDONLY);
    if (fd < 0) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:@{
                NSLocalizedDescriptionKey: @"검증할 팩 파일을 열지 못했습니다."
            }];
        }
        return nil;
    }
    const size_t BUFSZ = 1024 * 1024;
    uint8_t *buf = (uint8_t *)malloc(BUFSZ);
    if (!buf) {
        close(fd);
        return nil;
    }

    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    uint64_t done = 0;
    uint64_t lastReport = 0;
    ssize_t n;
    while ((n = read(fd, buf, BUFSZ)) != 0) {
        if (n < 0) {
            if (errno == EINTR) continue;
            free(buf);
            close(fd);
            if (errOut) {
                *errOut = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:@{
                    NSLocalizedDescriptionKey: @"파일 해시 계산 중 읽기 오류가 발생했습니다."
                }];
            }
            return nil;
        }
        if (exv_upd_was_skipped()) {
            free(buf);
            close(fd);
            return nil;
        }
        CC_SHA256_Update(&ctx, buf, (CC_LONG)n);
        done += (uint64_t)n;
        if (done - lastReport >= (32ULL * 1024ULL * 1024ULL)) {
            lastReport = done;
            NSString *st = [NSString stringWithFormat:@"받은 게임 데이터를 검증하는 중 (%d/%d)...", packIdx, packCount];
            NSString *dt = [NSString stringWithFormat:@"%llu / %llu MB",
                            (unsigned long long)(done / 1048576ULL),
                            (unsigned long long)(fileSize / 1048576ULL)];
            exv_upd_set_ui(YES, st, dt, baseProg, NO);
        }
    }
    free(buf);
    close(fd);

    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(digest, &ctx);
    char hex[65];
    for (int i = 0; i < CC_SHA256_DIGEST_LENGTH; i++) {
        snprintf(hex + i * 2, 3, "%02x", digest[i]);
    }
    hex[64] = 0;
    return [NSString stringWithUTF8String:hex];
}

// ---- Streaming ZIP64 extractor ------------------------------------------------------------------------------
static uint16_t rd16(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}
static uint32_t rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static uint64_t rd64(const uint8_t *p) {
    return (uint64_t)rd32(p) | ((uint64_t)rd32(p + 4) << 32);
}

static NSString *exv_zip_destination(NSString *lapisDir, NSString *lapisSlash, NSString *name) {
    if (!name || name.length == 0) return nil;
    if ([name hasPrefix:@"/"] || [name containsString:@"\\"] || [name containsString:@":"]) return nil;
    NSArray<NSString *> *parts = [name componentsSeparatedByString:@"/"];
    for (NSString *part in parts) {
        if (part.length == 0 || [part isEqualToString:@"."] || [part isEqualToString:@".."]) {
            return nil;
        }
    }

    NSString *rel = nil;
    if ([name hasPrefix:@"static/"]) {
        rel = [@"exvius/data/" stringByAppendingString:name];
    } else if ([name isEqualToString:@"metadata/registry.json"]) {
        rel = @"exvius/data/registry.json";
    } else if ([name hasPrefix:@"ui_ko/"]) {
        rel = [@"exvius/" stringByAppendingString:name];
    } else if ([name hasPrefix:@"res/mst/"] || [name hasPrefix:@"res/flat/"]) {
        NSString *base = [name lastPathComponent];
        if (base.length == 0) return nil;
        rel = base;
    } else if (([name hasPrefix:@"ffbe/mst_ko/"] || [name hasPrefix:@"ffbe/flat_ko/"]) && parts.count == 3) {
        rel = name;
    } else {
        return nil;
    }

    NSString *target = [[lapisDir stringByAppendingPathComponent:rel] stringByStandardizingPath];
    if (![target hasPrefix:lapisSlash]) return nil;
    return target;
}

static BOOL exv_read_exact(int fd, uint8_t *buf, size_t n) {
    size_t got = 0;
    while (got < n) {
        ssize_t r = read(fd, buf + got, n - got);
        if (r < 0) {
            if (errno == EINTR) continue;
            return NO;
        }
        if (r == 0) return NO;
        got += (size_t)r;
    }
    return YES;
}

static BOOL exv_write_all(int fd, const uint8_t *buf, size_t n) {
    size_t off = 0;
    while (off < n) {
        ssize_t w = write(fd, buf + off, n - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            return NO;
        }
        off += (size_t)w;
    }
    return YES;
}

static void exv_unlink_index_variants(NSString *dir, NSString *base) {
    if (!dir.length || !base.length) return;
    NSString *p1 = [dir stringByAppendingPathComponent:[base stringByAppendingString:@".i"]];
    unlink(p1.UTF8String);
    NSString *stem = [base stringByDeletingPathExtension];
    if (stem.length > 0 && ![stem isEqualToString:base]) {
        NSString *p2 = [dir stringByAppendingPathComponent:[stem stringByAppendingString:@".i"]];
        unlink(p2.UTF8String);
    }
    NSRange us = [base rangeOfString:@"_"];
    if (us.location != NSNotFound && us.location + 1 < base.length) {
        NSString *token = [[base substringFromIndex:us.location + 1] stringByDeletingPathExtension];
        if (token.length > 0 && ![token isEqualToString:stem]) {
            NSString *p3 = [dir stringByAppendingPathComponent:[token stringByAppendingString:@".i"]];
            unlink(p3.UTF8String);
        }
    }
}

static BOOL exv_extract_zip64(NSString *zipPath, NSString *lapisDir, uint64_t expectedUnpacked,
                              int packIdx, int packCount, BOOL *corruptOut, NSError **errOut) {
    if (corruptOut) *corruptOut = NO;
    int zfd = open(zipPath.UTF8String, O_RDONLY);
    if (zfd < 0) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:@{
                NSLocalizedDescriptionKey: @"다운로드한 팩 파일을 열지 못했습니다.",
                @"ExvDiag": @[[NSString stringWithFormat:@"open_errno=%d", errno]]
            }];
        }
        return NO;
    }

    struct stat zst;
    if (fstat(zfd, &zst) != 0 || zst.st_size < 0) {
        int savedErr = errno;
        close(zfd);
        if (errOut) {
            *errOut = [NSError errorWithDomain:NSPOSIXErrorDomain code:savedErr userInfo:@{
                NSLocalizedDescriptionKey: @"다운로드한 팩 파일 크기를 확인하지 못했습니다.",
                @"ExvDiag": @[[NSString stringWithFormat:@"fstat_errno=%d", savedErr]]
            }];
        }
        return NO;
    }
    uint64_t zipFileSize = (uint64_t)zst.st_size;

    const size_t CHUNK = 256 * 1024;
    uint8_t *inbuf = (uint8_t *)malloc(CHUNK);
    uint8_t *outbuf = (uint8_t *)malloc(CHUNK);
    if (!inbuf || !outbuf) {
        free(inbuf);
        free(outbuf);
        close(zfd);
        return NO;
    }

    NSString *lapisStd = [lapisDir stringByStandardizingPath];
    NSString *lapisSlash = [lapisStd hasSuffix:@"/"] ? lapisStd : [lapisStd stringByAppendingString:@"/"];
    NSMutableSet<NSString *> *dirCache = [NSMutableSet set];
    NSMutableSet<NSString *> *seenNames = [NSMutableSet set];
    NSMutableSet<NSString *> *seenTargets = [NSMutableSet set];
    NSFileManager *fm = [NSFileManager defaultManager];

    uint64_t totalUnpacked = 0;
    uint64_t lastReportBytes = 0;
    off_t offset = 0;
    int entries = 0;
    int invalidatedCopies = 0;
    BOOL ok = YES;
    NSString *errMsg = nil;
    NSMutableArray<NSString *> *errDiag = [NSMutableArray array];
    BOOL isCorrupt = NO;

    for (;;) {
        if (exv_upd_was_skipped()) {
            ok = NO;
            errMsg = @"설치가 중단되었습니다.";
            break;
        }
        if (lseek(zfd, offset, SEEK_SET) != offset) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"ZIP 파일 오프셋 이동에 실패했습니다.";
            [errDiag addObject:[NSString stringWithFormat:@"lseek_off=%lld", (long long)offset]];
            break;
        }

        uint8_t hdr[30];
        if (!exv_read_exact(zfd, hdr, sizeof(hdr))) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"ZIP 헤더를 읽지 못했습니다.";
            [errDiag addObject:[NSString stringWithFormat:@"hdr_read_off=%lld", (long long)offset]];
            break;
        }

        uint32_t sig = rd32(hdr);
        if (sig == 0x02014b50u || sig == 0x06054b50u) {
            // Reached Central Directory / EOCD cleanly
            break;
        }
        if (sig != 0x04034b50u) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"손상된 ZIP 로컬 파일 헤더입니다.";
            [errDiag addObject:[NSString stringWithFormat:@"bad_sig=0x%08x", sig]];
            break;
        }

        entries++;
        if (entries > 100000) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"데이터 팩의 파일 개수가 너무 많습니다.";
            [errDiag addObject:@"too_many_entries"];
            break;
        }

        uint16_t flags   = rd16(hdr + 6);
        uint16_t comp    = rd16(hdr + 8);
        uint32_t crcExp  = rd32(hdr + 14);
        uint64_t csize   = rd32(hdr + 18);
        uint64_t usize   = rd32(hdr + 22);
        uint16_t fnlen   = rd16(hdr + 26);
        uint16_t exlen   = rd16(hdr + 28);

        if ((flags & 0x0001u) != 0) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"암호화된 ZIP 엔트리는 지원하지 않습니다.";
            [errDiag addObject:[NSString stringWithFormat:@"encrypted_flags=0x%04x", flags]];
            break;
        }
        if ((flags & 0x0008u) != 0) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"스트리밍 압축 해제에서 지원하지 않는 ZIP 플래그(bit 3)입니다.";
            [errDiag addObject:[NSString stringWithFormat:@"bit3_flags=0x%04x", flags]];
            break;
        }

        uint8_t *fnex = (uint8_t *)malloc((size_t)fnlen + (size_t)exlen + 1);
        if (!fnex) {
            ok = NO;
            errMsg = @"메모리가 부족합니다.";
            [errDiag addObject:@"oom_fnex"];
            break;
        }
        if (!exv_read_exact(zfd, fnex, (size_t)fnlen + (size_t)exlen)) {
            free(fnex);
            ok = NO;
            isCorrupt = YES;
            errMsg = @"ZIP 파일 이름/확장 필드를 읽지 못했습니다.";
            [errDiag addObject:@"fnex_read_fail"];
            break;
        }

        uint64_t origCsize = csize;
        uint64_t origUsize = usize;
        if (origCsize == 0xffffffffULL || origUsize == 0xffffffffULL) {
            BOOL gotUsize = (origUsize != 0xffffffffULL);
            BOOL gotCsize = (origCsize != 0xffffffffULL);
            size_t ep = 0;
            const uint8_t *ex = fnex + fnlen;
            while (ep + 4 <= (size_t)exlen) {
                uint16_t tag = rd16(ex + ep);
                uint16_t esz = rd16(ex + ep + 2);
                ep += 4;
                if (ep + esz > (size_t)exlen) break;
                if (tag == 0x0001u) {
                    size_t zp = ep;
                    if (!gotUsize && zp + 8 <= ep + esz) {
                        usize = rd64(ex + zp);
                        zp += 8;
                        gotUsize = YES;
                    }
                    if (!gotCsize && zp + 8 <= ep + esz) {
                        csize = rd64(ex + zp);
                        gotCsize = YES;
                    }
                    break;
                }
                ep += esz;
            }
            if (!gotUsize || !gotCsize) {
                free(fnex);
                ok = NO;
                isCorrupt = YES;
                errMsg = @"ZIP64 확장 헤더 파싱에 실패했습니다.";
                [errDiag addObject:@"zip64_extra_missing"];
                break;
            }
        }

        NSString *entryName = [[NSString alloc] initWithBytes:fnex length:fnlen encoding:NSUTF8StringEncoding];
        free(fnex);

        if (!entryName) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"잘못된 ZIP 엔트리 인코딩입니다.";
            [errDiag addObject:@"bad_entry_utf8"];
            break;
        }

        uint64_t headerSpan = 30ULL + (uint64_t)fnlen + (uint64_t)exlen;
        uint64_t curOff = (uint64_t)offset;
        if (curOff > zipFileSize ||
            headerSpan > zipFileSize - curOff ||
            csize > zipFileSize - curOff - headerSpan) {
            ok = NO;
            isCorrupt = YES;
            errMsg = @"ZIP 엔트리 오프셋이 파일 크기를 벗어납니다.";
            exvkr_ios_log("UPDATER zip offset OOB entry=%s off=%llu hdr=%llu csize=%llu fileSize=%llu",
                          entryName.UTF8String, (unsigned long long)curOff, (unsigned long long)headerSpan,
                          (unsigned long long)csize, (unsigned long long)zipFileSize);
            [errDiag addObject:[NSString stringWithFormat:@"entry=%@", [entryName lastPathComponent]]];
            [errDiag addObject:[NSString stringWithFormat:@"oob_csize=%llu_fsize=%llu",
                                (unsigned long long)csize, (unsigned long long)zipFileSize]];
            break;
        }
        off_t nextOffset = (off_t)(curOff + headerSpan + csize);

        @autoreleasepool {
            if ([entryName hasSuffix:@"/"]) {
                offset = nextOffset;
                continue;
            }
            if ([seenNames containsObject:entryName]) {
                ok = NO;
                isCorrupt = YES;
                errMsg = @"중복된 데이터 팩 엔트리가 있습니다.";
                [errDiag addObject:[NSString stringWithFormat:@"dup_entry=%@", [entryName lastPathComponent]]];
                break;
            }
            [seenNames addObject:entryName];

            NSString *dstPath = exv_zip_destination(lapisStd, lapisSlash, entryName);
            if (!dstPath) {
                ok = NO;
                isCorrupt = YES;
                errMsg = [NSString stringWithFormat:@"허용되지 않은 팩 경로: %@", entryName];
                [errDiag addObject:[NSString stringWithFormat:@"bad_path=%@", [entryName lastPathComponent]]];
                break;
            }
            if ([seenTargets containsObject:dstPath]) {
                ok = NO;
                isCorrupt = YES;
                errMsg = [NSString stringWithFormat:@"중복된 설치 대상 경로: %@", entryName];
                [errDiag addObject:[NSString stringWithFormat:@"dup_target=%@", [entryName lastPathComponent]]];
                break;
            }
            [seenTargets addObject:dstPath];
            if (comp != 0 && comp != 8) {
                ok = NO;
                isCorrupt = YES;
                errMsg = [NSString stringWithFormat:@"지원하지 않는 압축 방식(%u): %@", comp, entryName];
                [errDiag addObject:[NSString stringWithFormat:@"bad_comp=%u", comp]];
                break;
            }
            if (comp == 0 && csize != usize) {
                ok = NO;
                isCorrupt = YES;
                errMsg = @"비압축 ZIP 엔트리 크기가 일치하지 않습니다.";
                [errDiag addObject:[NSString stringWithFormat:@"stored_mismatch=%llu/%llu",
                                    (unsigned long long)csize, (unsigned long long)usize]];
                break;
            }

            NSString *parentDir = [dstPath stringByDeletingLastPathComponent];
            if (![dirCache containsObject:parentDir]) {
                if (![fm createDirectoryAtPath:parentDir withIntermediateDirectories:YES attributes:nil error:nil]) {
                    ok = NO;
                    errMsg = @"게임 데이터 폴더를 생성하지 못했습니다.";
                    [errDiag addObject:@"mkdir_fail"];
                    break;
                }
                [dirCache addObject:parentDir];
            }

            NSString *partialPath = [dstPath stringByAppendingString:@".installing"];
            int outfd = open(partialPath.UTF8String, O_WRONLY | O_CREAT | O_TRUNC, 0644);
            if (outfd < 0) {
                int savedErr = errno;
                ok = NO;
                errMsg = @"압축 해제 대상 파일을 만들지 못했습니다 (저장 공간 부족 가능).";
                [errDiag addObject:[NSString stringWithFormat:@"entry=%@", [entryName lastPathComponent]]];
                [errDiag addObject:[NSString stringWithFormat:@"out_open_errno=%d", savedErr]];
                break;
            }

            uint64_t written = 0;
            uint64_t compRem = csize;
            uint32_t crc = (uint32_t)crc32(0L, Z_NULL, 0);
            BOOL fileOk = YES;

            if (comp == 0) {
                while (compRem > 0) {
                    size_t want = compRem > CHUNK ? CHUNK : (size_t)compRem;
                    if (!exv_read_exact(zfd, inbuf, want)) {
                        fileOk = NO;
                        isCorrupt = YES;
                        errMsg = @"팩 파일 읽기에 실패했습니다.";
                        [errDiag addObject:[NSString stringWithFormat:@"stored_read_fail_rem=%llu", (unsigned long long)compRem]];
                        break;
                    }
                    if (!exv_write_all(outfd, inbuf, want)) {
                        int savedErr = errno;
                        fileOk = NO;
                        errMsg = @"게임 파일 쓰기에 실패했습니다 (저장 공간 확인).";
                        [errDiag addObject:[NSString stringWithFormat:@"stored_write_errno=%d", savedErr]];
                        break;
                    }
                    crc = (uint32_t)crc32(crc, inbuf, (uInt)want);
                    written += want;
                    compRem -= want;
                }
            } else {
                z_stream zs;
                memset(&zs, 0, sizeof(zs));
                int initRet = inflateInit2(&zs, -MAX_WBITS);
                if (initRet != Z_OK) {
                    fileOk = NO;
                    errMsg = @"zlib 초기화에 실패했습니다.";
                    exvkr_ios_log("UPDATER inflateInit2 fail entry=%s zret=%d", entryName.UTF8String, initRet);
                    [errDiag addObject:[NSString stringWithFormat:@"inflate_init=%d", initRet]];
                } else {
                    int zret = Z_OK;
                    while (zret != Z_STREAM_END) {
                        if (zs.avail_in == 0 && compRem > 0) {
                            size_t want = compRem > CHUNK ? CHUNK : (size_t)compRem;
                            if (!exv_read_exact(zfd, inbuf, want)) {
                                fileOk = NO;
                                isCorrupt = YES;
                                errMsg = @"압축 데이터 읽기에 실패했습니다.";
                                exvkr_ios_log("UPDATER inflate read fail entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu",
                                              entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                              (unsigned long long)compRem, (unsigned long long)written,
                                              (unsigned long long)usize);
                                [errDiag addObject:@"inflate_read_fail"];
                                break;
                            }
                            compRem -= want;
                            zs.next_in = inbuf;
                            zs.avail_in = (uInt)want;
                        }
                        zs.next_out = outbuf;
                        zs.avail_out = (uInt)CHUNK;
                        zret = inflate(&zs, Z_NO_FLUSH);
                        size_t have = CHUNK - (size_t)zs.avail_out;
                        if (have > 0) {
                            if (written > usize || (uint64_t)have > usize - written) {
                                fileOk = NO;
                                isCorrupt = YES;
                                errMsg = @"압축 해제 크기가 헤더 선언 크기를 초과했습니다.";
                                exvkr_ios_log("UPDATER inflate overflow entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu",
                                              entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                              (unsigned long long)compRem, (unsigned long long)written,
                                              (unsigned long long)usize);
                                [errDiag addObject:[NSString stringWithFormat:@"inflate_overflow=%llu+%zu/%llu",
                                                    (unsigned long long)written, have, (unsigned long long)usize]];
                                break;
                            }
                            if (!exv_write_all(outfd, outbuf, have)) {
                                int savedErr = errno;
                                fileOk = NO;
                                errMsg = @"압축 해제 파일 쓰기에 실패했습니다 (저장 공간 확인).";
                                exvkr_ios_log("UPDATER inflate write fail entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu errno=%d",
                                              entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                              (unsigned long long)compRem, (unsigned long long)written,
                                              (unsigned long long)usize, savedErr);
                                [errDiag addObject:[NSString stringWithFormat:@"inflate_write_errno=%d", savedErr]];
                                break;
                            }
                            crc = (uint32_t)crc32(crc, outbuf, (uInt)have);
                            written += have;
                        }
                        if (zret == Z_BUF_ERROR) {
                            if (zs.avail_in == 0 && compRem > 0) {
                                zret = Z_OK;
                                continue;
                            }
                            fileOk = NO;
                            isCorrupt = YES;
                            errMsg = @"압축 스트림이 조기에 종료되었습니다.";
                            exvkr_ios_log("UPDATER inflate truncated entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu",
                                          entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                          (unsigned long long)compRem, (unsigned long long)written,
                                          (unsigned long long)usize);
                            [errDiag addObject:[NSString stringWithFormat:@"zret=%d_truncated", zret]];
                            break;
                        }
                        if (zret != Z_OK && zret != Z_STREAM_END) {
                            fileOk = NO;
                            isCorrupt = YES;
                            errMsg = @"압축 해제(inflate)에 실패했습니다.";
                            exvkr_ios_log("UPDATER inflate fail entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu",
                                          entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                          (unsigned long long)compRem, (unsigned long long)written,
                                          (unsigned long long)usize);
                            [errDiag addObject:[NSString stringWithFormat:@"zret=%d", zret]];
                            break;
                        }
                        if (zret == Z_OK && zs.avail_in == 0 && compRem == 0 && have == 0) {
                            fileOk = NO;
                            isCorrupt = YES;
                            errMsg = @"압축 스트림이 완결되지 않았습니다.";
                            exvkr_ios_log("UPDATER inflate eof entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu",
                                          entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                          (unsigned long long)compRem, (unsigned long long)written,
                                          (unsigned long long)usize);
                            [errDiag addObject:@"inflate_eof"];
                            break;
                        }
                    }
                    if (fileOk && zret != Z_STREAM_END) {
                        fileOk = NO;
                        isCorrupt = YES;
                        errMsg = @"압축 스트림이 완결되지 않았습니다.";
                        exvkr_ios_log("UPDATER inflate incomplete entry=%s zret=%d avail_in=%u avail_out=%u compRem=%llu written=%llu usize=%llu",
                                      entryName.UTF8String, zret, zs.avail_in, zs.avail_out,
                                      (unsigned long long)compRem, (unsigned long long)written,
                                      (unsigned long long)usize);
                        [errDiag addObject:[NSString stringWithFormat:@"incomplete_zret=%d", zret]];
                    }
                    inflateEnd(&zs);
                }
            }

            close(outfd);
            if (!fileOk || written != usize || crc != crcExp) {
                exvkr_ios_log("UPDATER zip verify fail entry=%s fileOk=%d written=%llu usize=%llu crc=0x%08x exp=0x%08x",
                              entryName.UTF8String, (int)fileOk, (unsigned long long)written,
                              (unsigned long long)usize, crc, crcExp);
                [errDiag addObject:[NSString stringWithFormat:@"entry=%@", [entryName lastPathComponent]]];
                [errDiag addObject:[NSString stringWithFormat:@"written=%llu/%llu",
                                    (unsigned long long)written, (unsigned long long)usize]];
                if (crc != crcExp) {
                    [errDiag addObject:[NSString stringWithFormat:@"crc=0x%08x_exp=0x%08x", crc, crcExp]];
                }
                unlink(partialPath.UTF8String);
                ok = NO;
                if (!errMsg) {
                    isCorrupt = YES;
                    errMsg = [NSString stringWithFormat:@"파일 무결성 검증 실패: %@", entryName];
                }
                break;
            }
            if (rename(partialPath.UTF8String, dstPath.UTF8String) != 0) {
                int savedErr = errno;
                unlink(partialPath.UTF8String);
                ok = NO;
                errMsg = @"설치 파일을 최종 위치로 옮기지 못했습니다.";
                [errDiag addObject:[NSString stringWithFormat:@"entry=%@", [entryName lastPathComponent]]];
                [errDiag addObject:[NSString stringWithFormat:@"rename_errno=%d", savedErr]];
                break;
            }
            if ([entryName hasPrefix:@"res/mst/"] || [entryName hasPrefix:@"res/flat/"]) {
                NSString *subDir = [entryName hasPrefix:@"res/mst/"] ? @"ffbe/mst" : @"ffbe/flat";
                NSString *base = [entryName lastPathComponent];
                if (base.length > 0) {
                    NSString *cacheDir = [lapisStd stringByAppendingPathComponent:subDir];
                    NSString *cachedCopy = [cacheDir stringByAppendingPathComponent:base];
                    if (unlink(cachedCopy.UTF8String) == 0) {
                        invalidatedCopies++;
                    }
                    exv_unlink_index_variants(cacheDir, base);
                    exv_unlink_index_variants(lapisStd, base);
                }
            }

            totalUnpacked += written;
            if (totalUnpacked - lastReportBytes >= (16ULL * 1024ULL * 1024ULL) ||
                (expectedUnpacked > 0 && totalUnpacked == expectedUnpacked)) {
                lastReportBytes = totalUnpacked;
                float pct = expectedUnpacked > 0 ? (float)((double)totalUnpacked / (double)expectedUnpacked) : 0.0f;
                NSString *st = [NSString stringWithFormat:@"게임 데이터를 설치하는 중 (%d/%d): %.0f%%",
                                packIdx, packCount, pct * 100.0f];
                NSString *dt = [entryName lastPathComponent];
                exv_upd_set_ui(YES, st, dt, pct, NO);
            }
        }

        offset = nextOffset;
    }

    free(inbuf);
    free(outbuf);
    close(zfd);

    if (ok && expectedUnpacked > 0 && totalUnpacked != expectedUnpacked) {
        ok = NO;
        isCorrupt = YES;
        errMsg = @"설치된 데이터 총 크기가 매니페스트와 일치하지 않습니다.";
        [errDiag addObject:[NSString stringWithFormat:@"total_unpacked=%llu_exp=%llu",
                            (unsigned long long)totalUnpacked, (unsigned long long)expectedUnpacked]];
    }
    if (!ok) {
        if (corruptOut) *corruptOut = isCorrupt;
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:5 userInfo:@{
                NSLocalizedDescriptionKey: (errMsg ?: @"데이터 팩 설치에 실패했습니다."),
                @"ExvDiag": [errDiag copy]
            }];
        }
        return NO;
    }
    if (invalidatedCopies > 0) {
        exvkr_ios_log("UPDATER invalidated %d stale ffbe/{mst,flat} copies for pack %d/%d",
                      invalidatedCopies, packIdx, packCount);
    }
    return YES;
}

static void exv_delete_stale_index_files(NSString *lapisDir) {
    // Remove stale *.i index files from <Lapis>/ root and <Lapis>/ffbe/{mst,mst_ko,flat}/
    NSFileManager *fm = [NSFileManager defaultManager];
    NSArray<NSString *> *dirs = @[
        lapisDir,
        [lapisDir stringByAppendingPathComponent:@"ffbe/mst"],
        [lapisDir stringByAppendingPathComponent:@"ffbe/mst_ko"],
        [lapisDir stringByAppendingPathComponent:@"ffbe/flat"],
    ];
    int removed = 0;
    for (NSString *dir in dirs) {
        NSArray<NSString *> *items = [fm contentsOfDirectoryAtPath:dir error:nil];
        for (NSString *item in items) {
            if ([[item.pathExtension lowercaseString] isEqualToString:@"i"]) {
                NSString *p = [dir stringByAppendingPathComponent:item];
                BOOL isDir = NO;
                if ([fm fileExistsAtPath:p isDirectory:&isDir] && !isDir) {
                    if ([fm removeItemAtPath:p error:nil]) removed++;
                }
            }
        }
    }
    if (removed > 0) {
        exvkr_ios_log("UPDATER removed %d stale .i index files", removed);
    }
}

// ---- Registry & .i cleanup ----------------------------------------------------------------------------------
static void exv_apply_registry_and_cleanup(NSString *lapisDir) {
    NSString *regPath = [lapisDir stringByAppendingPathComponent:@"exvius/data/registry.json"];
    NSDictionary *reg = exv_read_json_dict(regPath);
    if (reg.count > 0) {
        NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
        int written = 0;
        for (id keyObj in reg) {
            if (![keyObj isKindOfClass:[NSString class]]) continue;
            NSString *k = (NSString *)keyObj;
            id valObj = reg[k];
            NSString *v = [valObj isKindOfClass:[NSString class]] ? (NSString *)valObj :
                          ([valObj respondsToSelector:@selector(stringValue)] ? [valObj stringValue] : nil);
            if (!v || ![k hasPrefix:@"keyF_"]) continue;
            [defaults setObject:v forKey:k];
            [defaults setObject:v forKey:[k substringFromIndex:3]]; // F_* used by iOS SaveLoadData
            written++;
        }
        [defaults setObject:@"valid" forKey:@"mst_downloaded_flg"];
        id mstVer = reg[@"keyF_MST_VERSION"];
        if (mstVer) {
            NSString *ms = [mstVer isKindOfClass:[NSString class]] ? (NSString *)mstVer : [mstVer stringValue];
            if (ms.length > 0) [defaults setObject:ms forKey:@"parent_mst_version"];
        }
        [defaults synchronize];
        exvkr_ios_log("UPDATER synced %d registry keys into NSUserDefaults", written);
    }

    exv_delete_stale_index_files(lapisDir);

    NSString *mstStamp = [lapisDir stringByAppendingPathComponent:@"exvius/mst_ko_patch.stamp"];
    NSString *storyStamp = [lapisDir stringByAppendingPathComponent:@"exvius/story_ko_patch.stamp"];
    int stampsRemoved = 0;
    if (unlink(mstStamp.UTF8String) == 0) stampsRemoved++;
    if (unlink(storyStamp.UTF8String) == 0) stampsRemoved++;
    if (stampsRemoved > 0) {
        exvkr_ios_log("UPDATER invalidated %d patch stamp(s) for fresh re-verification", stampsRemoved);
    }
}

// ---- Manifest & Update Flow ---------------------------------------------------------------------------------
static NSDictionary *exv_fetch_manifest(NSTimeInterval timeout, NSError **errOut) {
    NSString *urlStr = exv_upd_latest_url();
    NSURLComponents *comps = [NSURLComponents componentsWithString:urlStr];
    NSURL *url = nil;
    if (comps) {
        NSMutableArray<NSURLQueryItem *> *q = [NSMutableArray arrayWithArray:(comps.queryItems ?: @[])];
        long long ts = (long long)([[NSDate date] timeIntervalSince1970] * 1000.0);
        [q addObject:[NSURLQueryItem queryItemWithName:@"t" value:[NSString stringWithFormat:@"%lld", ts]]];
        comps.queryItems = q;
        url = comps.URL;
    } else {
        url = [NSURL URLWithString:urlStr];
    }
    if (!url) {
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:10 userInfo:@{
                NSLocalizedDescriptionKey: @"매니페스트 URL이 올바르지 않습니다."
            }];
        }
        return nil;
    }

    __block NSData *respData = nil;
    __block NSError *reqErr = nil;
    __block NSInteger status = 0;
    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    NSURLSession *sess = exv_upd_session_with_delegate(nil, timeout, timeout);
    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                   timeoutInterval:timeout];
    req.HTTPMethod = @"GET";
    [req setValue:@"ExviusOfflineKR-iOS/0.1.2" forHTTPHeaderField:@"User-Agent"];
    [req setValue:@"no-cache" forHTTPHeaderField:@"Cache-Control"];

    NSURLSessionDataTask *task = [sess dataTaskWithRequest:req completionHandler:^(NSData *d, NSURLResponse *r, NSError *e) {
        respData = d;
        reqErr = e;
        if ([r isKindOfClass:[NSHTTPURLResponse class]]) {
            status = ((NSHTTPURLResponse *)r).statusCode;
        }
        dispatch_semaphore_signal(sem);
    }];
    [task resume];

    long waited = dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, (int64_t)((timeout + 1.0) * NSEC_PER_SEC)));
    if (waited != 0) {
        [sess invalidateAndCancel];
        if (errOut) {
            *errOut = [NSError errorWithDomain:@"ExvUpdater" code:408 userInfo:@{
                NSLocalizedDescriptionKey: @"매니페스트 확인 시간이 초과되었습니다."
            }];
        }
        return nil;
    }
    [sess finishTasksAndInvalidate];

    if (reqErr || status != 200 || !respData) {
        if (errOut) {
            *errOut = reqErr ?: [NSError errorWithDomain:@"ExvUpdater" code:status userInfo:@{
                NSLocalizedDescriptionKey: [NSString stringWithFormat:@"매니페스트 다운로드 실패 (HTTP %ld)", (long)status]
            }];
        }
        return nil;
    }

    NSError *jsonErr = nil;
    id obj = [NSJSONSerialization JSONObjectWithData:respData options:0 error:&jsonErr];
    if (![obj isKindOfClass:[NSDictionary class]]) {
        if (errOut) {
            *errOut = jsonErr ?: [NSError errorWithDomain:@"ExvUpdater" code:11 userInfo:@{
                NSLocalizedDescriptionKey: @"매니페스트 JSON 형식이 올바르지 않습니다."
            }];
        }
        return nil;
    }
    return (NSDictionary *)obj;
}

static BOOL exv_validate_pack_list(NSArray *packs, NSString *assetsPrefix, NSUInteger minCount, long long minUnpacked);

static BOOL exv_validate_manifest(NSDictionary *manifest, NSString *assetsPrefix) {
    if (![manifest isKindOfClass:[NSDictionary class]]) return NO;
    id schema = manifest[@"schema"];
    id revision = manifest[@"revision"];
    if (![schema respondsToSelector:@selector(intValue)] || [schema intValue] != 1) return NO;
    if (![revision respondsToSelector:@selector(longLongValue)] || [revision longLongValue] < 1) return NO;

    if (!exv_validate_pack_list(manifest[@"packs"], assetsPrefix, 1, 1)) return NO;

    id migrations = manifest[@"migrations"];
    if (!migrations) return YES;
    if (![migrations isKindOfClass:[NSArray class]] || [(NSArray *)migrations count] > 100) return NO;
    for (id item in (NSArray *)migrations) {
        if (![item isKindOfClass:[NSDictionary class]]) return NO;
        NSDictionary *from = ((NSDictionary *)item)[@"from"];
        if (![from isKindOfClass:[NSDictionary class]] || from.count < 1) return NO;
        for (id key in from) {
            if (![key isKindOfClass:[NSString class]] ||
                [(NSString *)key stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]].length == 0 ||
                !exv_is_valid_sha256(from[key])) return NO;
        }
        if (!exv_validate_pack_list(((NSDictionary *)item)[@"deltaPacks"], assetsPrefix, 0, 0)) return NO;
    }
    return YES;
}

static BOOL exv_is_json_number(id v) {
    return [v isKindOfClass:[NSNumber class]] && CFGetTypeID((__bridge CFTypeRef)v) != CFBooleanGetTypeID();
}

static BOOL exv_is_valid_overlaps(id hints) {
    if (!hints) return YES;
    if (![hints isKindOfClass:[NSArray class]]) return NO;
    for (id h in (NSArray *)hints) {
        if (![h isKindOfClass:[NSString class]] ||
            [(NSString *)h stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]].length == 0)
            return NO;
    }
    return YES;
}

static BOOL exv_validate_pack_list(NSArray *packs, NSString *assetsPrefix, NSUInteger minCount, long long minUnpacked) {
    if (![packs isKindOfClass:[NSArray class]] || packs.count < minCount || packs.count > 1000) return NO;

    NSMutableSet<NSString *> *ids = [NSMutableSet set];
    for (id item in packs) {
        if (![item isKindOfClass:[NSDictionary class]]) return NO;
        NSDictionary *p = (NSDictionary *)item;
        NSString *pid = p[@"id"];
        NSString *url = p[@"url"];
        NSString *sha = p[@"sha256"];
        id sizeObj = p[@"size"];
        id unpObj = p[@"unpackedSize"];
        if (!exv_is_valid_pack_id(pid) || [ids containsObject:pid]) return NO;
        [ids addObject:pid];
        if (![url isKindOfClass:[NSString class]] || ![url hasPrefix:assetsPrefix]) return NO;
        if (!exv_is_valid_sha256(sha)) return NO;
        if (!exv_is_json_number(sizeObj) ||
            !([sizeObj longLongValue] >= 1 && [sizeObj longLongValue] < 2147483648LL)) return NO;
        if (!exv_is_json_number(unpObj) || [unpObj longLongValue] < minUnpacked) return NO;
        if (!exv_is_valid_overlaps(p[@"overlaps"])) return NO;
    }
    return YES;
}

static BOOL exv_is_pack_installed(NSDictionary *installedDict, NSDictionary *pack) {
    NSArray *packs = [installedDict[@"packs"] isKindOfClass:[NSArray class]] ? installedDict[@"packs"] : nil;
    if (!packs) return NO;
    NSString *pid = pack[@"id"];
    NSString *sha = pack[@"sha256"];
    for (id item in packs) {
        if (![item isKindOfClass:[NSDictionary class]]) continue;
        NSDictionary *row = (NSDictionary *)item;
        if ([pid isEqual:row[@"id"]] && [sha isEqual:row[@"sha256"]]) {
            return YES;
        }
    }
    return NO;
}

static NSIndexSet *exv_plan_packs(NSArray<NSDictionary *> *packs, NSDictionary *installed,
                                  NSSet<NSString *> *completed, BOOL delta) {
    NSUInteger n = packs.count;
    NSMutableIndexSet *extract = [NSMutableIndexSet indexSet];
    BOOL hasHints = NO;
    for (NSUInteger i = 0; i < n; i++) {
        if ([packs[i][@"overlaps"] isKindOfClass:[NSArray class]]) hasHints = YES;
        if (!delta && exv_is_pack_installed(installed, packs[i])) continue;
        [extract addIndex:i];
    }
    if (extract.count == 0) return [NSIndexSet indexSet];
    if (!delta) {
        if (!hasHints) {
            for (NSUInteger i = extract.firstIndex; i < n; i++) [extract addIndex:i];
        } else {
            for (NSUInteger i = 0; i < n; i++) {
                if (![extract containsIndex:i]) continue;
                NSArray *later = [packs[i][@"overlaps"] isKindOfClass:[NSArray class]] ? packs[i][@"overlaps"] : nil;
                for (id lid in later) {
                    if (![lid isKindOfClass:[NSString class]]) continue;
                    for (NSUInteger j = i + 1; j < n; j++) {
                        if ([lid isEqual:packs[j][@"id"]]) { [extract addIndex:j]; break; }
                    }
                }
            }
        }
    }
    for (NSUInteger i = 0; i < n; i++) {
        NSString *sha = packs[i][@"sha256"];
        if (sha && [completed containsObject:sha]) [extract removeIndex:i];
    }
    return extract;
}

static NSArray<NSDictionary *> *exv_match_migration(NSDictionary *manifest, NSDictionary *installed) {
    NSArray *migrations = [manifest[@"migrations"] isKindOfClass:[NSArray class]] ? manifest[@"migrations"] : nil;
    NSArray *rows = [installed[@"packs"] isKindOfClass:[NSArray class]] ? installed[@"packs"] : nil;
    if (migrations.count == 0 || rows.count == 0) return nil;
    NSMutableDictionary<NSString *, NSString *> *have = [NSMutableDictionary dictionary];
    for (id row in rows) {
        if (![row isKindOfClass:[NSDictionary class]]) continue;
        have[[row[@"id"] isKindOfClass:[NSString class]] ? row[@"id"] : @""] =
            [row[@"sha256"] isKindOfClass:[NSString class]] ? row[@"sha256"] : @"";
    }
    if (have.count == 0) return nil;
    NSArray *packs = manifest[@"packs"];
    NSUInteger present = 0;
    for (NSDictionary *pk in packs) {
        if ([have[pk[@"id"]] isEqual:pk[@"sha256"]]) present++;
    }
    if (packs.count > 0 && present == packs.count) return nil;
    for (NSDictionary *m in migrations) {
        if ([m[@"from"] isEqualToDictionary:have]) return m[@"deltaPacks"];
    }
    return nil;
}

static NSDictionary *exv_detect_ios_app_update(NSDictionary *manifest) {
    NSDictionary *iosApp = [manifest[@"iosApp"] isKindOfClass:[NSDictionary class]] ? manifest[@"iosApp"] : nil;
    if (!iosApp && [manifest[@"app"] isKindOfClass:[NSDictionary class]]) {
        NSDictionary *app = manifest[@"app"];
        NSString *url = [app[@"url"] isKindOfClass:[NSString class]] ? app[@"url"] : @"";
        if ([[url lowercaseString] hasSuffix:@".ipa"]) {
            iosApp = app;
        }
    }
    if (!iosApp) return nil;
    id vcObj = iosApp[@"versionCode"];
    NSString *url = [iosApp[@"url"] isKindOfClass:[NSString class]] ? iosApp[@"url"] : nil;
    if (![vcObj respondsToSelector:@selector(intValue)] || url.length == 0) return nil;
    if ([vcObj intValue] > exv_upd_app_version_code()) {
        return iosApp;
    }
    return nil;
}

static uint64_t exv_available_disk_bytes(NSString *path) {
    NSDictionary *attrs = [[NSFileManager defaultManager] attributesOfFileSystemForPath:path error:nil];
    NSNumber *freeNum = attrs[NSFileSystemFreeSize];
    return freeNum ? [freeNum unsignedLongLongValue] : 0ULL;
}

static NSString *exv_clear_pack_files(NSString *updatesDir, NSString *sha256) {
    NSString *prefix = [NSString stringWithFormat:@"data_%@", sha256];
    NSString *zipPath = [updatesDir stringByAppendingPathComponent:[prefix stringByAppendingString:@".zip"]];
    NSString *verPath = [updatesDir stringByAppendingPathComponent:[prefix stringByAppendingString:@".verified"]];
    NSString *prtPath = [updatesDir stringByAppendingPathComponent:[prefix stringByAppendingString:@".zip.part"]];
    unlink(zipPath.UTF8String);
    unlink(verPath.UTF8String);
    unlink(prtPath.UTF8String);
    return zipPath;
}

static void exv_write_progress_journal(NSString *progressP, long long manRev,
                                       NSSet<NSString *> *completedHashes, NSString *inProgressPackId) {
    NSMutableDictionary *journal = [NSMutableDictionary dictionaryWithDictionary:@{
        @"revision": @(manRev),
        @"completed": [completedHashes allObjects] ?: @[],
    }];
    if (inProgressPackId.length > 0) {
        journal[@"in_progress"] = inProgressPackId;
    }
    NSData *jData = [NSJSONSerialization dataWithJSONObject:journal options:0 error:nil];
    if (jData) {
        NSString *jStr = [[NSString alloc] initWithData:jData encoding:NSUTF8StringEncoding];
        if (jStr) exv_write_atomic_utf8(progressP, jStr, nil);
    }
}

static void exv_updater_worker(void) {
    @autoreleasepool {
        NSString *lapisDir = exv_upd_lapis_dir();
        if (!lapisDir) {
            exvkr_ios_log("UPDATER cannot resolve Lapis directory, skipping");
            exv_upd_mark_ready();
            return;
        }

        NSString *dataDir      = [lapisDir stringByAppendingPathComponent:@"exvius/data"];
        NSString *updatesDir   = [lapisDir stringByAppendingPathComponent:@"exvius/updates"];
        NSString *installedP   = [dataDir stringByAppendingPathComponent:@"installed.json"];
        NSString *pendingP     = [dataDir stringByAppendingPathComponent:@"pending.json"];
        NSString *progressP    = [dataDir stringByAppendingPathComponent:@"install-progress.json"];
        NSString *fUnitPath    = [dataDir stringByAppendingPathComponent:@"static/mst_decoded/F_UNIT_MST.ndjson"];
        NSFileManager *fm      = [NSFileManager defaultManager];

        [fm createDirectoryAtPath:dataDir withIntermediateDirectories:YES attributes:nil error:nil];
        [fm createDirectoryAtPath:updatesDir withIntermediateDirectories:YES attributes:nil error:nil];

        for (;;) {
            // res/mst/*.dat archives extract to <Lapis>/<name>.dat; the engine also scans res/mst, ffbe/mst, ffbe/mst_ko.
            // Require a non-empty JP master .dat file so a device missing it (or holding a 0-byte/dir placeholder)
            // is not treated as ready. Re-checked every iteration because the files can appear/change while retrying.
            NSArray<NSString *> *requiredMstPaths = @[
                [lapisDir stringByAppendingPathComponent:@"Ver20_4Qz7qK51.dat"],
                [lapisDir stringByAppendingPathComponent:@"res/mst/Ver20_4Qz7qK51.dat"],
                [lapisDir stringByAppendingPathComponent:@"ffbe/mst/Ver20_4Qz7qK51.dat"],
                [lapisDir stringByAppendingPathComponent:@"ffbe/mst_ko/Ver20_4Qz7qK51.dat"],
            ];
            BOOL requiredMstPresent = NO;
            for (NSString *mstPath in requiredMstPaths) {
                BOOL isDir = NO;
                if ([fm fileExistsAtPath:mstPath isDirectory:&isDir] && !isDir &&
                    [[fm attributesOfItemAtPath:mstPath error:nil] fileSize] > 0) {
                    requiredMstPresent = YES;
                    break;
                }
            }
            NSDictionary *installed = exv_read_json_dict(installedP);
            NSDictionary *pendingManifest = exv_read_json_dict(pendingP);
            BOOL installedReady = (installed != nil) && [fm fileExistsAtPath:fUnitPath] && requiredMstPresent;
            BOOL hasPartial = [fm fileExistsAtPath:progressP];
            BOOL mustFinish = (!installedReady || hasPartial);
            BOOL didExtractAny = hasPartial;
            BOOL gameWasReady = (exvkr_ios_py_is_active() || exvkr_ios_updater_is_ready()) ? YES : NO;
            exv_upd_set_can_skip(installedReady && !hasPartial && !didExtractAny);

            if (exv_upd_was_skipped()) {
                exv_upd_mark_ready();
                return;
            }

            if (mustFinish || pendingManifest != nil) {
                NSString *prepMsg = pendingManifest
                    ? @"대기 중인 게임 데이터 업데이트를 준비하는 중..."
                    : (hasPartial ? @"중단된 게임 데이터 설치를 이어서 진행하는 중..." : @"최신 게임 데이터 정보를 확인하는 중...");
                exv_upd_set_ui(YES, prepMsg, pendingManifest ? @"" : exv_upd_latest_url(), 0.0f, NO);
            }

            NSDictionary *manifest = pendingManifest;
            if (!manifest) {
                uint64_t checkTok = 0;
                if (!mustFinish) {
                    checkTok = __atomic_add_fetch(&g_check_overlay_gen, 1, __ATOMIC_RELEASE);
                    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.25 * NSEC_PER_SEC)),
                                   dispatch_get_main_queue(), ^{
                        if (!exvkr_ios_updater_is_ready() &&
                            __atomic_load_n(&g_check_overlay_gen, __ATOMIC_ACQUIRE) == checkTok &&
                            !g_overlay_wanted) {
                            g_overlay_wanted = YES;
                            g_ui_status = @"업데이트 확인 중...";
                            g_ui_detail = @"최신 게임 데이터 정보를 확인하고 있습니다.";
                            g_ui_progress = 0.0f;
                            g_ui_show_retry = NO;
                            exv_upd_refresh_ui_on_main();
                        }
                    });
                }
                NSError *err = nil;
                // Cold-start pre-check BEFORE exv_upd_mark_ready(): if a new data pack exists,
                // install it immediately on this launch (0 reboots) instead of staging pending.json.
                manifest = exv_fetch_manifest(mustFinish ? 20.0 : 6.0, &err);
                if (!mustFinish) {
                    __atomic_add_fetch(&g_check_overlay_gen, 1, __ATOMIC_RELEASE);
                }
                if (!manifest) {
                    if (!mustFinish) {
                        exvkr_ios_log("UPDATER offline or manifest fetch failed (%s), using installed revision %lld",
                                      (err.localizedDescription ?: @"").UTF8String,
                                      (long long)[installed[@"revision"] longLongValue]);
                        exv_upd_mark_ready();
                        return;
                    }
                    exvkr_ios_log("UPDATER manifest error (partial=%d): %s",
                                  (int)hasPartial, (err.localizedDescription ?: @"").UTF8String);
                    if (!exv_upd_is_env_nserror(err)) {
                        exv_upd_report_error(
                            lapisDir, @"manifest", nil,
                            [NSString stringWithFormat:@"code=%ld", (long)(err ? err.code : 0)],
                            @[
                                [NSString stringWithFormat:@"domain=%@", err.domain ?: @"none"],
                                [NSString stringWithFormat:@"code=%ld", (long)(err ? err.code : 0)],
                                [NSString stringWithFormat:@"partial=%d", (int)hasPartial],
                            ]);
                    }
                    exv_upd_set_ui(YES,
                                   [NSString stringWithFormat:@"매니페스트를 불러오지 못했습니다.\n%@",
                                    err.localizedDescription ?: @"네트워크 연결을 확인해 주세요."],
                                   @"", 0.0f, YES);
                    g_user_action_kind = 0;
                    dispatch_semaphore_wait(g_user_action_sem, DISPATCH_TIME_FOREVER);
                    if (exv_upd_was_skipped()) {
                        exv_upd_mark_ready();
                        return;
                    }
                    continue;
                }
            }

            NSString *assetsPrefix = exv_upd_assets_prefix();
            if (!exv_validate_manifest(manifest, assetsPrefix)) {
                exvkr_ios_log("UPDATER invalid manifest schema/pack entries");
                exv_upd_report_error(
                    lapisDir, @"schema", nil, @"invalid_manifest",
                    @[
                        [NSString stringWithFormat:@"partial=%d", (int)hasPartial],
                        [NSString stringWithFormat:@"installed=%d", (int)installedReady],
                    ]);
                if (!mustFinish) {
                    exv_upd_mark_ready();
                    return;
                }
                exv_upd_set_ui(YES, @"업데이트 매니페스트 형식이 올바르지 않습니다.", @"", 0.0f, YES);
                g_user_action_kind = 0;
                dispatch_semaphore_wait(g_user_action_sem, DISPATCH_TIME_FOREVER);
                if (exv_upd_was_skipped()) {
                    exv_upd_mark_ready();
                    return;
                }
                continue;
            }

            NSDictionary *iosApp = exv_detect_ios_app_update(manifest);

            long long manRev = [manifest[@"revision"] longLongValue];
            long long curRev = [installed[@"revision"] longLongValue];
            int minAppVC = [manifest[@"minAppVersionCode"] respondsToSelector:@selector(intValue)]
                               ? [manifest[@"minAppVersionCode"] intValue]
                               : 0;
            int myVC = exv_upd_app_version_code();

            if (minAppVC > myVC) {
                if (iosApp) {
                    dispatch_async(dispatch_get_main_queue(), ^{
                        g_pending_ios_app = iosApp;
                        g_ui_show_update_btn = YES;
                        exv_upd_prompt_app_update(iosApp);
                    });
                }
                if (!mustFinish) {
                    exvkr_ios_log("UPDATER minAppVersionCode=%d > current=%d; keeping existing install", minAppVC, myVC);
                    exv_upd_mark_ready();
                    return;
                }
                exv_upd_set_ui(YES,
                               [NSString stringWithFormat:@"새 앱 버전(build %d 이상)이 필요합니다.\n현재 버전: build %d",
                                minAppVC, myVC],
                               @"", 0.0f, YES);
                g_user_action_kind = 0;
                dispatch_semaphore_wait(g_user_action_sem, DISPATCH_TIME_FOREVER);
                if (exv_upd_was_skipped()) {
                    exv_upd_mark_ready();
                    return;
                }
                continue;
            }

            // A stale manifest can have different pack hashes. Never use it to
            // replace a complete, newer installation. Preserve recovery of partial installs.
            BOOL olderManifest = !mustFinish && manRev < curRev;
            NSArray<NSDictionary *> *migrationPacks = olderManifest ? nil : exv_match_migration(manifest, installed);
            BOOL migrated = (migrationPacks != nil);
            NSArray<NSDictionary *> *packs = migrated ? migrationPacks : manifest[@"packs"];
            BOOL needUpdate = (mustFinish || migrated || manRev > curRev);
            if (!needUpdate && !olderManifest) {
                for (NSDictionary *pk in packs) {
                    if (!exv_is_pack_installed(installed, pk)) {
                        needUpdate = YES;
                        break;
                    }
                }
            }
            if (!needUpdate) {
                if (iosApp) {
                    dispatch_async(dispatch_get_main_queue(), ^{
                        g_pending_ios_app = iosApp;
                        g_ui_show_update_btn = YES;
                        exv_upd_prompt_app_update(iosApp);
                    });
                }
                // A pending.json left from a previous launch no longer has anything to install (we are
                // up-to-date), so drop it; otherwise the UI keeps showing "preparing update" and the stale
                // journal can wedge later launches.
                if (pendingManifest) {
                    [fm removeItemAtPath:pendingP error:nil];
                    exvkr_ios_log("UPDATER removed stale pending.json (revision %lld)", manRev);
                }
                if (olderManifest) {
                    exvkr_ios_log("UPDATER kept installed revision %lld, ignored older revision %lld", curRev, manRev);
                } else {
                    exvkr_ios_log("UPDATER up-to-date (revision %lld, %lu packs)", manRev, (unsigned long)packs.count);
                }
                exv_upd_mark_ready();
                return;
            }
            if (iosApp) {
                g_user_action_kind = 0;
                dispatch_async(dispatch_get_main_queue(), ^{
                    g_pending_ios_app = iosApp;
                    g_ui_show_update_btn = YES;
                    exv_upd_prompt_app_update(iosApp);
                });
                if (!mustFinish) {
                    // Wait up to 30s so the app-update alert finishes before presenting the data-update alert.
                    dispatch_semaphore_wait(g_user_action_sem,
                                            dispatch_time(DISPATCH_TIME_NOW, (int64_t)(30 * NSEC_PER_SEC)));
                    if (exv_upd_was_skipped()) {
                        exv_upd_mark_ready();
                        return;
                    }
                }
            }

            // Load install-progress.json journal for resume across packs
            NSDictionary *journal = exv_read_json_dict(progressP);
            NSMutableSet<NSString *> *completedHashes = [NSMutableSet set];
            if (journal && [journal[@"revision"] longLongValue] == manRev &&
                [journal[@"completed"] isKindOfClass:[NSArray class]]) {
                for (id h in journal[@"completed"]) {
                    if ([h isKindOfClass:[NSString class]]) [completedHashes addObject:h];
                }
            }

            NSIndexSet *plan = exv_plan_packs(packs, installed, completedHashes, migrated);
            if (!requiredMstPresent) {
                // installed.json still lists every pack when only the master .dat is missing (or is a
                // 0-byte file/directory), so exv_plan_packs would skip the master pack and extraction
                // would finish without restoring it. Force re-extraction of the ko-master-* pack(s) only.
                NSMutableIndexSet *forcedPlan = [plan mutableCopy];
                for (NSUInteger pi = 0; pi < packs.count; pi++) {
                    NSString *pid = [packs[pi][@"id"] isKindOfClass:[NSString class]] ? packs[pi][@"id"] : @"";
                    if ([pid hasPrefix:@"ko-master-"]) [forcedPlan addIndex:pi];
                }
                plan = forcedPlan;
            }

            uint64_t totalBytes = 0;
            uint64_t transferred = 0;
            for (NSDictionary *pk in packs) {
                totalBytes += (uint64_t)[pk[@"size"] longLongValue];
            }

            // What the user actually has to download. Tell the size and get consent before any transfer.
            uint64_t requiredBytes = 0;
            for (NSUInteger pi = plan.firstIndex; pi != NSNotFound; pi = [plan indexGreaterThanIndex:pi]) {
                requiredBytes += (uint64_t)[packs[pi][@"size"] longLongValue];
            }

            if (requiredBytes > 0) {
                BOOL answered = NO;
                while (!answered) {
                    g_user_action_kind = 0;
                    __atomic_store_n(&g_dl_prompt_answered, 0, __ATOMIC_RELEASE);
                    // Block deferral ("나중에") on first install OR partial install so the update finishes cleanly.
                    exv_upd_prompt_download_attempt(mustFinish, requiredBytes, 0);
                    for (;;) {
                        if (exv_upd_was_skipped()) {
                            exv_upd_mark_ready();
                            return;
                        }
                        if (__atomic_load_n(&g_dl_prompt_answered, __ATOMIC_ACQUIRE)) break;
                        // kind 1 without an answer = "다시 시도" on the must-download screen below.
                        if (g_user_action_kind == 1) break;
                        // Re-check every 0.5s so a lost signal cannot strand the updater.
                        dispatch_semaphore_wait(g_user_action_sem,
                                                dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.5 * NSEC_PER_SEC)));
                    }
                    if (__atomic_load_n(&g_dl_prompt_answered, __ATOMIC_ACQUIRE)) {
                        if (g_user_action_kind == 2 && !mustFinish) {
                            exvkr_ios_log("UPDATER user deferred %llu MB of game data (revision %lld)",
                                          (unsigned long long)(requiredBytes / 1048576ULL), manRev);
                            exv_upd_mark_ready();
                            return;
                        }
                        if (g_user_action_kind == 3) {
                            answered = YES;
                            // Clear a permit left from this handshake so later waits (resume/retry
                            // screens) still block for the user instead of returning immediately.
                            while (dispatch_semaphore_wait(g_user_action_sem, DISPATCH_TIME_NOW) == 0) { }
                        }
                    }
                    // Otherwise "종료" then "다시 시도" was pressed: ask again instead of downloading.
                }
                // Re-check right before touching live data: the engine may have come up while the prompt was open.
                if (!gameWasReady && exvkr_ios_py_is_active()) gameWasReady = YES;
                if (gameWasReady) {
                    // Do not overwrite live game files while the engine is running; stage pending.json for next cold start.
                    NSData *manData = [NSJSONSerialization dataWithJSONObject:manifest options:0 error:nil];
                    NSString *manStr = manData ? [[NSString alloc] initWithData:manData encoding:NSUTF8StringEncoding] : nil;
                    if (manStr) exv_write_atomic_utf8(pendingP, manStr, nil);
                    dispatch_async(dispatch_get_main_queue(), ^{
                        UIWindow *win = exv_upd_active_window();
                        UIViewController *vc = win ? exv_upd_top_vc(win) : nil;
                        if (vc && ![vc isKindOfClass:[UIAlertController class]]) {
                            UIAlertController *ac = [UIAlertController alertControllerWithTitle:@"재실행 필요"
                                message:@"새 게임 데이터를 안전하게 설치하려면 앱을 완전히 종료한 뒤 다시 실행해 주세요."
                                preferredStyle:UIAlertControllerStyleAlert];
                            [ac addAction:[UIAlertAction actionWithTitle:@"확인" style:UIAlertActionStyleDefault handler:nil]];
                            [vc presentViewController:ac animated:YES completion:nil];
                        }
                    });
                    return;
                }
                exv_upd_set_ui(YES, @"게임 데이터를 내려받을 준비를 하고 있습니다.", @"", 0.0f, NO);
            }

            BOOL packFailed = NO;
            NSString *failMessage = nil;
            int packCount = (int)packs.count;

            for (int i = 0; i < packCount; i++) {
                if (exv_upd_was_skipped()) {
                    exv_upd_mark_ready();
                    return;
                }

                NSDictionary *pk = packs[(NSUInteger)i];
                NSString *packId = [pk[@"id"] isKindOfClass:[NSString class]] ? pk[@"id"] : @"unknown";
                NSString *sha = pk[@"sha256"];
                uint64_t pSize = (uint64_t)[pk[@"size"] longLongValue];
                uint64_t pUnpacked = (uint64_t)[pk[@"unpackedSize"] longLongValue];

                if (![plan containsIndex:(NSUInteger)i]) {
                    transferred += pSize;
                    continue;
                }

                uint64_t remainingUnpacked = 0;
                for (NSUInteger j = (NSUInteger)i; j != NSNotFound; j = [plan indexGreaterThanIndex:j]) {
                    remainingUnpacked += (uint64_t)[packs[j][@"unpackedSize"] longLongValue];
                }

                uint64_t needed = pSize + remainingUnpacked;
                uint64_t avail = exv_available_disk_bytes(lapisDir);
                if (avail > 0 && avail < needed) {
                    packFailed = YES;
                    failMessage = [NSString stringWithFormat:@"남은 저장 공간이 부족합니다.\n%llu MB 이상 필요하지만 여유 공간은 %llu MB입니다.",
                                   (unsigned long long)(needed / 1048576ULL),
                                   (unsigned long long)(avail / 1048576ULL)];
                    break;
                }

                NSString *keyPrefix = [NSString stringWithFormat:@"data_%@", sha];
                NSString *zipPath = [updatesDir stringByAppendingPathComponent:[keyPrefix stringByAppendingString:@".zip"]];
                NSString *partPath = [zipPath stringByAppendingString:@".part"];
                NSString *verPath = [updatesDir stringByAppendingPathComponent:[keyPrefix stringByAppendingString:@".verified"]];

                struct stat zst;
                BOOL haveZip = (stat(zipPath.UTF8String, &zst) == 0 && (uint64_t)zst.st_size == pSize);
                NSString *verText = [NSString stringWithContentsOfFile:verPath encoding:NSUTF8StringEncoding error:nil];
                BOOL verified = haveZip && [verText isEqualToString:sha];

                if (!verified) {
                    if (!haveZip) {
                        exv_upd_set_ui(YES,
                                       [NSString stringWithFormat:@"게임 데이터를 내려받는 중 (%d/%d)\n%llu / %llu MB",
                                        i + 1, packCount,
                                        (unsigned long long)(transferred / 1048576ULL),
                                        (unsigned long long)(totalBytes / 1048576ULL)],
                                       [pk[@"url"] lastPathComponent],
                                       totalBytes > 0 ? (float)((double)transferred / (double)totalBytes) : 0.0f,
                                       NO);

                        NSError *dlErr = nil;
                        for (int attempt = 0; attempt < 3; attempt++) {
                            if (attempt > 0) {
                                sleep(1u << attempt); // 2s, 4s
                            }
                            if (exv_upd_was_skipped()) {
                                exv_upd_mark_ready();
                                return;
                            }
                            dlErr = nil;
                            ExvStreamDownloader *dl = [[ExvStreamDownloader alloc] init];
                            if ([dl downloadURL:pk[@"url"]
                                         toPart:partPath
                                   expectedSize:pSize
                                      baseBytes:transferred
                                     totalBytes:totalBytes
                                        packIdx:i + 1
                                      packCount:packCount
                                          error:&dlErr]) {
                                break;
                            }
                        }
                        if (dlErr) {
                            if (exv_upd_was_skipped()) {
                                exv_upd_mark_ready();
                                return;
                            }
                            if (!exv_upd_is_env_nserror(dlErr)) {
                                exv_upd_report_error(
                                    lapisDir, @"download", packId,
                                    [NSString stringWithFormat:@"domain=%@ code=%ld", dlErr.domain ?: @"none", (long)dlErr.code],
                                    @[
                                        [NSString stringWithFormat:@"pack_idx=%d/%d", i + 1, packCount],
                                        [NSString stringWithFormat:@"domain=%@", dlErr.domain ?: @"none"],
                                        [NSString stringWithFormat:@"code=%ld", (long)dlErr.code],
                                    ]);
                            }
                            packFailed = YES;
                            failMessage = [NSString stringWithFormat:@"팩 %d/%d 다운로드에 실패했습니다.\n%@",
                                           i + 1, packCount, dlErr.localizedDescription ?: @"연결을 확인해 주세요."];
                            break;
                        }

                        struct stat pst;
                        if (stat(partPath.UTF8String, &pst) != 0 || (uint64_t)pst.st_size != pSize) {
                            long long gotSz = (stat(partPath.UTF8String, &pst) == 0) ? (long long)pst.st_size : -1;
                            if (gotSz > (long long)pSize) {
                                unlink(partPath.UTF8String);
                            }
                            exv_upd_report_error(
                                lapisDir, @"download", packId, @"part_size_mismatch",
                                @[
                                    [NSString stringWithFormat:@"got=%lld", gotSz],
                                    [NSString stringWithFormat:@"exp=%llu", (unsigned long long)pSize],
                                ]);
                            packFailed = YES;
                            failMessage = @"받은 팩 파일 크기가 일치하지 않습니다. 다시 시도해 주세요.";
                            break;
                        }
                        unlink(zipPath.UTF8String);
                        if (rename(partPath.UTF8String, zipPath.UTF8String) != 0) {
                            int savedErr = errno;
                            exv_upd_report_error(
                                lapisDir, @"download", packId,
                                [NSString stringWithFormat:@"rename_errno=%d", savedErr],
                                @[[NSString stringWithFormat:@"errno=%d", savedErr]]);
                            packFailed = YES;
                            failMessage = @"다운로드한 팩 파일을 저장하지 못했습니다.";
                            break;
                        }
                    }

                    float baseProg = totalBytes > 0 ? (float)((double)(transferred + pSize) / (double)totalBytes) : 0.0f;
                    exv_upd_set_ui(YES,
                                   [NSString stringWithFormat:@"받은 게임 데이터를 검증하는 중 (%d/%d)...", i + 1, packCount],
                                   [pk[@"url"] lastPathComponent], baseProg, NO);

                    NSError *hashErr = nil;
                    NSString *gotSha = exv_file_sha256(zipPath, i + 1, packCount, pSize, baseProg, &hashErr);
                    if (exv_upd_was_skipped()) {
                        exv_upd_mark_ready();
                        return;
                    }
                    if (!gotSha || ![gotSha isEqualToString:sha]) {
                        exv_clear_pack_files(updatesDir, sha);
                        if (!exv_upd_is_env_nserror(hashErr)) {
                            exv_upd_report_error(
                                lapisDir, @"sha256", packId,
                                hashErr ? [NSString stringWithFormat:@"read_errno=%ld", (long)hashErr.code] : @"sha256_mismatch",
                                @[
                                    [NSString stringWithFormat:@"pack_idx=%d/%d", i + 1, packCount],
                                    [NSString stringWithFormat:@"size=%llu", (unsigned long long)pSize],
                                ]);
                        }
                        packFailed = YES;
                        failMessage = @"게임 데이터 무결성(SHA-256) 검증에 실패했습니다. 다시 시도해 주세요.";
                        break;
                    }
                    exv_write_atomic_utf8(verPath, sha, nil);
                }

                // Commit point: once we touch .i files or extract entries, skipping is forbidden until completion.
                if (!exv_upd_try_commit_extract()) {
                    exv_upd_mark_ready();
                    return;
                }
                exv_write_progress_journal(progressP, manRev, completedHashes, packId);
                didExtractAny = YES;
                hasPartial = YES;
                mustFinish = YES;

                exv_delete_stale_index_files(lapisDir);

                exv_upd_set_ui(YES,
                               [NSString stringWithFormat:@"게임 데이터를 설치하는 중 (%d/%d)...", i + 1, packCount],
                               [pk[@"url"] lastPathComponent], 0.0f, NO);

                BOOL corrupt = NO;
                NSError *extErr = nil;
                if (!exv_extract_zip64(zipPath, lapisDir, pUnpacked, i + 1, packCount, &corrupt, &extErr)) {
                    if (corrupt) {
                        exv_clear_pack_files(updatesDir, sha);
                    }
                    NSMutableArray<NSString *> *extFrames = [NSMutableArray arrayWithObjects:
                        [NSString stringWithFormat:@"pack_idx=%d/%d", i + 1, packCount],
                        [NSString stringWithFormat:@"corrupt=%d", (int)corrupt],
                        nil];
                    id diagObj = extErr.userInfo[@"ExvDiag"];
                    if ([diagObj isKindOfClass:[NSArray class]]) {
                        [extFrames addObjectsFromArray:(NSArray *)diagObj];
                    }
                    NSString *firstDiag = (extFrames.count > 2) ? extFrames[2] : (corrupt ? @"corrupt" : @"io");
                    exv_upd_report_error(lapisDir, @"extract", packId, firstDiag, extFrames);
                    packFailed = YES;
                    failMessage = extErr.localizedDescription ?: @"게임 데이터 압축 해제에 실패했습니다.";
                    break;
                }

                exv_clear_pack_files(updatesDir, sha);
                transferred += pSize;
                [completedHashes addObject:sha];
                exv_write_progress_journal(progressP, manRev, completedHashes, nil);
                exvkr_ios_log("UPDATER installed pack %d/%d (%s)", i + 1, packCount, packId.UTF8String);
            }

            if (packFailed) {
                exvkr_ios_log("UPDATER pack error: %s", (failMessage ?: @"").UTF8String);
                exv_upd_set_can_skip(installedReady && !hasPartial && !didExtractAny);
                exv_upd_set_ui(YES, failMessage ?: @"게임 데이터 설치 중 오류가 발생했습니다.", @"", -1.0f, YES);
                g_user_action_kind = 0;
                dispatch_semaphore_wait(g_user_action_sem, DISPATCH_TIME_FOREVER);
                if (exv_upd_was_skipped()) {
                    exv_upd_mark_ready();
                    return;
                }
                continue;
            }

            // Finalize installation: registry + .i cleanup + installed.json
            exv_apply_registry_and_cleanup(lapisDir);

            if (![fm fileExistsAtPath:fUnitPath]) {
                exv_upd_set_can_skip(NO);
                exv_upd_report_error(
                    lapisDir, @"missing_mst", nil, @"F_UNIT_MST.ndjson missing",
                    @[
                        [NSString stringWithFormat:@"rev=%lld", manRev],
                        [NSString stringWithFormat:@"packs=%d", packCount],
                    ]);
                // Reset completed pack journal and stale installed/pending manifests so [다시 시도]
                // re-downloads and re-extracts packs instead of skipping them in an infinite loop.
                // Keep install-progress.json on disk (empty completed list) so hasPartial stays YES
                // and skip/defer remains blocked until F_UNIT_MST is restored.
                [completedHashes removeAllObjects];
                exv_write_progress_journal(progressP, manRev, completedHashes, nil);
                unlink(installedP.UTF8String);
                unlink(pendingP.UTF8String);
                exv_upd_set_ui(YES, @"설치된 마스터 데이터(F_UNIT_MST)를 찾을 수 없습니다.", @"", 0.0f, YES);
                g_user_action_kind = 0;
                dispatch_semaphore_wait(g_user_action_sem, DISPATCH_TIME_FOREVER);
                continue;
            }

            NSData *manData = [NSJSONSerialization dataWithJSONObject:manifest options:0 error:nil];
            NSString *manStr = manData ? [[NSString alloc] initWithData:manData encoding:NSUTF8StringEncoding] : nil;
            if (manStr) {
                exv_write_atomic_utf8(installedP, manStr, nil);
            }
            unlink(pendingP.UTF8String);
            unlink(progressP.UTF8String);
            for (NSDictionary *pk in packs) {
                exv_clear_pack_files(updatesDir, pk[@"sha256"]);
            }

            // Data packs were replaced on disk: drop the in-process hook caches so the next engine start reloads
            // ui_ko images and banner art from the newly installed files (must run before mark_ready prewarms).
            uiovr_uiko_reset();
            uiovr_art_reset();
            exvkr_ios_log("UPDATER finished revision %lld (%d packs)", manRev, packCount);
            exv_upd_mark_ready();
            return;
        }
    }
}

// ---- Public C API -------------------------------------------------------------------------------------------
void exvkr_ios_updater_start(void) {
    pthread_mutex_lock(&g_upd_mutex);
    if (g_upd_started) {
        pthread_mutex_unlock(&g_upd_mutex);
        return;
    }
    g_upd_started = 1;
    g_user_action_sem = dispatch_semaphore_create(0);
    g_upd_queue = dispatch_queue_create("com.exvius.ios.updater", DISPATCH_QUEUE_SERIAL);
    pthread_mutex_unlock(&g_upd_mutex);

    [[NSNotificationCenter defaultCenter] addObserverForName:UIApplicationDidBecomeActiveNotification
                                                      object:nil
                                                       queue:[NSOperationQueue mainQueue]
                                                  usingBlock:^(NSNotification *note) {
        (void)note;
        if (g_overlay_wanted) {
            exv_upd_refresh_ui_on_main();
        }
    }];

    dispatch_async(g_upd_queue, ^{
        exv_updater_worker();
    });
}

int exvkr_ios_updater_is_ready(void) {
    return __atomic_load_n(&g_upd_ready, __ATOMIC_ACQUIRE);
}

void exvkr_ios_updater_wait_until_ready(void) {
    if (__atomic_load_n(&g_upd_ready, __ATOMIC_ACQUIRE)) return;
    if ([NSThread isMainThread]) {
        exvkr_ios_log("UPDATER WARNING: wait_until_ready called on main thread, skipping block");
        return;
    }
    pthread_mutex_lock(&g_upd_mutex);
    while (!g_upd_ready) {
        pthread_cond_wait(&g_upd_cond, &g_upd_mutex);
    }
    pthread_mutex_unlock(&g_upd_mutex);
}
