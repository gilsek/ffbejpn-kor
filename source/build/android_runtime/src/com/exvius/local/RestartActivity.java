package com.exvius.local;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;

/**
 * Trampoline for a clean self-restart after a data update, declared in its own {@code :restart} process
 * (see build/jp_offline_build.py RELEASE_COMPONENTS).
 *
 * <p>The downloader starts this from the game/default process and then kills that process, so the pending
 * game data is installed on a truly cold start. Running in a separate process is required: the game's native
 * code must be gone before {@code pending.json} is unpacked, and Android 10+ background activity launch
 * limits rule out an {@code AlarmManager}/{@code PendingIntent} relaunch. This activity is already a visible
 * foreground activity, so launching the launcher activity from here is allowed under those limits.
 *
 * <p>The caller also passes its own PID. If it is still alive (the caller exited too fast, or the OS reused
 * its process for the relaunch), we kill it explicitly and only then start the fresh downloader after a
 * short delay, which removes the process-reuse race. Staying in the foreground for that delay keeps the
 * {@code startActivity} allowed on Android 10~15.
 */
public final class RestartActivity extends Activity {
    private static final long LAUNCH_DELAY_MS = 300L;
    private boolean scheduled;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        killOldProcess();
        if (scheduled) return;
        scheduled = true;
        new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
            public void run() {
                launch();
                finish();
                Runtime.getRuntime().exit(0);
            }
        }, LAUNCH_DELAY_MS);
    }

    private void killOldProcess() {
        Intent intent = getIntent();
        if (intent == null) return;
        int oldPid = intent.getIntExtra(DataDownloadActivity.EXTRA_MAIN_PID, 0);
        if (oldPid > 0 && oldPid != Process.myPid()) {
            try {
                Process.killProcess(oldPid);
            } catch (RuntimeException ignored) {}
        }
    }

    private void launch() {
        try {
            Intent launcher = new Intent();
            launcher.setClassName(getPackageName(), "com.exvius.local.DataDownloadActivity");
            // Fresh task: the cold-start downloader sees no game activity, installs pending.json, then opens the game.
            launcher.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            startActivity(launcher);
            overridePendingTransition(0, 0);
        } catch (RuntimeException ignored) {}
    }
}
