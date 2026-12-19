package com.exvius.local;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Application;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.StatFs;
import android.provider.Settings;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * First complete download, cached offline play, and static release updates.
 *
 * The transfer itself runs in {@link DataDownloadService} (a foreground service in the same process);
 * this class keeps the state, manifest validation and install logic and is what the activity talks to.
 * GitHub releases redirect to objects.githubusercontent.com, so the HTTP layer follows redirects itself
 * and resumes a partial file with a Range request.
 */
public final class DataUpdates {
    // Release manifest / release asset prefix. build/jp_offline_build.py rewrites these two lines for
    // local test builds (--manifest-url / --assets-prefix).
    private static final String LATEST = "https://raw.githubusercontent.com/gilsek/ffbejpn-kor/main/data/latest.json";
    private static final String ASSETS = "https://github.com/gilsek/ffbejpn-kor/releases/download/";

    private static final AtomicBoolean working = new AtomicBoolean();
    private static volatile Progress listener;
    // Release clean-install gate: the downloader writes installed.json. Dev data is copied with adb/run-as
    // (no installed.json), so jp_offline_build.py --release false compiles this to false to keep dev working.
    private static final boolean REQUIRE_INSTALLED = true;
    private static volatile WeakReference<Activity> foreground = new WeakReference<Activity>(null);
    private static volatile Context appContext;
    private static int startedActivities;
    private static volatile boolean initialized, gameOpened, permissionPrompted, installerShown;
    private static final String METERED_WARNING =
        "현재 모바일 데이터로 연결돼 있습니다. 요금제에 따라 데이터 요금이 나올 수 있으니 Wi-Fi 연결을 권장합니다.";
    private static final AtomicBoolean bgCheckStarted = new AtomicBoolean();
    private static UpdateInfo pendingPromptInfo;
    private static final String DEFAULT_REPORT_URL = "https://ffbekr.gilsek.me";
    private static final int MAX_UPDATER_REPORTS = 4;
    private static final HashSet<String> reportedUpdaterFps = new HashSet<String>();
    private static int updaterReportCount;
    private static volatile boolean reportedInRun;

    public interface Progress {
        void update(String message, long done, long total);
        void complete();
        void failed(String message);
    }

    private DataUpdates() {}

    static Context appContext() { return appContext; }
    static Activity foregroundActivity() { return foreground.get(); }

    private static final String[] SUSPEND_FILES = {
        "SuspendFieldMission", "SuspendFieldMissionBattle", "SuspendFieldMissionBattleReady",
        "SuspendWaveMission", "SuspendWaveMissionReady", "SuspendColosseum", "SuspendTown", "MissionRepeat"
    };

    static void applyPendingResumeClear(Context context) throws Exception {
        File files = context.getFilesDir();
        File exvius = new File(files, "exvius");
        File stateDir = new File(exvius, "state");
        File marker = new File(stateDir, "local_fail_pending.json");
        if (!marker.isFile()) return;
        JSONObject pending = new JSONObject(read(marker));
        File index = new File(new File(stateDir, "accounts"), "index.json");
        String slot = "";
        if (index.isFile()) {
            JSONObject idx = new JSONObject(read(index));
            slot = idx.isNull("active_id") ? "" : idx.optString("active_id", "");
        }
        if (!pending.has(slot)) return;
        Object raw = pending.opt(slot);
        double stamp = raw instanceof Number ? ((Number) raw).doubleValue() : Double.NaN;
        double age = System.currentTimeMillis() / 1000.0 - stamp;
        boolean expired = Double.isNaN(stamp) || age < 0 || age > 1800;
        if (!expired) {
            for (File base : new File[] {files, exvius})
                for (String name : SUSPEND_FILES) new File(base, name).delete();
            SharedPreferences.Editor edit = context.getSharedPreferences("gamedata", Context.MODE_PRIVATE).edit();
            edit.putString("keyplaying_map_event", "").putString("playing_map_event", "").commit();
        }
        pending.remove(slot);
        if (pending.length() == 0) {
            marker.delete();
        } else {
            FileOutputStream out = new FileOutputStream(marker);
            try { out.write(pending.toString().getBytes(StandardCharsets.UTF_8)); } finally { out.close(); }
        }
    }

    // CoW native shim opens files/tfa_cow.cpk (exvkr_files_dir()); seed it from the APK
    // asset before any game/Chaquopy activity starts. Same size -> 0-byte skip.
    private static final String COW_CPK_ASSET = "cpk/tfa_cow.cpk";
    private static final String COW_CPK_NAME = "tfa_cow.cpk";

    private static final Object COW_CPK_LOCK = new Object();

    public static boolean seedCowCpk(Context context) {
        synchronized (COW_CPK_LOCK) {
            if (context == null) return false;
            long length = -1;
            try (android.content.res.AssetFileDescriptor fd = context.getAssets().openFd(COW_CPK_ASSET)) {
                length = fd.getLength();
            } catch (IOException compressedOrMissing) {
                // Compressed or absent asset: open() below handles present/absent.
            }
            String appStamp = "";
            try {
                android.content.pm.PackageInfo info = context.getPackageManager()
                    .getPackageInfo(context.getPackageName(), 0);
                appStamp = info.versionCode + ":" + info.lastUpdateTime;
            } catch (Throwable ignored) {
            }
            String stamp = appStamp + ":" + length;
            File target = new File(context.getFilesDir(), COW_CPK_NAME);
            File stampFile = new File(context.getFilesDir(), COW_CPK_NAME + ".ver");
            String haveStamp = "";
            if (stampFile.isFile()) {
                try { haveStamp = read(stampFile).trim(); } catch (Throwable ignored) {}
            }
            if (length >= 0 && target.isFile() && target.length() == length && haveStamp.equals(stamp))
                return false;
            try (InputStream input = context.getAssets().open(COW_CPK_ASSET)) {
                if (!CowCpkSeed.copyIfChanged(input, length, context.getFilesDir(), COW_CPK_NAME, true))
                    return false;
                try { write(stampFile, stamp); } catch (Throwable ignored) {}
                return true;
            } catch (java.io.FileNotFoundException missing) {
                return false;
            } catch (IOException error) {
                android.util.Log.w("ExviusUpdates", "Cannot seed " + COW_CPK_NAME, error);
                return false;
            }
        }
    }

