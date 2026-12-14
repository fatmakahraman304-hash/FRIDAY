package com.aether.alici;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.media.AudioManager;
import android.net.Uri;
import android.view.KeyEvent;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * What any FRIDAY Android device does with its own screen: open apps and pages, search,
 * remote/media keys, volume. The projector's Alıcı (ReceiverService) and FRIDAY on the
 * phone (FridayActivity / PhoneService) use the same code.
 */
final class DeviceOps {
    final Context ctx;

    DeviceOps(Context ctx) { this.ctx = ctx.getApplicationContext() != null ? ctx.getApplicationContext() : ctx; }

    static boolean isPhone(Context c) {
        PackageManager pm = c.getPackageManager();
        return pm.hasSystemFeature(PackageManager.FEATURE_TOUCHSCREEN)
                && !pm.hasSystemFeature(PackageManager.FEATURE_LEANBACK)
                && pm.hasSystemFeature(PackageManager.FEATURE_TELEPHONY);
    }

    String needA11y() {
        return isPhone(ctx)
                ? "Bunun için telefonda Ayarlar → Erişilebilirlik → FRIDAY Alıcı'yı bir kez açman gerekiyor (açılmıyorsa önce Ayarlar → Uygulamalar → FRIDAY Alıcı → ⋮ → Kısıtlı ayarlara izin ver)."
                : "Bunun için projeksiyonda Ayarlar → Erişilebilirlik → FRIDAY Alıcı'yı bir kez açman gerekiyor.";
    }

