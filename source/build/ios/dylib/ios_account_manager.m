#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <WebKit/WebKit.h>
#include <stdlib.h>

#include "exvkr.h"

static UIWindow *exv_acc_active_window(void) {
    if (@available(iOS 13.0, *)) {
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:[UIWindowScene class]]) continue;
            UIWindowScene *ws = (UIWindowScene *)scene;
            for (UIWindow *w in ws.windows) {
                if (w.isKeyWindow) return w;
            }
            if (ws.windows.firstObject) return ws.windows.firstObject;
        }
    }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    UIWindow *kw = UIApplication.sharedApplication.keyWindow;
    if (kw) return kw;
    return UIApplication.sharedApplication.windows.firstObject;
#pragma clang diagnostic pop
}

static UIViewController *exv_acc_top_vc(UIWindow *win) {
    UIViewController *vc = win.rootViewController;
    while (vc.presentedViewController) {
        vc = vc.presentedViewController;
    }
    return vc;
}

static NSString *exv_acc_json_quote(NSString *str) {
    if (!str) return @"\"\"";
    NSData *data = [NSJSONSerialization dataWithJSONObject:@[str] options:0 error:nil];
    if (!data || data.length < 2) return @"\"\"";
    NSString *arr = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (arr.length < 2) return @"\"\"";
    return [arr substringWithRange:NSMakeRange(1, arr.length - 2)];
}

static NSString *exv_acc_escape_html(NSString *str) {
    if (!str) return @"";
    NSMutableString *s = [str mutableCopy];
    [s replaceOccurrencesOfString:@"&" withString:@"&amp;" options:0 range:NSMakeRange(0, s.length)];
    [s replaceOccurrencesOfString:@"<" withString:@"&lt;" options:0 range:NSMakeRange(0, s.length)];
    [s replaceOccurrencesOfString:@">" withString:@"&gt;" options:0 range:NSMakeRange(0, s.length)];
    [s replaceOccurrencesOfString:@"\"" withString:@"&quot;" options:0 range:NSMakeRange(0, s.length)];
    [s replaceOccurrencesOfString:@"'" withString:@"&#39;" options:0 range:NSMakeRange(0, s.length)];
    return s;
}

