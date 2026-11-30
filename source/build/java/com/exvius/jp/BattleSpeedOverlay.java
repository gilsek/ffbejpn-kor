package com.exvius.jp;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.ViewGroup;
import android.widget.PopupWindow;
import android.widget.TextView;
import java.lang.ref.WeakReference;

/** FFBE-styled 1x / 2x / 4x battle speed PopupWindow overlay above Cocos2dxGLSurfaceView. */
public final class BattleSpeedOverlay {
    private static final String PREFS = "exvius_battle_speed";
    private static final String KEY_MULT = "mult";
    private static final String KEY_X = "pop_x";
    private static final String KEY_Y = "pop_y";

    private static WeakReference<Activity> sActivity;
    private static TextView sButton;
    private static PopupWindow sPopup;
    private static int sMult = 1;
    private static int sCurX = -1;
    private static int sCurY = -1;
    private static boolean sInBattle = false;
    private static boolean sNativeAttempted = false;

    private BattleSpeedOverlay() {}

    private static native void nativeSetSpeed(int mult);

    private static void safeSetSpeed(int mult) {
        if (!sNativeAttempted) {
            sNativeAttempted = true;
            try {
                System.loadLibrary("exvkr");
            } catch (Throwable ignored) {
            }
        }
        try {
            nativeSetSpeed(mult);
        } catch (Throwable ignored) {
        }
    }

