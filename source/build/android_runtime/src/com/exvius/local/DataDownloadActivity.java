package com.exvius.local;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import java.util.Locale;

/**
 * First-install data download and the visible update prompt. The game is only started after the user
 * answered, so nothing is transferred unseen or without being told how large it is.
 */
public final class DataDownloadActivity extends Activity implements DataUpdates.Progress {
    static final String EXTRA_START_UPDATE = "exvius_start_update";
    private static final String METERED_WARNING =
        "현재 모바일 데이터로 연결돼 있습니다. 요금제에 따라 데이터 요금이 나올 수 있으니 Wi-Fi 연결을 권장합니다.";

    private TextView status;
    private ProgressBar progress;
    private Button retry;
    private Button play;
    private boolean repairAssets;
    private boolean destroyed;
    private boolean startedFromGame;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        DataUpdates.initialize(getApplicationContext());
        if (getIntent() != null && getIntent().getBooleanExtra(EXTRA_START_UPDATE, false)) {
            startedFromGame = true;
            DataUpdates.resetInstallPrompts();
            requestNotificationPermission();
            showDownloadPage();
            status.setText("게임 데이터를 내려받을 준비를 하고 있습니다.");
            progress.setIndeterminate(true);
            DataUpdates.prepare(this, this, false);
            return;
        }
        if (DataUpdates.ready(this) && (!DataUpdates.hasPending(this) || DataUpdates.gameOpened())) {
            Thread prewarm = new Thread(new Runnable() {
                public void run() {
                    try {
                        Class<?> cls = Class.forName("com.exvius.local.LocalGameBridge");
                        cls.getMethod("titleAction", String.class).invoke(null, "status");
                    } catch (Throwable ignored) {}
                }
            }, "ExviusEnginePrewarm");
            prewarm.setDaemon(true);
            prewarm.start();
            DataUpdates.checkLatestInBackground(getApplicationContext());
            openGame();
            return;
        }
        requestNotificationPermission();
        repairAssets = DataUpdates.clientAssetsMissing(this);
        showDownloadPage();
        if (DataUpdates.ready(this) || DataUpdates.hasPending(this)) {
            // A release install ordered on an earlier launch, or a resume of an interrupted first install.
            DataUpdates.prepare(this, this, repairAssets);
            return;
        }
        askFirstInstall();
    }

    private void requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, 1);
        }
    }

    private void showDownloadPage() {
        if (status != null) return;
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        int padding = (int) (24 * getResources().getDisplayMetrics().density);
        page.setPadding(padding, padding, padding, padding);
        TextView title = new TextView(this);
        title.setText("Exvius KR");
        title.setTextSize(28);
        title.setGravity(Gravity.CENTER);
        page.addView(title);
        status = new TextView(this);
        status.setText("게임 데이터를 내려받을 준비를 하고 있습니다.\n설치가 끝나면 오프라인으로 플레이할 수 있습니다.");
        status.setTextSize(17);
        status.setGravity(Gravity.CENTER);
        status.setPadding(0, padding, 0, padding);
        page.addView(status);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(1000);
        page.addView(progress, new LinearLayout.LayoutParams(-1, -2));
        retry = new Button(this);
        retry.setText("다시 시도");
        retry.setVisibility(View.GONE);
        retry.setOnClickListener(new View.OnClickListener() {
            public void onClick(View view) {
                retry.setVisibility(View.GONE);
                play.setVisibility(View.GONE);
                progress.setIndeterminate(true);
                DataUpdates.prepare(DataDownloadActivity.this, DataDownloadActivity.this, repairAssets);
            }
        });
        page.addView(retry);
        play = new Button(this);
        play.setText("나중에 하고 게임 시작");
        play.setVisibility(View.GONE);
        play.setOnClickListener(new View.OnClickListener() {
            public void onClick(View view) { openGame(); }
        });
        page.addView(play);
        setContentView(page);
    }

    /** First install: tell the full size and the metered warning before starting the download. */
    private void askFirstInstall() {
        status.setText("게임 데이터를 내려받을 준비를 하고 있습니다.");
        progress.setIndeterminate(true);
        new Thread(new Runnable() {
            public void run() {
                final DataUpdates.UpdateInfo info = DataUpdates.checkLatest(DataDownloadActivity.this);
                runOnUiThread(new Runnable() {
                    public void run() {
                        if (destroyed || isFinishing()) return;
                        if (info == null || !info.hasUpdate()) {
                            // Size unknown (offline or a slow server): still ask first, never start unasked.
                            progress.setIndeterminate(false);
                            showFirstInstallPrompt(new DataUpdates.UpdateInfo(0, 0, "", 0,
                                DataUpdates.metered(DataDownloadActivity.this)));
                            return;
                        }
                        showFirstInstallPrompt(info);
                    }
                });
            }
        }, "ExviusFirstInstallCheck").start();
    }

    private void showFirstInstallPrompt(final DataUpdates.UpdateInfo info) {
        StringBuilder text = new StringBuilder();
        if (info.dataBytes > 0) text.append("게임 데이터 ").append(sizeText(info.dataBytes)).append("를 내려받습니다.");
        else text.append("게임 데이터(약 14GB)를 내려받습니다.");
        text.append("\n받는 동안 앱을 닫지 마세요.");
        if (info.metered) text.append("\n\n").append(METERED_WARNING);
        new AlertDialog.Builder(this)
            .setTitle("게임 데이터 다운로드")
            .setMessage(text.toString())
            .setCancelable(false)
            .setPositiveButton("받기", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface dialog, int which) {
                    if (destroyed || isFinishing()) return;
                    status.setText("게임 데이터를 내려받을 준비를 하고 있습니다.");
                    progress.setIndeterminate(true);
                    DataUpdates.prepare(DataDownloadActivity.this, DataDownloadActivity.this, repairAssets);
                }
            })
            .setNegativeButton("종료", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface dialog, int which) { finish(); }
            })
            .show();
    }

    static String sizeText(long bytes) {
        double mb = bytes / 1048576.0;
        if (mb >= 1024) return String.format(Locale.US, "%.2fGB", mb / 1024);
        return String.format(Locale.US, "%.1fMB", mb);
    }

    private void openGame() {
        if (startedFromGame) {
            finish();
            overridePendingTransition(0, 0);
            return;
        }
        Intent game = new Intent();
        game.setClassName(getPackageName(), "com.square_enix.ffbejpn.Lapis");
        startActivity(game);
        overridePendingTransition(0, 0);
        finish();
    }

    @Override public void onDestroy() {
        destroyed = true;
        DataUpdates.detach(this);
        super.onDestroy();
    }

    @Override public void update(final String message, final long done, final long total) {
        runOnUiThread(new Runnable() {
            public void run() {
                if (isFinishing() || status == null) return;
                status.setText(message);
                progress.setIndeterminate(total <= 0);
                if (total > 0) progress.setProgress((int) Math.min(1000L, done * 1000L / total));
            }
        });
    }

    @Override public void complete() {
        runOnUiThread(new Runnable() {
            public void run() { if (!isFinishing()) openGame(); }
        });
    }

    @Override public void failed(final String message) {
        runOnUiThread(new Runnable() {
            public void run() {
                if (isFinishing()) return;
                if (status == null) showDownloadPage();
                status.setText(message);
                progress.setIndeterminate(false);
                retry.setVisibility(View.VISIBLE);
                if (DataUpdates.ready(DataDownloadActivity.this) && !DataUpdates.hasPartialInstall(DataDownloadActivity.this))
                    play.setVisibility(View.VISIBLE);
            }
        });
    }
}
