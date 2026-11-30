package com.exvius.local;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Process;
import android.webkit.JavascriptInterface;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.EditText;
import android.widget.Toast;
import android.app.AlertDialog;
import android.content.DialogInterface;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

public class AccountManagerActivity extends Activity {
    private static final int REQ_EXPORT = 4101;
    private static final int REQ_IMPORT = 4102;
    private static final int MAX_IMPORT_BYTES = 5 * 1024 * 1024;

    private static String escapeHtml(String s) {
        if (s == null) return "";
        return s.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\"", "&quot;")
                .replace("'", "&#39;");
    }

    private void showToast(final String message) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (!isFinishing()) {
                    Toast.makeText(AccountManagerActivity.this, message, Toast.LENGTH_SHORT).show();
                }
            }
        });
    }

    private WebView webView;
    private String pendingExportContent;

    public static void open() {
        Activity fg = DataUpdates.foregroundActivity();
        Context ctx = fg != null ? fg : DataUpdates.appContext();
        if (ctx == null) return;
        Intent intent = new Intent(ctx, AccountManagerActivity.class);
        if (!(ctx instanceof Activity)) {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        }
        ctx.startActivity(intent);
    }

    public static void triggerBackgroundSync() {
        Thread t = new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    callBridge("{\"op\":\"sync_background_push\"}");
                } catch (Throwable ignored) {}
            }
        }, "ExvBgSync");
        t.setDaemon(true);
        t.start();
    }

    private static String callBridge(String payload) throws Exception {
        Class<?> cls = Class.forName("com.exvius.local.LocalGameBridge");
        Method m = cls.getMethod("titleAction", String.class);
        Object res = m.invoke(null, payload);
        return res == null ? "{\"ok\":false,\"error\":\"empty response\"}" : res.toString();
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0c1220"));
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBuiltInZoomControls(true);
        settings.setDisplayZoomControls(false);
        webView.setWebViewClient(new android.webkit.WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return url == null || !url.startsWith("https://exvius.local/");
            }
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, android.webkit.WebResourceRequest request) {
                Uri u = request != null ? request.getUrl() : null;
                return u == null || !"exvius.local".equalsIgnoreCase(u.getHost());
            }
        });
        webView.addJavascriptInterface(new Bridge(), "ExvAccount");
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsAlert(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(AccountManagerActivity.this)
                    .setMessage(message)
                    .setPositiveButton("확인", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { result.confirm(); }
                    })
                    .setOnCancelListener(new DialogInterface.OnCancelListener() {
                        public void onCancel(DialogInterface d) { result.cancel(); }
                    })
                    .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(AccountManagerActivity.this)
                    .setMessage(message)
                    .setPositiveButton("확인", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { result.confirm(); }
                    })
                    .setNegativeButton("취소", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { result.cancel(); }
                    })
                    .setOnCancelListener(new DialogInterface.OnCancelListener() {
                        public void onCancel(DialogInterface d) { result.cancel(); }
                    })
                    .show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView view, String url, String message, String defaultValue, final JsPromptResult result) {
                final EditText input = new EditText(AccountManagerActivity.this);
                input.setText(defaultValue != null ? defaultValue : "");
                new AlertDialog.Builder(AccountManagerActivity.this)
                    .setMessage(message)
                    .setView(input)
                    .setPositiveButton("확인", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { result.confirm(input.getText().toString()); }
                    })
                    .setNegativeButton("취소", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { result.cancel(); }
                    })
                    .setOnCancelListener(new DialogInterface.OnCancelListener() {
                        public void onCancel(DialogInterface d) { result.cancel(); }
                    })
                    .show();
                return true;
            }
        });
        setContentView(webView);

        String html;
        try {
            String raw = callBridge("{\"op\":\"get_ui\"}");
            JSONObject obj = new JSONObject(raw);
            if (obj.optBoolean("ok")) {
                html = obj.optString("html", "");
            } else {
                html = "<html><body style='background:#0c1220;color:#fff;padding:24px;'>"
                    + "<h3>UI 로드 실패</h3><p>" + escapeHtml(obj.optString("error", "unknown")) + "</p></body></html>";
            }
        } catch (Throwable t) {
            html = "<html><body style='background:#0c1220;color:#fff;padding:24px;'>"
                + "<h3>오류</h3><pre>" + escapeHtml(String.valueOf(t)) + "</pre></body></html>";
        }
        webView.loadDataWithBaseURL("https://exvius.local/", html, "text/html", "utf-8", null);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            if (requestCode == REQ_EXPORT) pendingExportContent = null;
            return;
        }
        final Uri uri = data.getData();
        if (requestCode == REQ_EXPORT) {
            final String content = pendingExportContent;
            pendingExportContent = null;
            if (content == null) return;
            new Thread(new Runnable() {
                @Override
                public void run() {
                    try (OutputStream out = getContentResolver().openOutputStream(uri)) {
                        if (out == null) throw new java.io.IOException("파일을 열 수 없습니다.");
                        out.write(content.getBytes(StandardCharsets.UTF_8));
                        out.flush();
                    } catch (Throwable t) {
                        showToast("내보내기 실패: " + (t.getMessage() != null ? t.getMessage() : "I/O 오류"));
                    }
                }
            }, "ExvAccountExport").start();
        } else if (requestCode == REQ_IMPORT) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    try (InputStream in = getContentResolver().openInputStream(uri)) {
                        if (in == null) throw new java.io.IOException("파일을 열 수 없습니다.");
                        ByteArrayOutputStream buf = new ByteArrayOutputStream();
                        byte[] chunk = new byte[8192];
                        int total = 0;
                        int n;
                        while ((n = in.read(chunk)) >= 0) {
                            total += n;
                            if (total > MAX_IMPORT_BYTES) {
                                showToast("파일 크기가 너무 큽니다 (최대 5MB).");
                                return;
                            }
                            buf.write(chunk, 0, n);
                        }
                        final String content = new String(buf.toByteArray(), StandardCharsets.UTF_8);
                        final String jsArg = JSONObject.quote(content);
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    webView.evaluateJavascript("window.__exvOnImport(" + jsArg + ");", null);
                                }
                            }
                        });
                    } catch (Throwable t) {
                        showToast("가져오기 실패: " + (t.getMessage() != null ? t.getMessage() : "I/O 오류"));
                    }
                }
            }, "ExvAccountImport").start();
        }
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    private final class Bridge {
        @JavascriptInterface
        public void call(final String reqId, final String jsonPayload) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    String out;
                    try {
                        out = callBridge(jsonPayload);
                    } catch (Throwable t) {
                        out = "{\"ok\":false,\"error\":" + JSONObject.quote(String.valueOf(t.getMessage())) + "}";
                    }
                    final String jsReq = JSONObject.quote(reqId);
                    final String jsRes = JSONObject.quote(out);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            if (webView != null) {
                                webView.evaluateJavascript(
                                    "window.__exvResolve(" + jsReq + "," + jsRes + ");", null);
                            }
                        }
                    });
                }
            }).start();
        }

        @JavascriptInterface
        public void exportFile(final String filename, final String content) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    pendingExportContent = content;
                    Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("application/json");
                    intent.putExtra(Intent.EXTRA_TITLE, filename != null ? filename : "exvius_account.json");
                    startActivityForResult(intent, REQ_EXPORT);
                }
            });
        }

        @JavascriptInterface
        public void importFile() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    startActivityForResult(intent, REQ_IMPORT);
                }
            });
        }

        @JavascriptInterface
        public void close() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    finish();
                }
            });
        }

        @JavascriptInterface
        public void restartApp() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    finishAffinity();
                    Process.killProcess(Process.myPid());
                }
            });
        }
    }
}
