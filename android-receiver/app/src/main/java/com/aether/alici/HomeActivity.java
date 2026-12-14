package com.aether.alici;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * FRIDAY's home screen for the projector: instead of the stock blue grid, a dark HUD
 * with the clock and big app cards that the remote moves between (D-pad, OK).
 *
 * It is the projector's HOME only when the user picks it ("FRIDAY ana ekranı" in the
 * Alıcı, or the system's home chooser); the last card always opens the system home
 * screen again, so nobody can get stuck here.
 */
public class HomeActivity extends Activity {
    private static final int CYAN = Color.rgb(167, 123, 255);
    private static final int TEXT = Color.rgb(241, 235, 255);
    private static final int MUTED = Color.rgb(143, 134, 186);
    private static final int CARD = Color.rgb(22, 16, 58);

    /** Shown first, in this order, when installed. */
    private static final String[] FAVOURITES = {
            "com.google.android.youtube.tv", "com.google.android.youtube", "com.netflix.ninja", "com.netflix.mediaclient",
            "com.android.chrome", "com.amazon.amazonvideo.livingroom", "com.amazon.avod.thirdpartyclient",
            "com.disney.disneyplus", "com.spotify.tv.android", "com.spotify.music", "com.android.vending",
    };

    private final Handler clockTick = new Handler(Looper.getMainLooper());
    private TextView clock, date;
    private GridLayout favGrid, grid;
    private int favW, favH, cardW, cardH, gap;
    private final Map<String, Integer> tint = new java.util.HashMap<>();

    static final String PREF = "friday_home";

    static boolean enabled(Context c) { return ReceiverService.prefs(c).getBoolean(PREF, false); }