    public static void attach(final Activity activity) {
        if (activity == null) return;
        sActivity = new WeakReference<>(activity);
        SharedPreferences sp = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        int saved = sp.getInt(KEY_MULT, 1);
        sMult = (saved == 2 || saved == 4) ? saved : 1;
        safeSetSpeed(sMult);

        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (isDead(activity)) return;
                ensurePopup(activity);
                if (sInBattle) {
                    showPopup(activity);
                }
            }
        });
    }

    public static void setInBattle(final boolean inBattle) {
        sInBattle = inBattle;
        if (inBattle) {
            safeSetSpeed(sMult);
        }
        WeakReference<Activity> ref = sActivity;
        final Activity act = (ref != null) ? ref.get() : null;
        if (act == null || isDead(act)) return;
        act.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    if (isDead(act)) return;
                    if (inBattle) {
                        showPopup(act);
                    } else {
                        dismissPopup();
                    }
                } catch (Throwable ignored) {
                }
            }
        });
    }

    private static boolean isDead(Activity act) {
        if (act.isFinishing()) return true;
        if (Build.VERSION.SDK_INT >= 17 && act.isDestroyed()) return true;
        return false;
    }

    private static void ensurePopup(final Activity activity) {
        final DisplayMetrics dm = activity.getResources().getDisplayMetrics();
        final float scale = gameScale(dm);
        final int btnW = Math.max(1, Math.round(86f * scale));
        final int btnH = Math.max(1, Math.round(48f * scale));
        if (sPopup != null && sButton != null) {
            applyStyle(sButton, sMult, scale);
            return;
        }
        final TextView btn = new TextView(activity);
        btn.setLayoutParams(new ViewGroup.LayoutParams(btnW, btnH));
        btn.setGravity(Gravity.CENTER);
        btn.setTypeface(Typeface.DEFAULT_BOLD);
        btn.setTextSize(TypedValue.COMPLEX_UNIT_PX, 22f * scale);
        btn.setIncludeFontPadding(false);
        btn.setShadowLayer(2f * scale, 1f * scale, 1f * scale, 0xFF000000);
        btn.setWidth(btnW);
        btn.setHeight(btnH);
        btn.setPadding(0, 0, 0, 0);
        applyStyle(btn, sMult, scale);

        final SharedPreferences prefs = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        int defX = Math.max(0, dm.widthPixels - btnW - Math.round(16f * scale));
        int defY = Math.max(Math.round(210f * scale), (int) (dm.heightPixels * 0.185f));
        sCurX = clamp(prefs.getInt(KEY_X, defX), 0, Math.max(0, dm.widthPixels - btnW));
        sCurY = clamp(prefs.getInt(KEY_Y, defY), 0, Math.max(0, dm.heightPixels - btnH));

        final PopupWindow popup = new PopupWindow(
                btn,
                btnW,
                btnH,
                false);
        popup.setTouchable(true);
        popup.setFocusable(false);
        popup.setOutsideTouchable(false);
        popup.setBackgroundDrawable(new ColorDrawable(0));
        popup.setClippingEnabled(false);

        final int slop = ViewConfiguration.get(activity).getScaledTouchSlop();
        btn.setOnTouchListener(new View.OnTouchListener() {
            private float downRawX, downRawY;
            private int startX, startY;
            private boolean dragging;

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                switch (ev.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        downRawX = ev.getRawX();
                        downRawY = ev.getRawY();
                        startX = sCurX;
                        startY = sCurY;
                        dragging = false;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        float dx = ev.getRawX() - downRawX;
                        float dy = ev.getRawY() - downRawY;
                        if (!dragging && Math.hypot(dx, dy) > slop) {
                            dragging = true;
                        }
                        if (dragging) {
                            sCurX = clamp(Math.round(startX + dx), 0, Math.max(0, dm.widthPixels - btnW));
                            sCurY = clamp(Math.round(startY + dy), 0, Math.max(0, dm.heightPixels - btnH));
                            try {
                                if (popup.isShowing()) {
                                    popup.update(sCurX, sCurY, -1, -1);
                                }
                            } catch (Throwable ignored) {
                            }
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (dragging) {
                            prefs.edit()
                                    .putInt(KEY_X, sCurX)
                                    .putInt(KEY_Y, sCurY)
                                    .apply();
                        } else {
                            sMult = (sMult == 1) ? 2 : (sMult == 2 ? 4 : 1);
                            prefs.edit().putInt(KEY_MULT, sMult).apply();
                            applyStyle(btn, sMult, gameScale(activity.getResources().getDisplayMetrics()));
                            safeSetSpeed(sMult);
                        }
                        return true;
                    case MotionEvent.ACTION_CANCEL:
                        return true;
                    default:
                        return false;
                }
            }
        });

        sButton = btn;
        sPopup = popup;
    }

    private static void showPopup(final Activity activity) {
        ensurePopup(activity);
        if (sPopup == null || sPopup.isShowing()) return;
        final View decor = activity.getWindow() != null ? activity.getWindow().getDecorView() : null;
        if (decor == null) return;
        if (decor.getWindowToken() != null) {
            try {
                sPopup.showAtLocation(decor, Gravity.TOP | Gravity.START, sCurX, sCurY);
            } catch (Throwable ignored) {
            }
        } else {
            decor.post(new Runnable() {
                @Override
                public void run() {
                    if (sInBattle && !isDead(activity) && sPopup != null && !sPopup.isShowing()
                            && decor.getWindowToken() != null) {
                        try {
                            sPopup.showAtLocation(decor, Gravity.TOP | Gravity.START, sCurX, sCurY);
                        } catch (Throwable ignored) {
                        }
                    }
                }
            });
        }
    }

    private static void dismissPopup() {
        if (sPopup != null && sPopup.isShowing()) {
            try {
                sPopup.dismiss();
            } catch (Throwable ignored) {
            }
        }
    }

    private static int clamp(int v, int lo, int hi) {
        return Math.max(lo, Math.min(v, hi));
    }

    private static void applyStyle(TextView btn, int mult, float scale) {
        int top, bottom, stroke, textColor;
        float alpha;
        String label;
        if (mult == 4) {
            top = 0xFF6B420E;
            bottom = 0xFF2E1904;
            stroke = 0xFFFFD24C;
            textColor = 0xFFFFF2B2;
            alpha = 0.98f;
            label = "4x";
        } else if (mult == 2) {
            top = 0xFF1A4B7A;
            bottom = 0xFF0B2240;
            stroke = 0xFF63C5FF;
            textColor = 0xFFFFFFFF;
            alpha = 0.95f;
            label = "2x";
        } else {
            top = 0xFF1B3A4B;
            bottom = 0xFF0A1822;
            stroke = 0xFF8DA4B2;
            textColor = 0xFFFFFFFF;
            alpha = 0.90f;
            label = "1x";
        }
        GradientDrawable bg = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM, new int[] {top, bottom});
        bg.setCornerRadius(8f * scale);
        bg.setStroke(Math.max(2, Math.round(2.2f * scale)), stroke);
        if (Build.VERSION.SDK_INT >= 16) {
            btn.setBackground(bg);
        } else {
            btn.setBackgroundDrawable(bg);
        }
        btn.setTextColor(textColor);
        btn.setAlpha(alpha);
        btn.setText(label);
    }

    private static float gameScale(DisplayMetrics dm) {
        return Math.min(dm.widthPixels / 640f, dm.heightPixels / 1136f);
    }
}