    String key(String k) {
        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
        switch (k) {
            case "volume_up": case "volume_down": {
                int before = am.getStreamVolume(AudioManager.STREAM_MUSIC);
                int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
                int direction = "volume_up".equals(k) ? AudioManager.ADJUST_RAISE : AudioManager.ADJUST_LOWER;
                am.adjustStreamVolume(AudioManager.STREAM_MUSIC, direction, AudioManager.FLAG_SHOW_UI);
                int after = am.getStreamVolume(AudioManager.STREAM_MUSIC);
                return after == before ? "Ses değişmedi (" + after + "/" + max + "). Ses sınırda olabilir."
                        : "Ses seviyesi: " + before + " → " + after + " / " + max;
            }
            case "mute": am.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_TOGGLE_MUTE, AudioManager.FLAG_SHOW_UI); return "Sessiz/sesli.";
            case "play_pause": return media(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, "Oynat/durdur.");
            case "play": return media(KeyEvent.KEYCODE_MEDIA_PLAY, "Oynatılıyor.");
            case "pause": case "stop": return media(KeyEvent.KEYCODE_MEDIA_PAUSE, "Durduruldu.");
            case "next": return media(KeyEvent.KEYCODE_MEDIA_NEXT, "Sonraki.");
            case "previous": return media(KeyEvent.KEYCODE_MEDIA_PREVIOUS, "Önceki.");
            case "fast_forward": return media(KeyEvent.KEYCODE_MEDIA_FAST_FORWARD, "İleri.");
            case "rewind": return media(KeyEvent.KEYCODE_MEDIA_REWIND, "Geri sarıldı.");
            default: break;
        }
        RemoteAccessibility a = RemoteAccessibility.instance;
        return a == null ? needA11y() : a.key(k);
    }

    String media(int code, String said) {
        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
        am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, code));
        am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, code));
        return said;
    }

    Context launcher() {          // starting screens from the background needs the accessibility service
        RemoteAccessibility a = RemoteAccessibility.instance;
        return a != null ? a : ctx;
    }

    /** label (lower case) → package, for every app that can be opened. */
    Map<String, String> appLabels() {
        PackageManager pm = ctx.getPackageManager();
        Map<String, String> out = new HashMap<>();
        for (String cat : new String[]{Intent.CATEGORY_LEANBACK_LAUNCHER, Intent.CATEGORY_LAUNCHER}) {
            List<ResolveInfo> list = pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(cat), 0);
            for (ResolveInfo r : list) {
                String label = String.valueOf(r.loadLabel(pm)).toLowerCase(new Locale("tr"));
                if (!out.containsKey(label)) out.put(label, r.activityInfo.packageName);
            }
        }
        return out;
    }

    String openApp(String name) {
        String n = name.toLowerCase(new Locale("tr")).trim();
        Map<String, String> known = new HashMap<>();
        boolean phone = isPhone(ctx);
        known.put("youtube", phone ? "com.google.android.youtube" : "com.google.android.youtube.tv");
        known.put("whatsapp", "com.whatsapp");
        known.put("instagram", "com.instagram.android");
        known.put("telegram", "org.telegram.messenger");
        known.put("haritalar", "com.google.android.apps.maps");
        known.put("maps", "com.google.android.apps.maps");
        known.put("gmail", "com.google.android.gm");
        known.put("kamera", "com.android.camera");
        known.put("telefon", "com.google.android.dialer");
        known.put("netflix", phone ? "com.netflix.mediaclient" : "com.netflix.ninja");
        if (!phone) known.put("ayarlar", "com.android.tv.settings");
        known.put("chrome", "com.android.chrome");
        known.put("prime", "com.amazon.amazonvideo.livingroom");
        known.put("disney", "com.disney.disneyplus");
        known.put("spotify", phone ? "com.spotify.music" : "com.spotify.tv.android");
        Map<String, String> labels = appLabels();
        String pkg = null;
        for (Map.Entry<String, String> e : labels.entrySet()) if (e.getKey().equals(n)) pkg = e.getValue();
        if (pkg == null) for (Map.Entry<String, String> e : labels.entrySet()) if (e.getKey().contains(n) || n.contains(e.getKey())) { pkg = e.getValue(); break; }
        if (pkg == null && known.containsKey(n) && labels.containsValue(known.get(n))) pkg = known.get(n);
        if (pkg == null && phone && ("ayarlar".equals(n) || "settings".equals(n))) {
            launcher().startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return "Ayarlar açıldı.";
        }
        if (pkg == null) return "'" + name + "' bu cihazda yok. Var olanlar: " + String.join(", ", new ArrayList<>(labels.keySet()));
        PackageManager pm = ctx.getPackageManager();
        Intent i = pm.getLeanbackLaunchIntentForPackage(pkg);
        if (i == null) i = pm.getLaunchIntentForPackage(pkg);
        if (i == null) return "Açılamadı.";
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        launcher().startActivity(i);
        return name + " açıldı.";
    }

    String openUrl(String url) {
        if (!url.startsWith("http://") && !url.startsWith("https://")) return "Geçerli bir adres değil.";
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        launcher().startActivity(i);
        return "Açıldı.";
    }

    /** Play Store search for an app (installs go through the store, never loose APK files). */
    String store(String q) throws Exception {
        String enc = java.net.URLEncoder.encode(q, "UTF-8");
        try {
            launcher().startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://search?q=" + enc + "&c=apps"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return "Play Store'da arandı: " + q;
        } catch (Exception e) {
            return openUrl("https://play.google.com/store/search?q=" + enc + "&c=apps");
        }
    }

    String search(String q, String where) throws Exception {
        String enc = java.net.URLEncoder.encode(q, "UTF-8");
        // Explicit Chrome target: unlike a generic VIEW intent this does not
        // silently route a Chrome search to YouTube or another browser.
        if ("chrome".equalsIgnoreCase(where)) {
            Intent chromeSearch = new Intent(Intent.ACTION_VIEW,
                    Uri.parse("https://www.google.com/search?q=" + enc));
            chromeSearch.setPackage("com.android.chrome");
            chromeSearch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try {
                launcher().startActivity(chromeSearch);
                return "Chrome'da '" + q + "' aranıyor.";
            } catch (Exception e) {
                return "Chrome'da arama açılamadı. Projeksiyonda Chrome yüklü ve etkin mi kontrol et.";
            }
        }
        if (where.contains("youtube")) {
            try {
                String yt = isPhone(ctx) ? "com.google.android.youtube" : "com.google.android.youtube.tv";
                Intent i = new Intent(Intent.ACTION_SEARCH).setPackage(yt)
                        .putExtra("query", q).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                launcher().startActivity(i);
                return "YouTube'da '" + q + "' aranıyor.";
            } catch (Exception ignored) {
                return openUrl("https://www.youtube.com/results?search_query=" + enc);
            }
        }
        return openUrl("https://www.google.com/search?q=" + enc);
    }


    ProjectorAgent.Ops agentOps() {
        return new ProjectorAgent.Ops() {
            @Override public String exec(String op, String arg, String where, boolean enter) {
                try {
                    switch (op) {
                        case "key": return key(arg);
                        case "app": return openApp(arg);
                        case "url": return openUrl(arg);
                        case "search": return search(arg, where == null || where.isEmpty() ? "youtube" : where);
                        case "store": return store(arg);
                        case "notifications": return key("notifications");
                        case "type": {
                            RemoteAccessibility a = RemoteAccessibility.instance;
                            return a == null ? needA11y() : a.type(arg, enter);
                        }
                        default: return "Bilinmeyen komut: " + op;
                    }
                } catch (Exception e) {
                    return "Olmadı: " + e.getMessage();
                }
            }
            @Override public String pointer(String action, double x, double y, double x2, double y2, String direction) {
                RemoteAccessibility a = RemoteAccessibility.instance;
                if (a == null) return needA11y();
                switch (action) {
                    case "tap": return a.tap(x, y);
                    case "long_press": return a.longPress(x, y);
                    case "swipe": return a.swipe(x, y, x2, y2, 350);
                    case "drag": return a.swipe(x, y, x2, y2, 1200);
                    case "scroll": return a.scroll(direction);
                    default: return "Bilinmeyen komut: " + action;
                }
            }
            @Override public int[] shotSize() {
                int w = RemoteAccessibility.shotW, h = RemoteAccessibility.shotH;
                return new int[]{w > 0 ? w : 1280, h > 0 ? h : 720};
            }
            @Override public String screenshotJpeg() {
                RemoteAccessibility a = RemoteAccessibility.instance;
                return a == null ? null : a.screenshotJpeg();
            }
        };
    }
}