    static synchronized void initialize(Context context) {
        if (appContext == null && context != null) appContext = context.getApplicationContext();
        if (initialized) {
            if (!gameOpened) { try { applyPendingResumeClear(appContext); } catch (Throwable ignored) {} }
            return;
        }
        initialized = true;
        try { seedCowCpk(appContext); } catch (Throwable ignored) {}
        try { applyPendingResumeClear(appContext); } catch (Throwable ignored) {}
        ((Application) context.getApplicationContext()).registerActivityLifecycleCallbacks(
            new Application.ActivityLifecycleCallbacks() {
                public void onActivityResumed(Activity activity) {
                    foreground = new WeakReference<Activity>(activity);
                    maybeInstall(activity);
                    maybeShowPendingUpdatePrompt(activity);
                }
                public void onActivityPaused(Activity activity) {
                    if (foreground.get() == activity) foreground.clear();
                }
                public void onActivityCreated(Activity activity, Bundle state) {
                    if (activity.getClass().getName().equals("com.square_enix.ffbejpn.Lapis"))
                        gameOpened = true;
                }
                public void onActivityStarted(Activity activity) {
                    startedActivities++;
                }
                public void onActivityStopped(Activity activity) {
                    startedActivities--;
                    if (startedActivities <= 0) {
                        startedActivities = 0;
                        if (gameOpened) AccountManagerActivity.triggerBackgroundSync();
                    }
                }
                public void onActivitySaveInstanceState(Activity activity, Bundle state) {}
                public void onActivityDestroyed(Activity activity) {}
            });
    }

    static boolean working() { return working.get(); }

    static void markBackgroundCheckDone() { bgCheckStarted.set(true); }

    static void queuePromptForGame(UpdateInfo info) {
        if (info == null || !info.hasUpdate()) return;
        synchronized (DataUpdates.class) {
            pendingPromptInfo = info;
        }
    }

    static boolean isOnline(Context context) { return online(context); }

    private static String latestNoCacheUrl() {
        return android.net.Uri.parse(LATEST).buildUpon()
            .appendQueryParameter("t", String.valueOf(System.currentTimeMillis()))
            .build().toString();
    }

    static void checkLatestInBackground(final Context context) {
        if (context == null || !bgCheckStarted.compareAndSet(false, true)) return;
        final Context app = context.getApplicationContext();
        Thread t = new Thread(new Runnable() {
            public void run() {
                final UpdateInfo info = checkLatest(app);
                if (info == null || !info.hasUpdate()) return;
                synchronized (DataUpdates.class) {
                    pendingPromptInfo = info;
                }
                maybeShowPendingUpdatePrompt(foregroundActivity());
            }
        }, "ExviusBgUpdateCheck");
        t.setDaemon(true);
        t.start();
    }

    private static boolean isActivityDead(Activity activity) {
        if (activity == null || activity.isFinishing()) return true;
        return Build.VERSION.SDK_INT >= 17 && activity.isDestroyed();
    }

    private static void maybeShowPendingUpdatePrompt(final Activity activity) {
        if (isActivityDead(activity)) return;
        if (!activity.getClass().getName().equals("com.square_enix.ffbejpn.Lapis")) return;
        final UpdateInfo info;
        synchronized (DataUpdates.class) {
            info = pendingPromptInfo;
            pendingPromptInfo = null;
        }
        if (info == null || !info.hasUpdate()) return;
        activity.runOnUiThread(new Runnable() {
            public void run() {
                if (isActivityDead(activity)) return;
                StringBuilder text = new StringBuilder();
                if (info.dataBytes > 0) text.append("새 게임 데이터: ").append(DataDownloadActivity.sizeText(info.dataBytes));
                if (info.appVersionCode > 0) {
                    if (text.length() > 0) text.append('\n');
                    String name = info.appVersionName;
                    if (name == null || name.length() == 0) name = String.valueOf(info.appVersionCode);
                    else if (!name.startsWith("v")) name = "v" + name;
                    text.append("새 앱 ").append(name).append(": ").append(DataDownloadActivity.sizeText(info.appBytes));
                }
                if (info.dataBytes > 0 && info.appVersionCode > 0)
                    text.append("\n합계 ").append(DataDownloadActivity.sizeText(info.dataBytes + info.appBytes));
                if (info.metered) text.append("\n\n").append(METERED_WARNING);
                try {
                    new AlertDialog.Builder(activity)
                        .setTitle("업데이트가 있습니다")
                        .setMessage(text.toString())
                        .setCancelable(true)
                        .setPositiveButton("지금 받기", new DialogInterface.OnClickListener() {
                            public void onClick(DialogInterface dialog, int which) {
                                Intent intent = new Intent(activity, DataDownloadActivity.class);
                                intent.putExtra(DataDownloadActivity.EXTRA_START_UPDATE, true);
                                activity.startActivity(intent);
                            }
                        })
                        .setNegativeButton("나중에", null)
                        .show();
                } catch (Throwable ignored) {}
            }
        });
    }

    /** What a pending release would transfer, measured right before the user is asked. */
    public static final class UpdateInfo {
        public final long dataBytes;
        public final int appVersionCode;
        public final String appVersionName;
        public final long appBytes;
        public final boolean metered;

        UpdateInfo(long dataBytes, int appVersionCode, String appVersionName, long appBytes, boolean metered) {
            this.dataBytes = dataBytes;
            this.appVersionCode = appVersionCode;
            this.appVersionName = appVersionName;
            this.appBytes = appBytes;
            this.metered = metered;
        }

        public boolean hasUpdate() { return dataBytes > 0 || appVersionCode > 0; }
    }