    static void setEnabled(Context c, boolean on) { ReceiverService.prefs(c).edit().putBoolean(PREF, on).apply(); }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (applySwitch(getIntent())) return;
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN, WindowManager.LayoutParams.FLAG_FULLSCREEN);

        DisplayMetrics m = getResources().getDisplayMetrics();
        int pad = Math.round(m.widthPixels * 0.045f);
        gap = Math.round(m.widthPixels * 0.018f);
        boolean wide = m.widthPixels >= m.heightPixels;
        int favCols = wide ? 4 : 2, columns = wide ? 6 : 3;
        int usable = m.widthPixels - 2 * pad;
        favW = (usable - (favCols - 1) * gap) / favCols;
        favH = Math.round(favW * 0.5625f);
        cardW = (usable - (columns - 1) * gap) / columns;
        cardH = Math.round(cardW * 0.62f);

        FrameLayout root = new FrameLayout(this);
        root.addView(new Backdrop(this), new FrameLayout.LayoutParams(-1, -1));

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(pad, Math.round(pad * 0.7f), pad, pad);

        // header: FRIDAY on the left, the clock on the right
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout brand = new LinearLayout(this);
        brand.setOrientation(LinearLayout.VERTICAL);
        TextView name = text("FRIDAY", px(m, 0.034f), TEXT, true);
        name.setLetterSpacing(0.32f);
        name.setShadowLayer(18, 0, 0, Color.argb(160, 51, 214, 255));
        brand.addView(name);
        TextView sub = text("AI OS · PROJEKSİYON", px(m, 0.011f), CYAN, false);
        sub.setLetterSpacing(0.25f);
        brand.addView(sub);
        header.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout time = new LinearLayout(this);
        time.setOrientation(LinearLayout.VERTICAL);
        time.setGravity(Gravity.END);
        clock = text("", px(m, 0.040f), TEXT, true);
        clock.setTypeface(Typeface.create("sans-serif-light", Typeface.NORMAL));
        date = text("", px(m, 0.012f), MUTED, false);
        date.setLetterSpacing(0.08f);
        time.addView(clock);
        time.addView(date);
        header.addView(time);
        page.addView(header);

        View rule = new View(this);
        rule.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{Color.argb(200, 51, 214, 255), Color.argb(0, 51, 214, 255)}));
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, Math.max(2, Math.round(m.density * 1.5f)));
        rp.topMargin = Math.round(pad * 0.35f);
        rp.bottomMargin = Math.round(pad * 0.45f);
        page.addView(rule, rp);

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setClipChildren(false);
        body.setClipToPadding(false);
        body.setPadding(gap / 2, gap / 2, gap / 2, gap);

        body.addView(sectionTitle(m, "FAVORİLER"));
        favGrid = new GridLayout(this);
        favGrid.setColumnCount(favCols);
        favGrid.setClipChildren(false);
        favGrid.setClipToPadding(false);
        body.addView(favGrid);

        View spacer = new View(this);
        body.addView(spacer, new LinearLayout.LayoutParams(1, Math.round(gap * 0.6f)));
        body.addView(sectionTitle(m, "TÜM UYGULAMALAR"));
        grid = new GridLayout(this);
        grid.setColumnCount(columns);
        grid.setClipChildren(false);
        grid.setClipToPadding(false);
        body.addView(grid);

        ScrollView scroll = new ScrollView(this);
        scroll.setClipChildren(false);
        scroll.setClipToPadding(false);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setFillViewport(true);
        scroll.addView(body);
        page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        root.addView(page, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
    }

    /** "friday_home" extra from the laptop or the Alıcı: on/off. True when it closed itself. */
    private boolean applySwitch(Intent in) {
        if (in == null || !in.hasExtra("friday_home")) return false;
        boolean on = in.getBooleanExtra("friday_home", true);
        setEnabled(this, on);
        if (on) return false;
        finish();                                   // switched off: nothing to show
        return true;
    }

    // singleTask: a second start (the laptop switching it off) arrives here, not in onCreate
    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        applySwitch(intent);
    }

    @Override protected void onResume() {
        super.onResume();
        fillApps();                       // apps installed or removed since last time
        tick.run();
    }

    @Override protected void onPause() {
        super.onPause();
        clockTick.removeCallbacks(tick);
    }

    @Override public void onBackPressed() { /* this is home: there is nowhere further back */ }

    @Override public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) return true;
        return super.onKeyDown(keyCode, event);
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            Date now = new Date();
            Locale tr = new Locale("tr", "TR");
            clock.setText(new SimpleDateFormat("HH:mm", tr).format(now));
            date.setText(new SimpleDateFormat("d MMMM EEEE", tr).format(now).toUpperCase(tr));
            clockTick.postDelayed(this, 15000);
        }
    };

    // ── the app cards ───────────────────────────────────────────────────────

    private static final class App {
        final String label; final ComponentName component; final Drawable banner, icon;
        boolean favourite;
        App(String label, ComponentName c, Drawable banner, Drawable icon) {
            this.label = label; this.component = c; this.banner = banner; this.icon = icon;
        }
    }

    private View sectionTitle(DisplayMetrics m, String title) {
        TextView t = text(title, px(m, 0.0105f), CYAN, true);
        t.setLetterSpacing(0.3f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.bottomMargin = Math.round(gap * 0.7f);
        t.setLayoutParams(lp);
        return t;
    }

    private void fillApps() {
        View focused = getCurrentFocus();
        String keep = focused != null && focused.getTag() instanceof String ? (String) focused.getTag() : null;
        favGrid.removeAllViews();
        grid.removeAllViews();
        List<App> apps = apps();
        View first = null, again = null;
        int favCount = 0;
        for (App a : apps) {
            boolean fav = a.favourite && favCount < favGrid.getColumnCount() * 2;
            if (fav) favCount++;
            View card = fav ? card(a, favW, favH, true) : card(a, cardW, cardH, false);
            if (first == null) first = card;
            if (keep != null && keep.equals(card.getTag())) again = card;
            (fav ? favGrid : grid).addView(card);
        }
        View sys = systemHomeCard();
        if (sys != null) grid.addView(sys);
        View target = again != null ? again : first;
        if (target != null) target.post(target::requestFocus);
    }

    private List<App> apps() {
        PackageManager pm = getPackageManager();
        Map<String, App> byPkg = new LinkedHashMap<>();
        for (String cat : new String[]{Intent.CATEGORY_LEANBACK_LAUNCHER, Intent.CATEGORY_LAUNCHER}) {
            List<ResolveInfo> list = pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(cat), 0);
            for (ResolveInfo r : list) {
                ActivityInfo ai = r.activityInfo;
                if (ai == null || byPkg.containsKey(ai.packageName)) continue;
                if (getPackageName().equals(ai.packageName) && HomeActivity.class.getName().equals(ai.name)) continue;
                Drawable banner = null, icon = null;
                try { banner = ai.loadBanner(pm); } catch (Exception ignored) { }
                if (banner == null) try { banner = ai.applicationInfo.loadBanner(pm); } catch (Exception ignored) { }
                try { icon = ai.loadIcon(pm); } catch (Exception ignored) { }
                String label = String.valueOf(ai.loadLabel(pm));
                byPkg.put(ai.packageName, new App(label, new ComponentName(ai.packageName, ai.name), banner, icon));
            }
        }
        List<App> out = new ArrayList<>();
        Set<String> used = new HashSet<>();
        for (String pkg : FAVOURITES) {
            App a = byPkg.get(pkg);
            if (a != null && used.add(a.label.toLowerCase(Locale.ROOT))) { a.favourite = true; out.add(a); }
        }
        List<App> rest = new ArrayList<>();
        for (App a : byPkg.values()) if (!out.contains(a)) rest.add(a);
        Collections.sort(rest, (x, y) -> x.label.compareToIgnoreCase(y.label));
        for (App a : rest) if (used.add(a.label.toLowerCase(Locale.ROOT) + a.component.getPackageName())) out.add(a);
        return out;
    }

    /**
     * One tile. Banners (TV apps) fill it; plain icons sit on a glassy tile tinted with
     * the icon's own colour, with the name under it — so even phone apps look at home.
     */
    private View card(App a, int w, int h, boolean big) {
        float r = h * 0.1f;
        FrameLayout card = new FrameLayout(this);
        card.setTag(a.component.flattenToShortString());
        card.setFocusable(true);
        card.setFocusableInTouchMode(true);
        card.setClickable(true);
        int accent = accent(a);
        GradientDrawable bg = new GradientDrawable(GradientDrawable.Orientation.TL_BR, new int[]{
                blend(accent, Color.rgb(13, 10, 38), 0.55f), blend(accent, Color.rgb(7, 6, 26), 0.82f)});
        bg.setCornerRadius(r);
        card.setBackground(bg);
        card.setClipToOutline(true);
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            card.setOutlineSpotShadowColor(CYAN);
            card.setOutlineAmbientShadowColor(CYAN);
        }

        if (a.banner != null) {
            ImageView img = new ImageView(this);
            img.setImageDrawable(a.banner);
            img.setScaleType(ImageView.ScaleType.CENTER_CROP);
            card.addView(img, new FrameLayout.LayoutParams(-1, -1));
        } else {
            // soft light from the top-left, like glass
            View shine = new View(this);
            shine.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                    new int[]{Color.argb(46, 255, 255, 255), Color.argb(0, 255, 255, 255)}));
            card.addView(shine, new FrameLayout.LayoutParams(-1, -1));
            LinearLayout inner = new LinearLayout(this);
            inner.setOrientation(big ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
            inner.setGravity(Gravity.CENTER);
            inner.setPadding(Math.round(w * 0.07f), 0, Math.round(w * 0.07f), 0);
            ImageView img = new ImageView(this);
            img.setImageDrawable(a.icon);
            int s = Math.round(h * (big ? 0.48f : 0.44f));
            inner.addView(img, new LinearLayout.LayoutParams(s, s));
            float sp = Math.max(11f, h * (big ? 0.13f : 0.105f) / getResources().getDisplayMetrics().scaledDensity);
            TextView t = text(a.label, sp, TEXT, big);
            t.setSingleLine(!big);
            t.setMaxLines(2);
            t.setEllipsize(TextUtils.TruncateAt.END);
            t.setGravity(big ? Gravity.START | Gravity.CENTER_VERTICAL : Gravity.CENTER);
            t.setShadowLayer(6, 0, 1, Color.argb(160, 0, 0, 0));
            LinearLayout.LayoutParams tl = big ? new LinearLayout.LayoutParams(0, -2, 1) : new LinearLayout.LayoutParams(-1, -2);
            if (big) tl.leftMargin = Math.round(w * 0.06f); else tl.topMargin = Math.round(h * 0.07f);
            inner.addView(t, tl);
            card.addView(inner, new FrameLayout.LayoutParams(-1, -1));
        }
        // the frame sits above the picture, so the focus ring shows on banners too
        View frame = new View(this);
        frame.setBackground(frame(false, r));
        card.addView(frame, new FrameLayout.LayoutParams(-1, -1));

        card.setOnFocusChangeListener((v, has) -> {
            frame.setBackground(frame(has, r));
            v.animate().scaleX(has ? 1.09f : 1f).scaleY(has ? 1.09f : 1f).translationZ(has ? 18f : 0f)
                    .setDuration(160).setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
            v.setElevation(has ? 20f : 2f);
        });
        card.setElevation(2f);
        card.setOnClickListener(v -> {
            if ("Sistem ana ekranı".equals(a.label)) {
                setEnabled(this, false);          // the user wants the old one: stop covering it
                android.widget.Toast.makeText(this, "Eski ana ekran. FRIDAY'a dönmek için Alıcı → 'FRIDAY ana ekranını kullan'",
                        android.widget.Toast.LENGTH_LONG).show();
            }
            v.animate().scaleX(0.97f).scaleY(0.97f).setDuration(70).withEndAction(() -> launch(a.component)).start();
        });
        card.setContentDescription(a.label);

        GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
        lp.width = w;
        lp.height = h;
        lp.setMargins(0, 0, gap, gap);
        card.setLayoutParams(lp);
        return card;
    }

    /** The icon's main colour (bright, not grey), cached per app. */
    private int accent(App a) {
        String k = a.component.flattenToShortString();
        Integer hit = tint.get(k);
        if (hit != null) return hit;
        int c = Color.rgb(60, 40, 120);
        Drawable d = a.banner != null ? a.banner : a.icon;
        if (d != null) {
            try {
                android.graphics.Bitmap b = android.graphics.Bitmap.createBitmap(24, 24, android.graphics.Bitmap.Config.ARGB_8888);
                Canvas cv = new Canvas(b);
                d.setBounds(0, 0, 24, 24);
                d.draw(cv);
                long rs = 0, gs = 0, bs = 0, n = 0;
                for (int y = 0; y < 24; y++) for (int x = 0; x < 24; x++) {
                    int p = b.getPixel(x, y);
                    if (Color.alpha(p) < 160) continue;
                    float[] hsv = new float[3];
                    Color.colorToHSV(p, hsv);
                    if (hsv[1] < 0.25f || hsv[2] < 0.2f) continue;      // skip white, grey and black
                    rs += Color.red(p); gs += Color.green(p); bs += Color.blue(p); n++;
                }
                if (n > 6) c = Color.rgb((int) (rs / n), (int) (gs / n), (int) (bs / n));
            } catch (Exception ignored) { }
        }
        tint.put(k, c);
        return c;
    }

    private static int blend(int a, int b, float t) {
        return Color.rgb(Math.round(Color.red(a) * (1 - t) + Color.red(b) * t),
                Math.round(Color.green(a) * (1 - t) + Color.green(b) * t),
                Math.round(Color.blue(a) * (1 - t) + Color.blue(b) * t));
    }

    /** Always there: the projector's own home screen, so this one can be left at any time. */
    private View systemHomeCard() {
        PackageManager pm = getPackageManager();
        List<ResolveInfo> homes = pm.queryIntentActivities(
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0);
        for (ResolveInfo r : homes) {
            if (r.activityInfo == null || getPackageName().equals(r.activityInfo.packageName)) continue;
            Drawable icon = null;
            try { icon = r.activityInfo.loadIcon(pm); } catch (Exception ignored) { }
            App a = new App("Sistem ana ekranı", new ComponentName(r.activityInfo.packageName, r.activityInfo.name), null, icon);
            return card(a, cardW, cardH, false);
        }
        return null;
    }

    private void launch(ComponentName c) {
        try {
            Intent i = new Intent(Intent.ACTION_MAIN).setComponent(c)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            startActivity(i);
        } catch (Exception e) {
            Intent i = getPackageManager().getLaunchIntentForPackage(c.getPackageName());
            if (i == null) i = getPackageManager().getLeanbackLaunchIntentForPackage(c.getPackageName());
            if (i != null) startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        }
    }

    // ── looks ───────────────────────────────────────────────────────────────

    private GradientDrawable frame(boolean focused, float radius) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(focused ? Color.argb(28, 51, 214, 255) : Color.TRANSPARENT);
        g.setCornerRadius(radius);
        float d = getResources().getDisplayMetrics().density;
        g.setStroke(Math.round(d * (focused ? 3f : 1f)), focused ? CYAN : Color.argb(50, 160, 220, 255));
        return g;
    }

    private TextView text(String s, float sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setIncludeFontPadding(false);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    /** A size in sp that is this fraction of the screen width. */
    private static float px(DisplayMetrics m, float frac) {
        return m.widthPixels * frac / m.scaledDensity;
    }

    /** Night-sky blue with a soft cyan glow and a faint HUD grid. */
    private static final class Backdrop extends View {
        private final Paint fill = new Paint(), glow = new Paint(Paint.ANTI_ALIAS_FLAG), line = new Paint();
        Backdrop(Context c) { super(c); line.setColor(Color.argb(14, 51, 214, 255)); line.setStrokeWidth(1); }
        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            fill.setShader(new LinearGradient(0, 0, 0, h, Color.rgb(7, 6, 26), Color.rgb(26, 20, 66), Shader.TileMode.CLAMP));
            glow.setShader(new RadialGradient(w * 0.78f, h * 0.05f, Math.max(w, h) * 0.6f,
                    Color.argb(70, 51, 214, 255), Color.argb(0, 51, 214, 255), Shader.TileMode.CLAMP));
        }
        @Override protected void onDraw(Canvas c) {
            int w = getWidth(), h = getHeight();
            c.drawRect(0, 0, w, h, fill);
            float step = Math.max(24, w / 32f);
            for (float x = 0; x < w; x += step) c.drawLine(x, 0, x, h, line);
            for (float y = 0; y < h; y += step) c.drawLine(0, y, w, y, line);
            c.drawRect(0, 0, w, h, glow);
        }
    }

    /** Ask Android to make this the home screen (the system shows its own chooser). */
    static void offerAsHome(Activity from) {
        setEnabled(from, true);                    // the accessibility service covers the stock home from now on
        from.startActivity(new Intent(from, HomeActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        android.widget.Toast.makeText(from, RemoteAccessibility.instance != null
                        ? "Ev tuşu artık FRIDAY ana ekranını açar."
                        : "Ev tuşu için Erişilebilirlik → FRIDAY Alıcı açık olmalı.",
                android.widget.Toast.LENGTH_LONG).show();
    }

    /** Back to the projector's own home and stop offering FRIDAY's. */
    static void stopBeingHome(Activity from) { setEnabled(from, false); }
}
