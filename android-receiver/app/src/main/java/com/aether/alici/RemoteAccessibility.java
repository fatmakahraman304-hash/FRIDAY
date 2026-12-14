package com.aether.alici;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.WindowManager;
import android.graphics.Bitmap;
import android.graphics.ColorSpace;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.os.Bundle;
import android.util.Base64;
import android.view.Display;
import android.view.View;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;

import java.io.ByteArrayOutputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * What only an accessibility service may do on Android: press the remote's
 * keys for the user, write into the box that has focus (Turkish letters too)
 * and take a picture of the screen. Turned on once by the user in Settings →
 * Accessibility → FRIDAY Alıcı.
 */
public class RemoteAccessibility extends AccessibilityService {
    static volatile RemoteAccessibility instance;
    private static final String TAG = "FRIDAY-Accessibility";
    static final String STATE_KEY = "a11y_last_event";
    static final String TIME_KEY = "a11y_last_event_time";

    private void record(String message) {
        android.util.Log.i(TAG, message);
        ReceiverService.prefs(this).edit()
                .putString(STATE_KEY, message)
                .putLong(TIME_KEY, System.currentTimeMillis())
                .apply();
    }

    @Override protected void onServiceConnected() {
        super.onServiceConnected();
        CrashGuard.install(this);
        instance = this;
        record("Android hizmeti bağladı ✓");
        // Never let a foreground-receiver startup failure crash this
        // separately permissioned accessibility service. Android, not our
        // app, owns the accessibility-service lifecycle.
        try {
            ReceiverService.start(this);
        } catch (Exception ex) {
            android.util.Log.e(TAG, "Receiver launch failed; accessibility remains enabled", ex);
            record("Erişilebilirlik bağlı, alıcı başlatılamadı: " + ex.getClass().getSimpleName());
        }
    }

    // ── FRIDAY home screen: many projector ROMs never ask which launcher to use, so when
    // the stock home screen comes up (home key, closing an app) FRIDAY's opens over it.
    private java.util.Set<String> stockHomes;
    private long lastHomeSwap;

    private java.util.Set<String> stockHomes() {
        if (stockHomes == null) {
            stockHomes = new java.util.HashSet<>();
            try {
                for (android.content.pm.ResolveInfo r : getPackageManager().queryIntentActivities(
                        new android.content.Intent(android.content.Intent.ACTION_MAIN)
                                .addCategory(android.content.Intent.CATEGORY_HOME), 0)) {
                    // By activity, not by package: on Android TV the Settings app also has a
                    // HOME activity (FallbackHome), and covering every Settings screen would
                    // make Settings unusable (seen on the emulator).
                    if (r.activityInfo != null && !getPackageName().equals(r.activityInfo.packageName)
                            && !r.activityInfo.name.endsWith("FallbackHome"))
                        stockHomes.add(r.activityInfo.packageName + "/" + r.activityInfo.name);
                }
            } catch (Exception ignored) { }
        }
        return stockHomes;
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        try {
            if (event == null || event.getEventType() != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return;
            if (!HomeActivity.enabled(this)) return;
            CharSequence pkg = event.getPackageName(), cls = event.getClassName();
            if (pkg == null || cls == null || !stockHomes().contains(pkg + "/" + cls)) return;
            long now = android.os.SystemClock.elapsedRealtime();
            if (now - lastHomeSwap < 800) return;
            lastHomeSwap = now;
            startActivity(new android.content.Intent(this, HomeActivity.class)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK | android.content.Intent.FLAG_ACTIVITY_REORDER_TO_FRONT));
        } catch (Exception ignored) { }
    }
    @Override public void onInterrupt() {
        // onInterrupt is a temporary request by Android, NOT permission revocation.
        android.util.Log.i(TAG, "Android interrupted events");
    }
    @Override public boolean onUnbind(android.content.Intent intent) {
        if (instance == this) instance = null;
        record("Android erişilebilirlik bağlantısını kesti");
        return super.onUnbind(intent);
    }
    @Override public void onDestroy() {
        if (instance == this) instance = null;
        record("Android erişilebilirlik hizmetini durdurdu");
        super.onDestroy();
    }