    private static File state(Context context, String name) {
        return new File(context.getFilesDir(), "exvius/data/" + name);
    }
    public static File dataRoot(Context context) { return state(context, "static"); }
    public static boolean gameOpened() { return gameOpened; }
    public static boolean hasPending(Context context) { return state(context, "pending.json").isFile(); }
    public static boolean hasPartialInstall(Context context) { return state(context, "install-progress.json").isFile(); }
    public static void resetInstallPrompts() {
        installerShown = false;
        permissionPrompted = false;
    }
    public static boolean clientAssetsMissing(Context context) { return false; }
    public static boolean ready(Context context) {
        return (!REQUIRE_INSTALLED || state(context, "installed.json").isFile()) &&
            new File(dataRoot(context), "mst_decoded/F_UNIT_MST.ndjson").isFile();
    }
    private static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences("offline_updates", Context.MODE_PRIVATE);
    }
    private static boolean online(Context context) {
        ConnectivityManager manager = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (manager == null) return false;
        if (Build.VERSION.SDK_INT >= 23) {
            android.net.Network network = manager.getActiveNetwork();
            if (network == null) return false;
            android.net.NetworkCapabilities capabilities = manager.getNetworkCapabilities(network);
            return capabilities != null && capabilities.hasCapability(android.net.NetworkCapabilities.NET_CAPABILITY_INTERNET);
        }
        NetworkInfo info = manager.getActiveNetworkInfo();
        return info != null && info.isConnected();
    }
    private static int appVersion(Context context) throws Exception {
        return context.getPackageManager().getPackageInfo(context.getPackageName(), 0).versionCode;
    }
    private static String appVersionName(Context context) {
        try {
            android.content.pm.PackageInfo info = context.getPackageManager().getPackageInfo(context.getPackageName(), 0);
            if (info.versionName != null && info.versionName.trim().length() > 0) {
                return clampText(info.versionName, 32);
            }
            return clampText(String.valueOf(info.versionCode), 32);
        } catch (Throwable ignored) {
            return "unknown";
        }
    }
    private static String sanitizeToken(String raw, int maxLen) {
        if (raw == null || raw.length() == 0) return "";
        StringBuilder sb = new StringBuilder(Math.min(raw.length(), maxLen));
        for (int i = 0; i < raw.length() && sb.length() < maxLen; i++) {
            char c = raw.charAt(i);
            if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-') {
                sb.append(c);
            }
        }
        return sb.toString();
    }
    private static String clampText(String raw, int maxLen) {
        if (raw == null) return "";
        String s = raw.replace('\r', ' ').replace('\n', ' ').trim();
        return s.length() > maxLen ? s.substring(0, maxLen) : s;
    }
    private static String sha256Hex16(String text) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] digest = md.digest(text.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder(16);
        for (int i = 0; i < 8 && i < digest.length; i++) {
            sb.append(String.format("%02x", digest[i] & 255));
        }
        return sb.toString();
    }
    private static boolean isEnvironmentalMessage(String msg) {
        if (msg == null || msg.length() == 0) return false;
        return msg.contains("남은 저장 공간이 부족합니다")
            || msg.contains("인터넷에 연결해 주세요")
            || msg.contains("Connection ended early")
            || msg.contains("ENOSPC")
            || msg.contains("No space left on device");
    }
    private static boolean isEnvironmentalUpdaterError(String detailMsg, Throwable error) {
        if (isEnvironmentalMessage(detailMsg)) return true;
        Throwable cur = error;
        for (int depth = 0; cur != null && depth < 8; depth++, cur = cur.getCause()) {
            if (cur instanceof java.net.SocketTimeoutException
                || cur instanceof java.net.UnknownHostException
                || cur instanceof java.net.ConnectException
                || cur instanceof java.net.SocketException
                || (cur instanceof javax.net.ssl.SSLException
                    && !(cur instanceof javax.net.ssl.SSLHandshakeException)
                    && !(cur instanceof javax.net.ssl.SSLPeerUnverifiedException))) {
                return true;
            }
            if (cur instanceof android.system.ErrnoException
                && ((android.system.ErrnoException) cur).errno == android.system.OsConstants.ENOSPC) {
                return true;
            }
            if (isEnvironmentalMessage(cur.getMessage())) {
                return true;
            }
        }
        return false;
    }
    private static void reportUpdaterError(Context context, String stage, String packId,
                                           String detailMsg, Throwable error) {
        if (context == null) return;
        if (isEnvironmentalUpdaterError(detailMsg, error)) return;
        try {
            String serverUrl = DEFAULT_REPORT_URL;
            File cfgFile = new File(context.getFilesDir(), "exvius/state/sync_config.json");
            if (cfgFile.isFile()) {
                try {
                    JSONObject cfg = new JSONObject(read(cfgFile));
                    if (!cfg.optBoolean("crash_report", true)) return;
                    String u = cfg.optString("server_url", "").trim();
                    if (u.startsWith("http://") || u.startsWith("https://")) serverUrl = u;
                } catch (Exception ignored) {
                }
            }
            String safeStage = sanitizeToken(stage, 40);
            if (safeStage.length() == 0) safeStage = "unknown";
            String safePack = sanitizeToken(packId, 64);
            String appVer = appVersionName(context);
            String osVer = clampText("Android API " + Build.VERSION.SDK_INT, 48);
            String excType = clampText("Updater:" + safeStage, 64);
            String rawDetail = detailMsg != null && detailMsg.trim().length() > 0 ? detailMsg
                : (error != null ? error.getClass().getSimpleName() : "");
            String cleanDetail = clampText(rawDetail, 120);
            String summaryRaw = safePack.length() > 0
                ? excType + " [" + safePack + "] " + cleanDetail
                : excType + " " + cleanDetail;
            String summary = clampText(summaryRaw, 160);
            String fp = sha256Hex16("updater|android|" + appVer + "|" + safeStage + "|" + safePack + "|" + cleanDetail);
            synchronized (reportedUpdaterFps) {
                if (updaterReportCount >= MAX_UPDATER_REPORTS || !reportedUpdaterFps.add(fp)) return;
                updaterReportCount++;
            }

            JSONArray frames = new JSONArray();
            if (safePack.length() > 0) frames.put("pack=" + safePack);
            if (error != null) {
                frames.put("exc=" + clampText(error.getClass().getSimpleName(), 64));
                if (error.getMessage() != null && error.getMessage().trim().length() > 0) {
                    frames.put("msg=" + clampText(error.getMessage(), 120));
                }
                StackTraceElement[] st = error.getStackTrace();
                if (st != null) {
                    int added = 0;
                    for (int i = 0; i < st.length && frames.length() < 10 && added < 6; i++) {
                        StackTraceElement el = st[i];
                        if (el == null) continue;
                        if (el.getClassName().startsWith("com.exvius.local.") || added < 3) {
                            String fname = el.getFileName() != null ? el.getFileName() : el.getClassName();
                            frames.put(clampText(fname + ":" + el.getLineNumber() + " in " + el.getMethodName(), 160));
                            added++;
                        }
                    }
                }
            } else if (cleanDetail.length() > 0) {
                frames.put(clampText("detail=" + cleanDetail, 160));
            }
            JSONArray recentReqs = new JSONArray();
            if (safePack.length() > 0) recentReqs.put(safePack);

            JSONObject detail = new JSONObject();
            detail.put("exc_type", excType);
            detail.put("frames", frames);
            detail.put("recent_reqs", recentReqs);

            JSONObject payload = new JSONObject();
            payload.put("kind", "python");
            payload.put("app_version", appVer);
            payload.put("platform", "android");
            payload.put("os_version", osVer);
            payload.put("fingerprint", fp);
            payload.put("summary", summary);
            payload.put("detail", detail);

            final byte[] body = payload.toString().getBytes(StandardCharsets.UTF_8);
            if (body.length == 0 || body.length > 16384) return;
            while (serverUrl.endsWith("/")) serverUrl = serverUrl.substring(0, serverUrl.length() - 1);
            final String endpoint = serverUrl + "/v1/crash-report";
            final String ua = "ExviusKR/" + appVer;

            Thread t = new Thread(new Runnable() {
                public void run() {
                    HttpURLConnection conn = null;
                    try {
                        conn = (HttpURLConnection) new URL(endpoint).openConnection();
                        conn.setRequestMethod("POST");
                        conn.setConnectTimeout(5000);
                        conn.setReadTimeout(8000);
                        conn.setDoOutput(true);
                        conn.setRequestProperty("Content-Type", "application/json");
                        conn.setRequestProperty("User-Agent", ua);
                        try (OutputStream os = conn.getOutputStream()) {
                            os.write(body);
                        }
                        conn.getResponseCode();
                    } catch (Throwable ignored) {
                    } finally {
                        if (conn != null) conn.disconnect();
                    }
                }
            }, "ExvUpdCrashReport");
            t.setDaemon(true);
            t.start();
        } catch (Throwable ignored) {
        }
    }
    private static String read(File file) throws IOException {
        if (file.length() > 524288) throw new IOException("Update information is too large");
        try (FileInputStream input = new FileInputStream(file);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) != -1) {
                if (output.size() + count > 524288) throw new IOException("Update information is too large");
                output.write(buffer, 0, count);
            }
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }
    private static void write(File file, String text) throws IOException {
        File parent = file.getParentFile();
        if (!parent.isDirectory() && !parent.mkdirs()) throw new IOException("Cannot create update folder");
        File partial = new File(parent, file.getName() + ".new");
        try (FileOutputStream output = new FileOutputStream(partial)) {
            output.write(text.getBytes(StandardCharsets.UTF_8));
            output.getFD().sync();
        }
        try {
            android.system.Os.rename(partial.getPath(), file.getPath());
        } catch (android.system.ErrnoException error) {
            throw new IOException("Cannot save update information", error);
        }
    }
    private static JSONObject installed(Context context) throws Exception {
        File file = state(context, "installed.json");
        return file.isFile() ? new JSONObject(read(file)) : new JSONObject();
    }
    private static boolean installedPack(JSONObject current, JSONObject pack) throws Exception {
        JSONArray packs = current.optJSONArray("packs");
        if (packs == null) return false;
        for (int i = 0; i < packs.length(); i++) {
            JSONObject row = packs.getJSONObject(i);
            if (pack.getString("id").equals(row.optString("id")) &&
                pack.getString("sha256").equals(row.optString("sha256"))) return true;
        }
        return false;
    }
    /**
     * The manifest's per-pack "overlaps" hints (ids of the later packs that carry the same paths),
     * or null when the manifest predates them. build/verify_data_packs.py writes the field.
     */
    private static String[][] packOverlaps(JSONArray packs) throws Exception {
        String[][] hints = new String[packs.length()][];
        boolean any = false;
        for (int i = 0; i < packs.length(); i++) {
            JSONArray row = packs.getJSONObject(i).optJSONArray("overlaps");
            if (row == null) continue;
            String[] ids = new String[row.length()];
            for (int j = 0; j < row.length(); j++) ids[j] = row.optString(j, "");
            hints[i] = ids;
            any = true;
        }
        return any ? hints : null;
    }

    /**
     * Packs this install has to extract, ascending (see PackOrder). Extracting only the packs whose
     * id+sha256 changed left the older copy of a shared master on top when an early pack was rebuilt,
     * so the update result differed from a clean install (rev17, 28 masters).
     */
    private static boolean[] packPlan(JSONObject current, JSONArray packs, java.util.Set<String> completed)
            throws Exception {
        int n = packs.length();
        String[] ids = new String[n], shas = new String[n];
        for (int i = 0; i < n; i++) {
            ids[i] = packs.getJSONObject(i).getString("id");
            shas[i] = packs.getJSONObject(i).getString("sha256");
        }
        HashSet<String> installedPairs = new HashSet<String>();
        JSONArray rows = current.optJSONArray("packs");
        if (rows != null) {
            for (int i = 0; i < rows.length(); i++) {
                JSONObject row = rows.getJSONObject(i);
                installedPairs.add(PackOrder.key(row.optString("id"), row.optString("sha256")));
            }
        }
        int[] order = PackOrder.plan(ids, shas, packOverlaps(packs), installedPairs, completed);
        boolean[] plan = new boolean[n];
        for (int index : order) plan[index] = true;
        return plan;
    }

    private static final class Effective {
        final JSONArray packs;
        final boolean[] plan;
        final boolean migrated;
        Effective(JSONArray packs, boolean[] plan, boolean migrated) {
            this.packs = packs;
            this.plan = plan;
            this.migrated = migrated;
        }
    }

    private static Effective effective(JSONObject current, JSONObject manifest, java.util.Set<String> completed,
                                       boolean repairAssets) throws Exception {
        JSONArray packs = manifest.getJSONArray("packs");
        JSONArray migrations = manifest.optJSONArray("migrations");
        if (migrations != null && !repairAssets) {
            int n = packs.length();
            String[] ids = new String[n], shas = new String[n];
            for (int i = 0; i < n; i++) {
                ids[i] = packs.getJSONObject(i).getString("id");
                shas[i] = packs.getJSONObject(i).getString("sha256");
            }
            Map<String, String> have = new HashMap<String, String>();
            JSONArray rows = current.optJSONArray("packs");
            if (rows != null) {
                for (int i = 0; i < rows.length(); i++) {
                    JSONObject row = rows.getJSONObject(i);
                    have.put(row.optString("id"), row.optString("sha256"));
                }
            }
            List<Map<String, String>> froms = new ArrayList<Map<String, String>>();
            for (int i = 0; i < migrations.length(); i++) {
                JSONObject from = migrations.getJSONObject(i).getJSONObject("from");
                Map<String, String> map = new HashMap<String, String>();
                Iterator<String> keys = from.keys();
                while (keys.hasNext()) {
                    String id = keys.next();
                    map.put(id, from.getString(id));
                }
                froms.add(map);
            }
            int hit = PackOrder.matchMigration(have, froms, ids, shas);
            if (hit >= 0) {
                JSONArray delta = migrations.getJSONObject(hit).getJSONArray("deltaPacks");
                String[] dIds = new String[delta.length()], dShas = new String[delta.length()];
                for (int i = 0; i < delta.length(); i++) {
                    dIds[i] = delta.getJSONObject(i).getString("id");
                    dShas[i] = delta.getJSONObject(i).getString("sha256");
                }
                boolean[] plan = new boolean[delta.length()];
                for (int index : PackOrder.planDelta(dIds, dShas, completed)) plan[index] = true;
                return new Effective(delta, plan, true);
            }
        }
        return new Effective(packs, packPlan(current, packs, completed), false);
    }

    private static void validate(JSONObject manifest) throws Exception {
        if (manifest.getInt("schema") != 1 || manifest.getLong("revision") < 1)
            throw new IOException("Unsupported update information");
        validatePacks(manifest.getJSONArray("packs"), 1, 1);
        if (!manifest.has("migrations")) return;
        JSONArray migrations = manifest.getJSONArray("migrations");
        if (migrations.length() > 100) throw new IOException("Invalid migration list");
        for (int i = 0; i < migrations.length(); i++) {
            JSONObject migration = migrations.getJSONObject(i);
            JSONObject from = migration.getJSONObject("from");
            if (from.length() < 1) throw new IOException("Invalid migration information");
            Iterator<String> keys = from.keys();
            while (keys.hasNext()) {
                String id = keys.next();
                if (id.trim().length() == 0 || !(from.get(id) instanceof String) ||
                    !from.getString(id).matches("[a-f0-9]{64}"))
                    throw new IOException("Invalid migration information");
            }
            validatePacks(migration.getJSONArray("deltaPacks"), 0, 0);
        }
    }

    private static void validatePacks(JSONArray packs, int minCount, long minUnpacked) throws Exception {
        if (packs.length() < minCount || packs.length() > 1000) throw new IOException("Invalid data pack list");
        HashSet<String> ids = new HashSet<String>();
        for (int i = 0; i < packs.length(); i++) {
            JSONObject pack = packs.getJSONObject(i);
            if (!pack.getString("id").matches("[a-zA-Z0-9_-]{1,80}") || !ids.add(pack.getString("id")) ||
                !pack.getString("url").startsWith(ASSETS) ||
                !pack.getString("sha256").matches("[a-f0-9]{64}") ||
                pack.getLong("size") < 1 || pack.getLong("size") >= 2147483648L ||
                pack.getLong("unpackedSize") < minUnpacked)
                throw new IOException("Invalid data pack information");
            if (pack.has("overlaps")) {
                Object hints = pack.get("overlaps");
                if (!(hints instanceof JSONArray)) throw new IOException("Invalid data pack information");
                JSONArray row = (JSONArray) hints;
                for (int j = 0; j < row.length(); j++) {
                    Object id = row.get(j);
                    if (!PackOrder.validHint(id))
                        throw new IOException("Invalid data pack information");
                }
            }
        }
    }

    // ---------------------------------------------------------------- update check

    /** True when the active connection is metered (mobile data), so the user should be warned. */
    static boolean metered(Context context) {
        try {
            ConnectivityManager manager = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            return manager != null && manager.isActiveNetworkMetered();
        } catch (RuntimeException error) {
            return false;
        }
    }

    /**
     * Reads latest.json once and reports what the waiting data and app updates would weigh.
     * Returns null when offline, on any error, or when the check takes longer than ~8 seconds, so the
     * caller can start the game without holding it up. Nothing is downloaded beyond the small manifest.
     */
    public static UpdateInfo checkLatest(final Context context) {
        return checkLatestWithTimeout(context, "check_latest", 8000L, 4000, 5000);
    }

    /** Short cold-start pre-check before Lapis launches; returns null on offline/error/timeout. */
    public static UpdateInfo checkLatestFast(final Context context, final long joinMs) {
        return checkLatestWithTimeout(context, "check_latest_fast", joinMs, 2500, 3000);
    }

    private static UpdateInfo checkLatestWithTimeout(final Context context, final String key, final long joinMs,
                                                     final int connectMs, final int readMs) {
        final Context appContext = context.getApplicationContext();
        final UpdateInfo[] found = new UpdateInfo[1];
        Thread worker = new Thread(new Runnable() {
            public void run() {
                try {
                    found[0] = checkLatestNow(appContext, key, connectMs, readMs);
                } catch (Exception error) {
                    found[0] = null;
                }
            }
        }, "ExviusUpdateCheck");
        worker.setDaemon(true);
        worker.start();
        try {
            worker.join(joinMs);
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            return null;
        }
        return worker.isAlive() ? null : found[0];
    }

    private static UpdateInfo checkLatestNow(Context context, String key, int connectMs, int readMs) throws Exception {
        if (!online(context)) return null;
        File latest = downloadQuick(context, key, latestNoCacheUrl(), ".json", connectMs, readMs);
        try {
            JSONObject manifest = new JSONObject(read(latest));
            validate(manifest);
            JSONObject current = installed(context);
            long data = 0;
            Effective eff = effective(current, manifest, new HashSet<String>(), false);
            if (manifest.getInt("minAppVersionCode") <= appVersion(context) &&
                (!ready(context) || eff.migrated || manifest.getLong("revision") > current.optLong("revision"))) {
                for (int i = 0; i < eff.packs.length(); i++) {
                    if (eff.plan[i]) data += eff.packs.getJSONObject(i).getLong("size");
                }
                if (PackOrder.promoteOnly(eff.migrated, data) && ready(context) && !hasPending(context) && !working.get()) {
                    try {
                        write(state(context, "installed.json"), manifest.toString());
                    } catch (IOException ignored) {
                    }
                }
            }
            int code = 0, currentCode = appVersion(context);
            String name = "";
            long size = 0;
            JSONObject app = manifest.optJSONObject("app");
            if (app != null && app.optInt("versionCode") > currentCode && app.has("size") &&
                app.optString("url").startsWith(ASSETS) && app.optString("sha256").matches("[a-f0-9]{64}")) {
                code = app.getInt("versionCode");
                name = app.optString("versionName", "");
                if (name.length() == 0) name = app.optString("version", "");
                size = app.getLong("size");
            }
            return new UpdateInfo(data, code, name, size, metered(context));
        } finally {
            try {
                // Separate keys prevent a timed-out fast check from colliding with a background check.
                clearDownload(context, key, ".json");
            } catch (Exception ignored) {
            }
        }
    }

    /** One short attempt at the small update manifest; checkLatest() enforces the overall deadline. */
    private static File downloadQuick(Context context, String key, String url, String suffix,
                                      int connectMs, int readMs) throws Exception {
        File target = downloadFile(context, key, suffix);
        File part = new File(target.getParentFile(), target.getName() + ".part");
        if (part.exists() && !part.delete()) throw new IOException("Cannot restart update check");
        transfer(url, part, -1, 0, 0, true, connectMs, readMs);
        if (target.exists() && !target.delete()) throw new IOException("Cannot replace the update information");
        try {
            android.system.Os.rename(part.getPath(), target.getPath());
        } catch (android.system.ErrnoException error) {
            throw new IOException("Cannot finish the update check", error);
        }
        return target;
    }

    // ---------------------------------------------------------------- download storage

    private static File downloadFolder(Context context) throws IOException {
        File folder = new File(context.getFilesDir(), "exvius/updates");
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException("Download storage is unavailable");
        return folder;
    }
    private static File downloadFile(Context context, String key, String suffix) throws IOException {
        return new File(downloadFolder(context), key + suffix);
    }
    static void progress(String text, long done, long total) {
        Progress current = listener;
        if (current != null) current.update(text, done, total);
        DataDownloadService.updateProgress(text, done, total);
    }

    /** Usable bytes under getFilesDir(), API 18+ (JP minSdk 21). */
    private static long availableBytes(Context context) {
        StatFs stat = new StatFs(context.getFilesDir().getPath());
        return stat.getAvailableBytes();
    }
    private static void ensureSpace(Context context, long packSize, long remainingUnpacked) throws IOException {
        long needed = packSize + remainingUnpacked;
        long available = availableBytes(context);
        if (available < needed)
            throw new IOException("남은 저장 공간이 부족합니다. " + (needed / 1048576) + "MB 이상 필요하지만 여유 공간은 "
                + (available / 1048576) + "MB입니다.");
    }

    // ---------------------------------------------------------------- HTTP transfer (in process)

    private static HttpURLConnection open(String address, long range) throws IOException {
        return open(address, range, 30000, 60000, false);
    }
    private static HttpURLConnection open(String address, long range, int connectTimeout, int readTimeout,
                                          boolean noCache) throws IOException {
        URL url = new URL(address);
        for (int redirect = 0; redirect < 6; redirect++) {
            HttpURLConnection connection = (HttpURLConnection) url.openConnection();
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(connectTimeout);
            connection.setReadTimeout(readTimeout);
            connection.setRequestProperty("User-Agent", "ExviusOfflineKR/0.1.0");
            if (noCache) {
                connection.setUseCaches(false);
                connection.setRequestProperty("Cache-Control", "no-cache");
            }
            if (range > 0) connection.setRequestProperty("Range", "bytes=" + range + "-");
            int code = connection.getResponseCode();
            if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                String location = connection.getHeaderField("Location");
                connection.disconnect();
                if (location == null) throw new IOException("Redirect without an address");
                url = new URL(url, location);
                continue;
            }
            return connection;
        }
        throw new IOException("Too many redirects");
    }

    /** One transfer attempt. Resumes part when possible; the caller retries with backoff. */
    private static void transfer(String address, File part, long expected, long base, long total, boolean small)
            throws IOException {
        transfer(address, part, expected, base, total, small, 30000, 60000);
    }
    private static void transfer(String address, File part, long expected, long base, long total, boolean small,
                                 int connectTimeout, int readTimeout) throws IOException {
        long existing = part.isFile() ? part.length() : 0;
        if (small) {
            existing = 0;
            if (part.exists() && !part.delete()) throw new IOException("Cannot restart download");
        }
        if (expected > 0 && existing == expected) return;
        HttpURLConnection connection = open(address, existing, connectTimeout, readTimeout, small);
        try {
            int code = connection.getResponseCode();
            boolean append;
            if (code == 206 && existing > 0) {
                append = true;
            } else if (code == 200) {
                existing = 0;
                append = false;
            } else {
                throw new IOException("Server replied with HTTP " + code);
            }
            try (InputStream input = connection.getInputStream();
                 FileOutputStream output = new FileOutputStream(part, append)) {
                byte[] buffer = new byte[131072];
                long done = existing;
                long reported = existing >> 20;
                int count;
                while ((count = input.read(buffer)) != -1) {
                    output.write(buffer, 0, count);
                    done += count;
                    if (expected > 0 && done > expected) throw new IOException("Download is larger than expected");
                    long block = done >> 20;
                    if (block != reported || (expected > 0 && done == expected)) {
                        reported = block;
                        progress(small ? "게임 데이터를 확인하는 중..." :
                            "게임 데이터를 내려받는 중: " + ((base + done) / 1048576) + " / " + (total / 1048576) + " MB",
                            base + done, total);
                    }
                }
                output.getFD().sync();
                // A connection that closes early is resumable: keep the .part and let the retry continue it.
                if (expected > 0 && done < expected) throw new IOException("Connection ended early");
            }
        } finally {
            connection.disconnect();
        }
    }

    /** Download a file into files/exvius/updates, resuming a .part file and retrying three times. */
    private static File download(Context context, String key, String url, String suffix, long expected,
                                 long base, long total, boolean small) throws Exception {
        File target = downloadFile(context, key, suffix);
        File part = new File(target.getParentFile(), target.getName() + ".part");
        if (expected > 0 && target.isFile() && target.length() == expected) return target;
        if (expected > 0 && part.isFile() && part.length() > expected && !part.delete())
            throw new IOException("Cannot restart download");
        Exception last = null;
        for (int attempt = 0; attempt < 3; attempt++) {
            if (attempt > 0) Thread.sleep(2000L << (attempt - 1));   // 2s, 4s
            try {
                transfer(url, part, expected, base, total, small);
                last = null;
                break;
            } catch (Exception error) {
                last = error;
            }
        }
        if (last != null) throw new IOException(last.getMessage() == null ?
            "다운로드에 실패했습니다. 연결을 확인하고 다시 시도해 주세요." : last.getMessage(), last);
        if (expected > 0 && part.length() != expected) {
            if (part.length() > expected) part.delete();   // a short .part is kept for the next resume
            throw new IOException("받은 파일 크기가 올바르지 않습니다. 다시 시도해 주세요.");
        }
        if (target.exists() && !target.delete()) throw new IOException("Cannot replace the downloaded file");
        try {
            android.system.Os.rename(part.getPath(), target.getPath());
        } catch (android.system.ErrnoException error) {
            throw new IOException("Cannot finish the download", error);
        }
        return target;
    }

    private static File verifiedPack(Context context, JSONObject pack, long base, long total) throws Exception {
        String hash = pack.getString("sha256"), key = "data_" + hash;
        File file = download(context, key, pack.getString("url"), ".zip", pack.getLong("size"), base, total, false);
        File verified = downloadFile(context, key, ".verified");
        if (file.length() != pack.getLong("size")) {
            clearDownload(context, key, ".zip");
            throw new IOException("Downloaded file has the wrong size. Please retry.");
        }
        if (!verified.isFile() || !read(verified).equals(hash)) {
            progress("받은 게임 데이터를 확인하는 중...", base, total);
            if (!DataPack.sha256(file).equals(hash)) {
                clearDownload(context, key, ".zip");
                verified.delete();
                reportedInRun = true;
                reportUpdaterError(context, "sha256", pack.optString("id", ""), "sha256_mismatch", null);
                throw new IOException("게임 데이터 검증에 실패했습니다. 다시 시도해 주세요.");
            }
            write(verified, hash);
        }
        return file;
    }
    private static void clearDownload(Context context, String key, String suffix) throws Exception {
        preferences(context).edit().remove("download_" + key).commit();
        downloadFile(context, key, suffix).delete();
        downloadFile(context, key, ".verified").delete();
        File part = new File(downloadFolder(context), key + suffix + ".part");
        part.delete();
    }

    // ---------------------------------------------------------------- install

    private static long unpackedFrom(JSONArray packs, boolean[] plan, boolean repairAssets, int from)
            throws Exception {
        long sum = 0;
        for (int i = from; i < packs.length(); i++) {
            JSONObject pack = packs.getJSONObject(i);
            boolean forcePack = repairAssets && pack.getString("id").equals("client-assets");
            if (forcePack || plan[i]) sum += pack.getLong("unpackedSize");
        }
        return sum;
    }

    private static void deleteStaleIndexFiles(Context context) throws IOException {
        File[] leftovers = context.getFilesDir().listFiles();
        if (leftovers == null) return;
        for (File file : leftovers) {
            if (file.isFile() && file.getName().endsWith(".i") && !file.delete())
                throw new IOException("Cannot remove old index file " + file.getName());
        }
    }

    private static void installPending(Context context, boolean repairAssets) throws Exception {
        JSONObject manifest = new JSONObject(read(state(context, "pending.json")));
        validate(manifest);
        if (manifest.getInt("minAppVersionCode") > appVersion(context)) {
            state(context, "pending.json").delete();
            throw new IOException("앱 업데이트가 필요합니다. 설치한 뒤 다시 실행해 주세요.");
        }
        JSONObject current = installed(context);
        File journalFile = state(context, "install-progress.json");
        JSONObject journal = journalFile.isFile() ? new JSONObject(read(journalFile)) : new JSONObject();
        JSONArray completed = journal.optLong("revision") == manifest.getLong("revision") ?
            journal.optJSONArray("completed") : null;
        if (completed == null) completed = new JSONArray();
        HashSet<String> installedHashes = new HashSet<String>();
        for (int i = 0; i < completed.length(); i++) installedHashes.add(completed.getString(i));
        // Re-extract the changed packs and, for each, the later packs that carry the same paths, so
        // an update ends on the clean-install state instead of leaving the older copy on top.
        Effective eff = effective(current, manifest, installedHashes, repairAssets);
        JSONArray packs = eff.packs;
        boolean[] plan = eff.plan;
        long total = 0, transferred = 0;
        for (int i = 0; i < packs.length(); i++) total += packs.getJSONObject(i).getLong("size");
        for (int i = 0; i < packs.length(); i++) {
            JSONObject pack = packs.getJSONObject(i);
            boolean forcePack = repairAssets && pack.getString("id").equals("client-assets");
            if (!forcePack && !plan[i]) {
                transferred += pack.getLong("size");
                continue;
            }
            // Peak use is this zip plus the unpacked size of this and every later pack.
            ensureSpace(context, pack.getLong("size"), unpackedFrom(packs, plan, repairAssets, i));
            File archive = downloadFile(context, "data_" + pack.getString("sha256"), ".zip");
            File verified = downloadFile(context, "data_" + pack.getString("sha256"), ".verified");
            if (!archive.isFile() || archive.length() != pack.getLong("size") || !verified.isFile() ||
                !read(verified).equals(pack.getString("sha256"))) {
                if (!archive.isFile() && !online(context))
                    throw new IOException("게임 데이터 설치를 마치려면 인터넷에 연결해 주세요.");
                archive = verifiedPack(context, pack, transferred, total);
            }
            // Record install-progress.json before deleting .i files or extracting pack 0 so an
            // interrupted install blocks skipping into half-extracted data.
            journal.put("revision", manifest.getLong("revision")).put("completed", completed);
            write(journalFile, journal.toString());
            // Remove stale .i files before writing any new master so an interrupted install cannot mix
            // new masters with old indices.
            deleteStaleIndexFiles(context);
            progress("게임 데이터를 설치하는 중 (" + (i + 1) + "/" + packs.length() + ")...", i, packs.length());
            try {
                DataPack.extract(archive, context.getFilesDir(), pack.getLong("unpackedSize"));
            } catch (java.util.zip.ZipException error) {
                // The verified archive is unreadable (storage corruption): fetch it again next time.
                clearDownload(context, "data_" + pack.getString("sha256"), ".zip");
                reportedInRun = true;
                reportUpdaterError(context, "extract_zip", pack.optString("id", ""), error.getMessage(), error);
                throw new IOException("게임 데이터 팩을 설치하지 못했습니다. 다시 시도해 주세요.", error);
            } catch (IOException error) {
                // Keep the verified archive (no 1.4GB re-download for a full disk or a transient I/O error).
                reportedInRun = true;
                reportUpdaterError(context, "extract_io", pack.optString("id", ""), error.getMessage(), error);
                throw new IOException("게임 데이터 팩을 설치하지 못했습니다. 저장 공간을 확인하고 다시 시도해 주세요.", error);
            }
            transferred += pack.getLong("size");
            completed.put(pack.getString("sha256"));
            journal.put("revision", manifest.getLong("revision")).put("completed", completed);
            write(journalFile, journal.toString());
            clearDownload(context, "data_" + pack.getString("sha256"), ".zip");
        }
        File registryFile = state(context, "registry.json");
        JSONObject registry = new JSONObject(read(registryFile));
        SharedPreferences.Editor registryEdit = context.getSharedPreferences("gamedata", Context.MODE_PRIVATE).edit();
        Iterator<String> keys = registry.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            if (!key.startsWith("keyF_")) throw new IOException("Invalid resource registry key");
            registryEdit.putString(key, registry.getString(key));
        }
        if (!registryEdit.commit()) throw new IOException("Cannot save game resource versions");
        if (!new File(dataRoot(context), "mst_decoded/F_UNIT_MST.ndjson").isFile())
            throw new IOException("The downloaded game data is incomplete");
        // Index files at files/ root belong to the old client data; a stale .i next to the Korean masters
        // is what makes the client read a truncated table and crash. Delete before marking installed so a
        // kill in between repeats this step.
        deleteStaleIndexFiles(context);
        write(state(context, "installed.json"), manifest.toString());
        journalFile.delete();
        state(context, "pending.json").delete();
        for (int i = 0; i < packs.length(); i++)
            clearDownload(context, "data_" + packs.getJSONObject(i).getString("sha256"), ".zip");
    }

    // ---------------------------------------------------------------- public entry points

    public static void prepare(Context context, Progress progress, boolean repairAssets) {
        listener = progress;
        begin(context.getApplicationContext(), true, repairAssets);
    }
    public static void detach(Progress progress) { if (listener == progress) listener = null; }
    private static void begin(Context context, boolean mandatory, boolean repairAssets) {
        if (!working.compareAndSet(false, true)) return;
        try {
            Intent intent = new Intent(context, DataDownloadService.class);
            intent.setAction(DataDownloadService.ACTION_RUN);
            intent.putExtra(DataDownloadService.EXTRA_MANDATORY, mandatory);
            intent.putExtra(DataDownloadService.EXTRA_REPAIR, repairAssets);
            if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent);
            else context.startService(intent);
        } catch (RuntimeException error) {
            working.set(false);
            Progress current = listener;
            if (mandatory && current != null)
                current.failed("게임 데이터를 내려받을 수 없습니다. 다시 시도해 주세요.");
        }
    }

    /**
     * Runs the whole update in the foreground service thread. Only runs when the activity started it
     * after asking the user, so an update never transfers data unseen.
     */
    static void run(Context context, boolean mandatory, boolean repairAssets) {
        reportedInRun = false;
        try {
            if (!mandatory) return;   // nothing may be downloaded without the download screen
            if (repairAssets) {
                if (gameOpened) throw new IOException("게임을 닫았다가 다시 열어 주세요.");
                if (!online(context)) throw new IOException("게임 데이터를 복구하려면 인터넷에 연결해 주세요.");
                if (!hasPending(context)) {
                    File current = state(context, "installed.json");
                    File latest = current.isFile() ? current :
                        download(context, "latest", latestNoCacheUrl(), ".json", -1, 0, 0, true);
                    write(state(context, "pending.json"), read(latest));
                    if (!current.isFile()) clearDownload(context, "latest", ".json");
                }
                installPending(context, true);
            } else if (hasPending(context)) {
                if (gameOpened) throw new IOException("게임을 완전히 종료한 뒤 다시 실행해 주세요.");
                installPending(context, false);
            } else {
                if (!online(context)) throw new IOException("게임 데이터를 내려받으려면 인터넷에 연결해 주세요.");
                File latest = download(context, "latest", latestNoCacheUrl(), ".json", -1, 0, 0, true);
                JSONObject manifest = new JSONObject(read(latest));
                validate(manifest);
                clearDownload(context, "latest", ".json");
                JSONObject current = installed(context);
                boolean needsDataUpdate = manifest.getInt("minAppVersionCode") <= appVersion(context) &&
                    (!ready(context) || effective(current, manifest, new HashSet<String>(), false).migrated ||
                        manifest.getLong("revision") > current.optLong("revision"));
                if (needsDataUpdate) {
                    write(state(context, "pending.json"), manifest.toString());
                    if (!gameOpened) {
                        // First installation, or cold-start update before the game engine opens: install now.
                        installPending(context, false);
                    }
                }
                JSONObject app = manifest.optJSONObject("app");
                if (app != null && app.optInt("versionCode") > appVersion(context))
                    downloadApp(context, app);
                if (needsDataUpdate && gameOpened) {
                    throw new IOException("새 게임 데이터를 설치하려면 게임을 완전히 종료한 뒤 다시 실행해 주세요.");
                }
            }
            Progress current = listener;
            if (ready(context) && current != null) current.complete();
            else if (current != null) current.failed("앱 업데이트가 필요합니다. 설치한 뒤 다시 실행해 주세요.");
        } catch (Exception error) {
            android.util.Log.w("ExviusUpdates", "Update unavailable: " + error.getClass().getSimpleName());
            if (!reportedInRun) {
                reportUpdaterError(context, "run", "", error.getMessage(), error);
            }
            Progress current = listener;
            if (mandatory && current != null) current.failed(error.getMessage() == null ?
                "게임 데이터를 내려받지 못했습니다. 다시 시도해 주세요." : error.getMessage());
        } finally {
            listener = null;
            working.set(false);
        }
    }

    // ---------------------------------------------------------------- APK self-update

    private static void downloadApp(Context context, JSONObject app) throws Exception {
        String url = app.getString("url"), hash = app.getString("sha256");
        if (!url.startsWith(ASSETS) || !hash.matches("[a-f0-9]{64}")) throw new IOException("앱 업데이트 정보가 올바르지 않습니다.");
        long size = app.getLong("size");
        ensureSpace(context, size, 0L);
        File apk = download(context, "app_" + hash, url, ".apk", size, 0, size, false);
        if (apk.length() != app.getLong("size") || !DataPack.sha256(apk).equals(hash)) {
            clearDownload(context, "app_" + hash, ".apk");
            throw new IOException("받은 앱 업데이트 파일을 확인하지 못했습니다. 다시 시도해 주세요.");
        }
        preferences(context).edit().putString("pending_apk_path", apk.getAbsolutePath())
            .putInt("pending_apk_version", app.getInt("versionCode")).commit();
        Activity activity = foreground.get();
        if (activity != null) {
            final Activity target = activity;
            activity.runOnUiThread(new Runnable() {
                public void run() { maybeInstall(target); }
            });
        }
    }

    /**
     * An installed APK update stays in exvius/updates (~200MB) unless removed: once the new version runs, the
     * pending path is cleared, so delete every app_* download except the one still waiting (keep). Skipped
     * while a download runs, so an APK being fetched right now is never touched.
     */
    private static void removeStaleAppDownloads(Context context, File keep) {
        if (working.get()) return;
        File[] files = new File(context.getFilesDir(), "exvius/updates").listFiles();
        if (files == null) return;
        for (File file : files) {
            if (file.isFile() && file.getName().startsWith("app_") && !file.equals(keep) && !file.delete())
                android.util.Log.w("ExviusUpdates", "Cannot remove old app download " + file.getName());
        }
    }

    private static void maybeInstall(Activity activity) {
        try {
            SharedPreferences saved = preferences(activity);
            String path = saved.getString("pending_apk_path", null);
            if (path == null) {
                removeStaleAppDownloads(activity, null);
                return;
            }
            if (activity.isFinishing() || installerShown) return;
            int version = saved.getInt("pending_apk_version", 0);
            File apk = new File(path);
            if (version <= appVersion(activity) || !apk.isFile()) {
                saved.edit().remove("pending_apk_path").remove("pending_apk_version").commit();
                removeStaleAppDownloads(activity, null);
                return;
            }
            if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
                if (!permissionPrompted) {
                    permissionPrompted = true;
                    activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        android.net.Uri.parse("package:" + activity.getPackageName())));
                }
                return;
            }
            // Internal storage cannot be shared with file://, so hand the APK to the system through our own
            // UpdateProvider (the JP APK's androidx FileProvider is obfuscated and cannot be called by name).
            android.net.Uri uri = UpdateProvider.uriFor(activity, apk);
            installerShown = true;
            activity.startActivity(new Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        } catch (Exception error) {
            installerShown = false;
            android.util.Log.w("ExviusUpdates", "Android installer is unavailable: " + error);
        }
    }
}