static NSString *exv_acc_safe_filename(NSString *raw) {
    NSString *base = [[raw ?: @"" lastPathComponent] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (base.length == 0 || [base isEqualToString:@"."] || [base isEqualToString:@".."]) {
        return @"exvius_account.json";
    }
    NSMutableString *out = [NSMutableString stringWithCapacity:base.length];
    for (NSUInteger i = 0; i < base.length; i++) {
        unichar c = [base characterAtIndex:i];
        BOOL ok = ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                   (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-');
        [out appendFormat:@"%C", (unichar)(ok ? c : '_')];
    }
    if (out.length == 0 || [out hasPrefix:@"."]) return @"exvius_account.json";
    return out;
}

@interface ExvWeakScriptHandler : NSObject <WKScriptMessageHandler>
@property (nonatomic, weak) id<WKScriptMessageHandler> target;
@end

@implementation ExvWeakScriptHandler
- (void)userContentController:(WKUserContentController *)userContentController
      didReceiveScriptMessage:(WKScriptMessage *)message {
    [self.target userContentController:userContentController didReceiveScriptMessage:message];
}
@end

static NSString *exv_acc_call_bridge(NSString *payload) {
    const char *utf8 = payload ? payload.UTF8String : "{}";
    const char *args[1] = {utf8};
    char *raw = exvkr_ios_bridge("titleAction", 1, args);
    if (!raw) return @"{\"ok\":false,\"error\":\"bridge unavailable\"}";
    NSString *res = [NSString stringWithUTF8String:raw];
    free(raw);
    return res ?: @"{\"ok\":false,\"error\":\"invalid utf8\"}";
}

@interface ExvAccountManagerViewController : UIViewController <WKScriptMessageHandler, WKUIDelegate, WKNavigationDelegate, UIDocumentPickerDelegate>
@property (nonatomic, strong) WKWebView *webView;
@property (nonatomic, strong) ExvWeakScriptHandler *weakHandler;
@end

@implementation ExvAccountManagerViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = [UIColor colorWithRed:0.047 green:0.071 blue:0.125 alpha:1.0];

    self.weakHandler = [[ExvWeakScriptHandler alloc] init];
    self.weakHandler.target = self;
    WKWebViewConfiguration *cfg = [[WKWebViewConfiguration alloc] init];
    [cfg.userContentController addScriptMessageHandler:self.weakHandler name:@"ExvAccount"];

    self.webView = [[WKWebView alloc] initWithFrame:self.view.bounds configuration:cfg];
    self.webView.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.webView.opaque = NO;
    self.webView.backgroundColor = self.view.backgroundColor;
    self.webView.UIDelegate = self;
    self.webView.navigationDelegate = self;
    [self.view addSubview:self.webView];

    NSString *raw = exv_acc_call_bridge(@"{\"op\":\"get_ui\"}");
    NSData *data = [raw dataUsingEncoding:NSUTF8StringEncoding];
    NSDictionary *obj = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
    NSString *html = nil;
    if ([obj isKindOfClass:[NSDictionary class]] && [obj[@"ok"] boolValue]) {
        html = obj[@"html"];
    } else {
        NSString *err = [obj isKindOfClass:[NSDictionary class]] ? (obj[@"error"] ?: @"unknown") : @"unknown";
        html = [NSString stringWithFormat:@"<html><body style='background:#0c1220;color:#fff;padding:24px;'><h3>UI 로드 실패</h3><p>%@</p></body></html>", exv_acc_escape_html(err)];
    }
    [self.webView loadHTMLString:(html ?: @"") baseURL:[NSURL URLWithString:@"https://exvius.local/"]];
}

- (void)dealloc {
    [self.webView.configuration.userContentController removeScriptMessageHandlerForName:@"ExvAccount"];
}

- (void)webView:(WKWebView *)webView decidePolicyForNavigationAction:(WKNavigationAction *)navigationAction
decisionHandler:(void (^)(WKNavigationActionPolicy))decisionHandler {
    (void)webView;
    NSURL *url = navigationAction.request.URL;
    if (!url || ([url.host.lowercaseString isEqualToString:@"exvius.local"]) || [url.absoluteString isEqualToString:@"about:blank"]) {
        decisionHandler(WKNavigationActionPolicyAllow);
    } else {
        decisionHandler(WKNavigationActionPolicyCancel);
    }
}

- (void)userContentController:(WKUserContentController *)userContentController
      didReceiveScriptMessage:(WKScriptMessage *)message {
    (void)userContentController;
    if (!message.frameInfo.isMainFrame) return;
    if (![message.body isKindOfClass:[NSDictionary class]]) return;
    NSDictionary *body = (NSDictionary *)message.body;
    NSString *type = body[@"type"];

    if ([type isEqualToString:@"call"]) {
        NSString *reqId = [body[@"reqId"] isKindOfClass:[NSString class]] ? body[@"reqId"] : @"";
        NSString *payload = [body[@"payload"] isKindOfClass:[NSString class]] ? body[@"payload"] : @"{}";
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            NSString *out = exv_acc_call_bridge(payload);
            NSString *js = [NSString stringWithFormat:@"window.__exvResolve(%@, %@);",
                            exv_acc_json_quote(reqId), exv_acc_json_quote(out)];
            dispatch_async(dispatch_get_main_queue(), ^{
                [self.webView evaluateJavaScript:js completionHandler:nil];
            });
        });
    } else if ([type isEqualToString:@"exportFile"]) {
        NSString *rawName = [body[@"filename"] isKindOfClass:[NSString class]] ? body[@"filename"] : nil;
        NSString *filename = exv_acc_safe_filename(rawName);
        NSString *content = [body[@"content"] isKindOfClass:[NSString class]] ? body[@"content"] : @"{}";
        NSString *tmpPath = [NSTemporaryDirectory() stringByAppendingPathComponent:filename];
        [content writeToFile:tmpPath atomically:YES encoding:NSUTF8StringEncoding error:nil];
        NSURL *url = [NSURL fileURLWithPath:tmpPath];
        UIActivityViewController *avc = [[UIActivityViewController alloc] initWithActivityItems:@[url] applicationActivities:nil];
        avc.completionWithItemsHandler = ^(UIActivityType activityType, BOOL completed, NSArray *returnedItems, NSError *activityError) {
            (void)activityType; (void)completed; (void)returnedItems; (void)activityError;
            [[NSFileManager defaultManager] removeItemAtPath:tmpPath error:nil];
        };
        avc.popoverPresentationController.sourceView = self.view;
        avc.popoverPresentationController.sourceRect = CGRectMake(CGRectGetMidX(self.view.bounds), CGRectGetMidY(self.view.bounds), 1, 1);
        [self presentViewController:avc animated:YES completion:nil];
    } else if ([type isEqualToString:@"importFile"]) {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        UIDocumentPickerViewController *picker =
            [[UIDocumentPickerViewController alloc] initWithDocumentTypes:@[@"public.json", @"public.plain-text", @"public.item"]
                                                                   inMode:UIDocumentPickerModeImport];
#pragma clang diagnostic pop
        picker.delegate = self;
        [self presentViewController:picker animated:YES completion:nil];
    } else if ([type isEqualToString:@"close"]) {
        [self.webView.configuration.userContentController removeScriptMessageHandlerForName:@"ExvAccount"];
        [self dismissViewControllerAnimated:YES completion:nil];
    } else if ([type isEqualToString:@"restartApp"]) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.15 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            exit(0);
        });
    }
}

- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    (void)controller;
    NSURL *url = urls.firstObject;
    if (!url) return;
    BOOL scoped = [url startAccessingSecurityScopedResource];
    NSNumber *fileSize = nil;
    [url getResourceValue:&fileSize forKey:NSURLFileSizeKey error:nil];
    if (fileSize && fileSize.unsignedLongLongValue > 5ULL * 1024ULL * 1024ULL) {
        if (scoped) [url stopAccessingSecurityScopedResource];
        [self.webView evaluateJavaScript:@"toast('파일 크기가 너무 큽니다 (최대 5MB).', true);" completionHandler:nil];
        return;
    }
    NSString *content = [NSString stringWithContentsOfURL:url encoding:NSUTF8StringEncoding error:nil];
    if (scoped) [url stopAccessingSecurityScopedResource];
    if (!content) return;
    NSString *js = [NSString stringWithFormat:@"window.__exvOnImport(%@);", exv_acc_json_quote(content)];
    [self.webView evaluateJavaScript:js completionHandler:nil];
}

- (void)webView:(WKWebView *)webView runJavaScriptAlertPanelWithMessage:(NSString *)message
initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(void))completionHandler {
    (void)webView; (void)frame;
    UIAlertController *ac = [UIAlertController alertControllerWithTitle:nil message:message preferredStyle:UIAlertControllerStyleAlert];
    [ac addAction:[UIAlertAction actionWithTitle:@"확인" style:UIAlertActionStyleDefault handler:^(UIAlertAction *a) {
        (void)a; completionHandler();
    }]];
    [self presentViewController:ac animated:YES completion:nil];
}

- (void)webView:(WKWebView *)webView runJavaScriptConfirmPanelWithMessage:(NSString *)message
initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(BOOL))completionHandler {
    (void)webView; (void)frame;
    UIAlertController *ac = [UIAlertController alertControllerWithTitle:nil message:message preferredStyle:UIAlertControllerStyleAlert];
    [ac addAction:[UIAlertAction actionWithTitle:@"취소" style:UIAlertActionStyleCancel handler:^(UIAlertAction *a) {
        (void)a; completionHandler(NO);
    }]];
    [ac addAction:[UIAlertAction actionWithTitle:@"확인" style:UIAlertActionStyleDefault handler:^(UIAlertAction *a) {
        (void)a; completionHandler(YES);
    }]];
    [self presentViewController:ac animated:YES completion:nil];
}

- (void)webView:(WKWebView *)webView runJavaScriptTextInputPanelWithPrompt:(NSString *)prompt
    defaultText:(NSString *)defaultText initiatedByFrame:(WKFrameInfo *)frame
completionHandler:(void (^)(NSString *))completionHandler {
    (void)webView; (void)frame;
    UIAlertController *ac = [UIAlertController alertControllerWithTitle:nil message:prompt preferredStyle:UIAlertControllerStyleAlert];
    [ac addTextFieldWithConfigurationHandler:^(UITextField *tf) {
        tf.text = defaultText ?: @"";
    }];
    [ac addAction:[UIAlertAction actionWithTitle:@"취소" style:UIAlertActionStyleCancel handler:^(UIAlertAction *a) {
        (void)a; completionHandler(nil);
    }]];
    [ac addAction:[UIAlertAction actionWithTitle:@"확인" style:UIAlertActionStyleDefault handler:^(UIAlertAction *a) {
        (void)a; completionHandler(ac.textFields.firstObject.text ?: @"");
    }]];
    [self presentViewController:ac animated:YES completion:nil];
}

@end

void exvkr_ios_open_account_manager(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        UIWindow *win = exv_acc_active_window();
        UIViewController *top = exv_acc_top_vc(win);
        if (!top || [top isKindOfClass:[ExvAccountManagerViewController class]]) return;
        ExvAccountManagerViewController *vc = [[ExvAccountManagerViewController alloc] init];
        vc.modalPresentationStyle = UIModalPresentationFullScreen;
        [top presentViewController:vc animated:YES completion:nil];
    });
}

__attribute__((constructor))
static void exv_acc_register_bg_sync(void) {
    [[NSNotificationCenter defaultCenter]
        addObserverForName:UIApplicationDidEnterBackgroundNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *note) {
        (void)note;
        if (!exvkr_ios_updater_is_ready() || !exvkr_ios_py_is_active()) return;
        __block UIBackgroundTaskIdentifier bgId = UIBackgroundTaskInvalid;
        __block int ended = 0;
        void (^finishBg)(void) = ^{
            if (__atomic_exchange_n(&ended, 1, __ATOMIC_ACQ_REL) == 0 && bgId != UIBackgroundTaskInvalid) {
                [[UIApplication sharedApplication] endBackgroundTask:bgId];
                bgId = UIBackgroundTaskInvalid;
            }
        };
        bgId = [[UIApplication sharedApplication] beginBackgroundTaskWithName:@"ExvBgSync"
                                                           expirationHandler:finishBg];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
            (void)exv_acc_call_bridge(@"{\"op\":\"sync_background_push\"}");
            finishBg();
        });
    }];
}
