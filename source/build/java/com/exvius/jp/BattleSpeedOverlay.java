package com.exvius.jp;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.widget.ImageView;
import android.widget.PopupWindow;
import java.io.InputStream;
import java.lang.ref.WeakReference;

public final class BattleSpeedOverlay {
    private static final String PREFS = "exvius_battle_speed";
    private static final String KEY_MULT = "mult";
    private static final String KEY_X = "pop_x";
    private static final String KEY_Y = "pop_y";
    private static final boolean DRAG_ENABLED = false;

    private static final float DESIGN_W = 640f;
    private static final float COMMON_H = 960f;
    private static final float BTN_X = 389f;
    private static final float BTN_Y = 880f;
    private static final float BTN_W = 82f;
    private static final float BTN_H = 80f;

    private static WeakReference<Activity> sActivity;
    private static ImageView sButton;
    private static PopupWindow sPopup;
    private static int sMult = 1;
    private static int sCurX = -1;
    private static int sCurY = -1;
    private static int sBtnW = 0;
    private static int sBtnH = 0;
    private static boolean sInBattle = false;
    private static boolean sNativeAttempted = false;
    private static final Drawable[] sDrawNormal = new Drawable[3];
    private static final Drawable[] sDrawPressed = new Drawable[3];

    private BattleSpeedOverlay() {}

    private static native void nativeSetSpeed(int mult);

    private static native int nativeGetSpeed();

    private static void ensureNativeLoaded() {
        if (!sNativeAttempted) {
            sNativeAttempted = true;
            try {
                System.loadLibrary("exvkr");
            } catch (Throwable ignored) {
            }
        }
    }

    private static void safeSetSpeed(int mult) {
        ensureNativeLoaded();
        try {
            nativeSetSpeed(mult);
        } catch (Throwable ignored) {
        }
    }