    private AccessibilityNodeInfo focused() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return null;
        AccessibilityNodeInfo f = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (f == null) f = root.findFocus(AccessibilityNodeInfo.FOCUS_ACCESSIBILITY);
        return f;
    }

    /** back, home, up, down, left, right, ok, recents, power … */
    String key(String k) {
        switch (k) {
            case "back": return performGlobalAction(GLOBAL_ACTION_BACK) ? "Geri." : "Olmadı.";
            case "home": return performGlobalAction(GLOBAL_ACTION_HOME) ? "Ana ekran." : "Olmadı.";
            case "recents": case "apps": return performGlobalAction(GLOBAL_ACTION_RECENTS) ? "Son uygulamalar." : "Olmadı.";
            case "notifications": return performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS) ? "Bildirimler." : "Olmadı.";
            case "power": case "sleep":
                if (Build.VERSION.SDK_INT >= 28) return performGlobalAction(GLOBAL_ACTION_LOCK_SCREEN) ? "Ekran kapatıldı." : "Olmadı.";
                return "Bu Android sürümünde yapılamıyor.";
            default: break;
        }
        int dir;
        int global;
        switch (k) {
            case "up": dir = View.FOCUS_UP; global = 16; break;
            case "down": dir = View.FOCUS_DOWN; global = 17; break;
            case "left": dir = View.FOCUS_LEFT; global = 18; break;
            case "right": dir = View.FOCUS_RIGHT; global = 19; break;
            case "ok": case "enter": dir = 0; global = 20; break;
            default: return "Bilinmeyen tuş: " + k;
        }
        if (Build.VERSION.SDK_INT >= 33 && performGlobalAction(global)) return "Tamam.";
        AccessibilityNodeInfo f = focused();
        if (f == null) return "Ekranda seçili bir şey yok.";
        if (dir == 0) {
            AccessibilityNodeInfo n = f;
            while (n != null && !n.isClickable()) n = n.getParent();
            return n != null && n.performAction(AccessibilityNodeInfo.ACTION_CLICK) ? "Seçildi." : "Seçilemedi.";
        }
        AccessibilityNodeInfo next = f.focusSearch(dir);
        if (next == null) return "O yönde başka bir şey yok.";
        boolean ok = next.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
                || next.performAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS);
        return ok ? "Tamam." : "Odak taşınamadı.";
    }

    /** Write into the focused box (or the first box on screen). */
    String type(String text, boolean enter) {
        AccessibilityNodeInfo f = focused();
        if (f == null || !f.isEditable()) f = firstEditable(getRootInActiveWindow());
        if (f == null) return "Ekranda yazı yazılacak bir kutu yok; önce arama kutusunu aç.";
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        boolean ok = f.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
        if (ok && enter && Build.VERSION.SDK_INT >= 30) {
            f.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId());
        }
        return ok ? "Yazıldı: " + text : "Yazılamadı.";
    }

    private AccessibilityNodeInfo firstEditable(AccessibilityNodeInfo n) {
        if (n == null) return null;
        if (n.isEditable()) return n;
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo r = firstEditable(n.getChild(i));
            if (r != null) return r;
        }
        return null;
    }

    // ── the "mouse": touches drawn as gestures, with a visible dot ─────────────
    /** Size of the last screenshot sent to the model, and its scale to real screen pixels. */
    static volatile int shotW, shotH;
    static volatile float shotScale = 1f;

    private int[] screen() {
        DisplayMetrics m = new DisplayMetrics();
        WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
        wm.getDefaultDisplay().getRealMetrics(m);
        return new int[]{m.widthPixels, m.heightPixels};
    }

    private float[] real(double x, double y) {
        int[] s = screen();
        float sc = shotScale <= 0 ? 1f : shotScale;
        float rx = (float) Math.max(0, Math.min(s[0] - 1, x / sc));
        float ry = (float) Math.max(0, Math.min(s[1] - 1, y / sc));
        return new float[]{rx, ry};
    }

    private boolean gesture(Path path, long ms) {
        if (Build.VERSION.SDK_INT < 24) return false;
        final boolean[] ok = {false};
        final CountDownLatch done = new CountDownLatch(1);
        GestureDescription g = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, Math.max(1, ms))).build();
        boolean sent = dispatchGesture(g, new GestureResultCallback() {
            @Override public void onCompleted(GestureDescription d) { ok[0] = true; done.countDown(); }
            @Override public void onCancelled(GestureDescription d) { done.countDown(); }
        }, new Handler(Looper.getMainLooper()));
        if (!sent) return false;
        try { done.await(ms + 3000, TimeUnit.MILLISECONDS); } catch (InterruptedException ignored) { }
        return ok[0];
    }

    /** A white dot with a ring where FRIDAY touches, so the user can follow her. */
    private void dot(final float x, final float y) {
        final Handler h = new Handler(Looper.getMainLooper());
        h.post(() -> {
            try {
                final WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
                final int size = 64;
                final View v = new View(this) {
                    final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), ring = new Paint(Paint.ANTI_ALIAS_FLAG);
                    { fill.setColor(Color.argb(230, 255, 255, 255)); ring.setColor(Color.rgb(51, 214, 255));
                      ring.setStyle(Paint.Style.STROKE); ring.setStrokeWidth(5); }
                    @Override protected void onDraw(Canvas c) {
                        c.drawCircle(size / 2f, size / 2f, size / 2f - 4, ring);
                        c.drawCircle(size / 2f, size / 2f, 11, fill);
                    }
                };
                WindowManager.LayoutParams lp = new WindowManager.LayoutParams(size, size,
                        WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                                | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                        PixelFormat.TRANSLUCENT);
                lp.gravity = Gravity.TOP | Gravity.START;
                lp.x = Math.round(x - size / 2f);
                lp.y = Math.round(y - size / 2f);
                wm.addView(v, lp);
                h.postDelayed(() -> { try { wm.removeView(v); } catch (Exception ignored) { } }, 900);
            } catch (Exception ignored) { }
        });
    }

    String tap(double x, double y) {
        float[] p = real(x, y);
        dot(p[0], p[1]);
        Path path = new Path(); path.moveTo(p[0], p[1]);
        return gesture(path, 60) ? "Dokundum." : "Olmadı: dokunma gönderilemedi.";
    }

    String longPress(double x, double y) {
        float[] p = real(x, y);
        dot(p[0], p[1]);
        Path path = new Path(); path.moveTo(p[0], p[1]);
        return gesture(path, 900) ? "Basılı tuttum." : "Olmadı: basılı tutulamadı.";
    }

    String swipe(double x, double y, double x2, double y2, long ms) {
        float[] a = real(x, y), b = real(x2, y2);
        dot(a[0], a[1]);
        Path path = new Path(); path.moveTo(a[0], a[1]); path.lineTo(b[0], b[1]);
        boolean ok = gesture(path, ms);
        dot(b[0], b[1]);
        return ok ? "Kaydırdım." : "Olmadı: kaydırılamadı.";
    }

    String scroll(String dir) {
        int[] s = screen();
        float sc = shotScale <= 0 ? 1f : shotScale;
        double w = s[0] * sc, h = s[1] * sc, cx = w / 2, cy = h / 2;
        switch (dir == null ? "down" : dir) {
            case "up": return swipe(cx, h * 0.3, cx, h * 0.7, 400);
            case "left": return swipe(w * 0.3, cy, w * 0.7, cy, 400);
            case "right": return swipe(w * 0.7, cy, w * 0.3, cy, 400);
            default: return swipe(cx, h * 0.7, cx, h * 0.3, 400);
        }
    }

    /** The words on the screen now (app name first), for "ekranda ne var" without a picture. */
    String screenText(int max) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return "";
        StringBuilder out = new StringBuilder();
        CharSequence pkg = root.getPackageName();
        if (pkg != null) out.append("[").append(pkg).append("]\n");
        java.util.ArrayDeque<AccessibilityNodeInfo> q = new java.util.ArrayDeque<>();
        q.add(root);
        int seen = 0;
        while (!q.isEmpty() && out.length() < max && seen++ < 600) {
            AccessibilityNodeInfo n = q.poll();
            if (n == null) continue;
            CharSequence t = n.getText(), d = n.getContentDescription();
            String line = t != null && t.length() > 0 ? t.toString() : d != null ? d.toString() : "";
            if (!line.trim().isEmpty() && n.isVisibleToUser()) out.append(line.trim().replace('\n', ' ')).append('\n');
            for (int i = 0; i < n.getChildCount(); i++) q.add(n.getChild(i));
        }
        return out.length() > max ? out.substring(0, max) : out.toString();
    }

    /** Press the first visible button whose text or description is one of `labels` (case-insensitive). */
    boolean clickText(String... labels) {
        for (AccessibilityWindowInfo w : getWindows()) {
            AccessibilityNodeInfo root = w.getRoot();
            if (root == null) continue;
            java.util.ArrayDeque<AccessibilityNodeInfo> q = new java.util.ArrayDeque<>();
            q.add(root);
            int seen = 0;
            while (!q.isEmpty() && seen++ < 800) {
                AccessibilityNodeInfo n = q.poll();
                if (n == null) continue;
                CharSequence t = n.getText(), d = n.getContentDescription();
                String text = ((t == null ? "" : t) + " " + (d == null ? "" : d)).trim().toLowerCase(new java.util.Locale("tr"));
                for (String l : labels) {
                    if (!text.isEmpty() && text.equals(l.toLowerCase(new java.util.Locale("tr")))) {
                        AccessibilityNodeInfo c = n;
                        while (c != null && !c.isClickable()) c = c.getParent();
                        if (c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true;
                    }
                }
                for (int i = 0; i < n.getChildCount(); i++) q.add(n.getChild(i));
            }
        }
        return false;
    }

    /** JPEG of the screen, base64; null when it could not be taken. */
    String screenshotJpeg() {
        if (Build.VERSION.SDK_INT < 30) return null;
        final String[] out = {null};
        final CountDownLatch done = new CountDownLatch(1);
        takeScreenshot(Display.DEFAULT_DISPLAY, getMainExecutor(), new TakeScreenshotCallback() {
            @Override public void onSuccess(ScreenshotResult r) {
                try {
                    HardwareBuffer hb = r.getHardwareBuffer();
                    ColorSpace cs = r.getColorSpace();
                    Bitmap hw = Bitmap.wrapHardwareBuffer(hb, cs);
                    Bitmap bm = hw.copy(Bitmap.Config.ARGB_8888, false);
                    hb.close();
                    float sc = Math.min(1f, 1024f / Math.max(bm.getWidth(), bm.getHeight()));   // smaller = faster upload
                    if (sc < 1f) bm = Bitmap.createScaledBitmap(bm, Math.round(bm.getWidth() * sc), Math.round(bm.getHeight() * sc), true);
                    shotScale = sc; shotW = bm.getWidth(); shotH = bm.getHeight();
                    ByteArrayOutputStream o = new ByteArrayOutputStream();
                    bm.compress(Bitmap.CompressFormat.JPEG, 65, o);
                    out[0] = Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP);
                } catch (Exception ignored) { }
                done.countDown();
            }
            @Override public void onFailure(int code) { done.countDown(); }
        });
        try { done.await(10, TimeUnit.SECONDS); } catch (InterruptedException ignored) { }
        return out[0];
    }
}