    private static int safeGetSpeed() {
        ensureNativeLoaded();
        try {
            int v = nativeGetSpeed();
            return (v == 2 || v == 4) ? v : 1;
        } catch (Throwable ignored) {
            return sMult;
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
            sMult = safeGetSpeed();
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
                        if (sButton != null) {
                            applyStyle(sButton, sMult);
                        }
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

    private static final class Transform {
        final float scale;
        final float offX;
        final float offY;
        final float designH;

        Transform(float scale, float offX, float offY, float designH) {
            this.scale = scale;
            this.offX = offX;
            this.offY = offY;
            this.designH = designH;
        }
    }

    private static Transform computeTransform(DisplayMetrics dm) {
        float w = dm.widthPixels;
        float h = dm.heightPixels;
        float designH;
        int policy;
        if (h <= 960f) {
            designH = 960f;
            policy = 2;
        } else {
            int ratio = (int) (h * 100f / w);
            if (ratio == 150) {
                designH = 1136f;
                policy = 2;
            } else if (ratio == 160) {
                designH = 1024f;
                policy = 2;
            } else if (ratio < 177) {
                designH = 960f;
                policy = 0;
            } else {
                designH = 1136f;
                policy = 2;
            }
        }
        float scale;
        float offX;
        float offY;
        if (policy == 2) {
            scale = Math.min(w / DESIGN_W, h / designH);
            offX = (w - DESIGN_W * scale) / 2f;
            offY = (h - designH * scale) / 2f;
        } else {
            scale = w / DESIGN_W;
            offX = 0f;
            offY = h - designH * scale;
        }
        return new Transform(scale, offX, offY, designH);
    }

    private static void updatePosition(DisplayMetrics dm) {
        Transform t = computeTransform(dm);
        sBtnW = Math.max(1, Math.round(BTN_W * t.scale));
        sBtnH = Math.max(1, Math.round(BTN_H * t.scale));
        float designY = BTN_Y + (t.designH - COMMON_H);
        sCurX = Math.round(t.offX + BTN_X * t.scale);
        sCurY = Math.round(t.offY + designY * t.scale);
    }

    private static int multIndex(int mult) {
        return mult == 4 ? 2 : (mult == 2 ? 1 : 0);
    }

    private static Drawable loadSpeedDrawable(Context ctx, int mult, boolean pressed) {
        int idx = multIndex(mult);
        Drawable cached = pressed ? sDrawPressed[idx] : sDrawNormal[idx];
        if (cached != null) return cached;
        Drawable loaded = null;
        String name = "exvius/speed/speed_x" + mult + (pressed ? "_btn2_s1.png" : "_btn1_s1.png");
        try {
            AssetManager am = ctx.getAssets();
            InputStream is = am.open(name);
            Bitmap bmp = BitmapFactory.decodeStream(is);
            is.close();
            if (bmp != null) {
                loaded = new BitmapDrawable(ctx.getResources(), bmp);
            }
        } catch (Throwable ignored) {
        }
        if (loaded == null) {
            loaded = fallbackDrawable(mult);
        }
        if (pressed) {
            sDrawPressed[idx] = loaded;
        } else {
            sDrawNormal[idx] = loaded;
        }
        return loaded;
    }

    private static Drawable fallbackDrawable(int mult) {
        int top, bottom, stroke;
        if (mult == 4) {
            top = 0xFF6B420E;
            bottom = 0xFF2E1904;
            stroke = 0xFFFFD24C;
        } else if (mult == 2) {
            top = 0xFF1A4B7A;
            bottom = 0xFF0B2240;
            stroke = 0xFF63C5FF;
        } else {
            top = 0xFF1B3A4B;
            bottom = 0xFF0A1822;
            stroke = 0xFF8DA4B2;
        }
        GradientDrawable bg = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM, new int[] {top, bottom});
        bg.setCornerRadius(8f);
        bg.setStroke(2, stroke);
        return bg;
    }

    private static void applyStyle(ImageView btn, int mult) {
        btn.setImageDrawable(loadSpeedDrawable(btn.getContext(), mult, false));
    }

    private static void applyPressed(ImageView btn, int mult, boolean pressed) {
        btn.setImageDrawable(loadSpeedDrawable(btn.getContext(), mult, pressed));
    }

    private static void ensurePopup(final Activity activity) {
        final DisplayMetrics dm = activity.getResources().getDisplayMetrics();
        updatePosition(dm);
        if (sPopup != null && sButton != null) {
            if (sPopup.getWidth() == sBtnW && sPopup.getHeight() == sBtnH) {
                return;
            }
            dismissPopup();
            sPopup = null;
            sButton = null;
        }
        final ImageView btn = new ImageView(activity);
        btn.setScaleType(ImageView.ScaleType.FIT_XY);
        btn.setLayoutParams(new android.view.ViewGroup.LayoutParams(sBtnW, sBtnH));

        final SharedPreferences prefs = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (DRAG_ENABLED) {
            sCurX = clamp(prefs.getInt(KEY_X, sCurX), 0, Math.max(0, dm.widthPixels - sBtnW));
            sCurY = clamp(prefs.getInt(KEY_Y, sCurY), 0, Math.max(0, dm.heightPixels - sBtnH));
        }

        final PopupWindow popup = new PopupWindow(btn, sBtnW, sBtnH, false);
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
                        if (!DRAG_ENABLED) {
                            applyPressed(btn, sMult, true);
                        }
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        if (DRAG_ENABLED) {
                            float dx = ev.getRawX() - downRawX;
                            float dy = ev.getRawY() - downRawY;
                            if (!dragging && Math.hypot(dx, dy) > slop) {
                                dragging = true;
                            }
                            if (dragging) {
                                sCurX = clamp(Math.round(startX + dx), 0, Math.max(0, dm.widthPixels - sBtnW));
                                sCurY = clamp(Math.round(startY + dy), 0, Math.max(0, dm.heightPixels - sBtnH));
                                try {
                                    if (popup.isShowing()) {
                                        popup.update(sCurX, sCurY, -1, -1);
                                    }
                                } catch (Throwable ignored) {
                                }
                            }
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (DRAG_ENABLED && dragging) {
                            prefs.edit()
                                    .putInt(KEY_X, sCurX)
                                    .putInt(KEY_Y, sCurY)
                                    .apply();
                        } else {
                            sMult = (sMult == 1) ? 2 : (sMult == 2 ? 4 : 1);
                            prefs.edit().putInt(KEY_MULT, sMult).apply();
                            applyStyle(btn, sMult);
                            safeSetSpeed(sMult);
                        }
                        return true;
                    case MotionEvent.ACTION_CANCEL:
                        applyStyle(btn, sMult);
                        return true;
                    default:
                        return false;
                }
            }
        });

        applyStyle(btn, sMult);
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
}
