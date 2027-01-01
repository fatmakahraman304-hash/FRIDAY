package com.friday.alici;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.media.AudioManager;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.net.wifi.WifiNetworkSuggestion;
import android.os.Build;
import android.os.IBinder;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.KeyEvent;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;

/**
 * Listens for commands from the phone (or any FRIDAY device) in the shared
 * gist — inbox-<id>.json — and carries them out on this projector/TV:
 * open apps and pages, search, remote keys, volume, media, typing, Wi-Fi,
 * and a picture of the screen sent back to the device that asked.
 * Answers go to outbox-<id>.json; a heartbeat (device-<id>.json) tells the
 * other devices this receiver is here. Same files as core/sync_hub.py and
 * web/app.js use.
 */
public class ReceiverService extends Service {
    /** The repository's name, written here only. A renamed repository keeps its downloads (GitHub leads them on) but not its page. */
    static final String REPO = "FRIDAY";
    static final String HOST = "fatmakahraman304-hash.github.io";
    static final String WEB = "https://" + HOST + "/" + REPO + "/";
    static final String DOWNLOADS = "https://github.com/fatmakahraman304-hash/" + REPO + "/releases/download/alici/";
    static volatile String status = "kapalı";
    /** How often the box is looked into. What has not changed is answered with 304, which GitHub does not count; web pages have no quicker way
     *  here while the computer is off, for ntfy.sh takes nothing from them. */
    private static final long LOOK_MS = 6000;
    private volatile boolean running;
    private DeviceOps ops;
    private LanRemote lanRemote;
    private RelayRemote relayRemote;
    static volatile String lanAddress = "";
    private final Set<String> done = new LinkedHashSet<>();
    /** Finished projector-agent runs waiting to be told to the phone: {reply_to, text}. */
    private final java.util.concurrent.ConcurrentLinkedQueue<String[]> results = new java.util.concurrent.ConcurrentLinkedQueue<>();

    static void start(Context ctx) {
        // On a phone the Alıcı is needed only when linked as a remote-controlled device.
        if (DeviceOps.isPhone(ctx) && ReceiverTokenStore.getToken(ctx).isEmpty()) return;
        Intent i = new Intent(ctx, ReceiverService.class);
        if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i); else ctx.startService(i);
    }

    static SharedPreferences prefs(Context ctx) { return ctx.getSharedPreferences("alici", MODE_PRIVATE); }

    static String deviceId(Context ctx) {
        SharedPreferences p = prefs(ctx);
        String id = p.getString("id", "");
        if (id.isEmpty()) {
            id = "rx" + Long.toString(System.currentTimeMillis(), 36);
            p.edit().putString("id", id).apply();
        }
        return id;
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        CrashGuard.install(this);
        if (ops == null) ops = new DeviceOps(this);
        SelfHeal.ensure(this);
        // A failure here runs on the main thread and would kill the process, which makes
        // Android switch the accessibility permission off again; so it is contained.
        if (Build.VERSION.SDK_INT >= 26) try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel("alici", "FRIDAY Alıcı", NotificationManager.IMPORTANCE_MIN));
            Notification n = new Notification.Builder(this, "alici").setContentTitle("FRIDAY Alıcı dinliyor")
                    .setSmallIcon(android.R.drawable.ic_menu_view).build();
            startForeground(1, n);
        } catch (Exception e) {
            prefs(this).edit().putString(CrashGuard.KEY, "Ön plan bildirimi: " + e.getClass().getSimpleName()).apply();
        }
        if (!running && DeviceOps.isPhone(this)) {
            carry();
            return START_STICKY;
        }
        if (!running) {
            try {
                lanRemote = new LanRemote(this, (op, arg) -> {
                    try { return run(new JSONObject().put("op", op).put("arg", arg), new HashMap<>(), new HashMap<>()); }
                    catch (Exception e) { return "Komut hatası: " + e.getMessage(); }
                });
                lanRemote.start(); lanAddress = lanRemote.address();
            } catch (Exception e) { lanAddress = "Yerel bağlantı hatası: " + e.getMessage(); }
            // The encrypted relay is independent of GitHub and local HTTP.
            // It uses the existing saved LAN pairing key; no new QR scan.
            relayRemote = new RelayRemote(this, command ->
                    run(command, new HashMap<>(), new HashMap<>()));
            relayRemote.start();
            running = true;
            new Thread(this::loop, "alici").start();
            // The Gist loop backs off for minutes on network errors; the accessibility
            // switch is watched separately so a ROM that turns it off gets it back within seconds.
            // Real-time presence (same private ntfy topic as the laptop and the phone): the
            // device list shows the projector as on even when GitHub is slow or rate-limited.
            new Thread(() -> {
                while (running) {
                    try { presenceBeat(false); } catch (Exception ignored) { }
                    try { Thread.sleep(60000); } catch (InterruptedException e) { return; }
                }
            }, "alici-presence").start();
            new Thread(() -> {
                while (running) {
                    SelfHeal.ensure(this);
                    try { Thread.sleep(2000); } catch (InterruptedException e) { return; }
                }
            }, "alici-a11y").start();
        }
        return START_STICKY;
    }

    private android.os.PowerManager.WakeLock awake;
    private WifiManager.WifiLock wifiAwake;

    /** An old phone taken along to another house: it stands on that house's Wi-Fi and drives the devices there for the owner's own phone.
     *  Nothing of the phone itself can be reached: no keys, no screen, no apps, no local page on somebody else's network. */
    private void carry() {
        running = true;
        try {
            awake = getSystemService(android.os.PowerManager.class).newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "friday:arac");
            awake.acquire();
            wifiAwake = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "friday:arac");
            wifiAwake.acquire();
        } catch (Exception e) { android.util.Log.w("FRIDAY", "wake lock", e); }
        new Thread(this::loop, "alici").start();
    }

    @Override public void onDestroy() {
        running = false;
        if (awake != null && awake.isHeld()) awake.release();
        if (wifiAwake != null && wifiAwake.isHeld()) wifiAwake.release();
        if (lanRemote != null) lanRemote.stop();
        if (relayRemote != null) relayRemote.stop();
        lanAddress = ""; status = "kapalı"; super.onDestroy();
    }

    private static String now() {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return f.format(new Date());
    }

    private void loop() {
        SharedPreferences p = prefs(this);
        String token = ReceiverTokenStore.getToken(this);
        String gistId = p.getString("gist", "");
        Gist gist = null;                      // made below, once the memory key could be read
        String me = deviceId(this);
        long lastBeat = 0;
        long delayMs = LOOK_MS;
        String phase = "okuma";
        while (running) {
            SelfHeal.ensure(this);
            String currentToken = ReceiverTokenStore.getToken(this);
            String currentGist = p.getString("gist", "");
            if (currentToken.isEmpty() || currentGist.isEmpty()) {
                // not linked to the phone yet: nothing to read, and no scary "GitHub 404"
                status = "telefonla bağlanmayı bekliyor (2. adım)";
                SystemClock.sleep(5000);
                continue;
            }
            if (gist == null || !currentToken.equals(token) || !currentGist.equals(gistId)) {
                try {
                    gist = new Gist(currentToken, currentGist, ReceiverTokenStore.getMemoryKey(this));
                } catch (Exception e) {
                    status = "ortak hafıza anahtarı okunamadı; kurulum bağlantısını yeniden aç";
                    SystemClock.sleep(15000);
                    continue;
                }
                token = currentToken;
                gistId = currentGist;
            }
            try {
                phase = "okuma";
                if (done.isEmpty()) {
                    for (String d : prefs(this).getString("done_ids", "").split("\n")) if (!d.isEmpty()) done.add(d);
                }
                Map<String, String> files = gist.files();
                Map<String, String> writes = new HashMap<>();
                // Commands: each in its own cmd-<me>-<id>.json (deleted by name once handled) plus the old inbox
                // file, which is read but never rewritten — another device may have added to it meanwhile.
                JSONArray inbox = new JSONArray(orEmpty(files.get("inbox-" + me + ".json"), "[]"));
                java.util.List<String> cmdNames = new java.util.ArrayList<>();
                for (String name : files.keySet()) {
                    if (!name.startsWith("cmd-" + me + "-")) continue;
                    try { inbox.put(new JSONObject(files.get(name))); cmdNames.add(name); } catch (Exception ignored) { /* broken file kept */ }
                }
                JSONArray outbox = new JSONArray(orEmpty(files.get("outbox-" + me + ".json"), "[]"));
                boolean answered = false;
                for (int i = 0; i < inbox.length(); i++) {
                    JSONObject c = inbox.optJSONObject(i);
                    if (c == null) continue;
                    String id = c.optString("id");
                    if (id.isEmpty() || done.contains(id)) continue;
                    done.add(id);
                    if (done.size() > 300) done.remove(done.iterator().next());
                    // Kept across restarts: the old inbox is no longer emptied, so an id already run must stay known.
                    prefs(this).edit().putString("done_ids", android.text.TextUtils.join("\n", done)).apply();
                    String reply = run(c, files, writes);
                    outbox.put(new JSONObject().put("id", id).put("ts", now()).put("reply", reply));
                    answered = true;
                }
                for (String name : cmdNames) writes.put(name, null);
                // A projector job that ran here has finished: tell the phone that asked.
                for (String[] r; (r = results.poll()) != null; ) {
                    if (r[0] == null || r[0].isEmpty()) continue;
                    String cid = me + "-a" + Long.toString(System.currentTimeMillis(), 36);
                    JSONObject msg = new JSONObject().put("id", cid)
                            .put("kind", "say").put("text", (DeviceOps.isPhone(this) ? "" : "Projeksiyon: ") + r[1])
                            .put("from", prefs(this).getString("name", "Projeksiyon")).put("ts", now());
                    writes.put("cmd-" + r[0] + "-" + cid + ".json", msg.toString());   // its own file: never overwritten
                }
                if (answered) {
                    JSONArray keep = new JSONArray();
                    for (int i = Math.max(0, outbox.length() - 30); i < outbox.length(); i++) keep.put(outbox.get(i));
                    writes.put("outbox-" + me + ".json", keep.toString());
                }
                if (SystemClock.elapsedRealtime() - lastBeat > 60000) {
                    writes.put("device-" + me + ".json", beat(me).toString());
                }
                if (!writes.isEmpty()) {
                    phase = "yazma";
                    gist.write(writes);
                }
                if (writes.containsKey("device-" + me + ".json")) lastBeat = SystemClock.elapsedRealtime();
                status = "bağlı · cihaz kimliği: " + me;
                delayMs = LOOK_MS;
            } catch (Exception e) {
                status = phase + " hatası: " + e.getMessage();
                // Back off on API errors; do not hammer GitHub with retries.
                String error = e.getMessage() == null ? "" : e.getMessage();
                long untilReset = Gist.resetAt - System.currentTimeMillis();
                if (untilReset > 0) delayMs = Math.min(3600000L, untilReset + 5000L);   // back exactly when it resets
                else delayMs = error.contains("GitHub 403") || error.contains("GitHub 429")
                        ? 300000 : Math.min(60000, delayMs * 2);
            }
            SystemClock.sleep(delayMs);
        }
    }

    /** What this projector can do through the Alıcı (shown in "sistemi denetle" and Cihazlar). */
    private JSONArray caps() {
        JSONArray c = new JSONArray().put("screen").put("speaker").put("relay").put("store").put("home").put("devices");
        if (RemoteAccessibility.instance != null) c.put("keys").put("touch_agent");
        return c;
    }

    private void presenceBeat(boolean bye) throws Exception {
        SharedPreferences p = prefs(this);
        String tok = ReceiverTokenStore.getToken(this), gist = p.getString("gist", "");
        if (tok.isEmpty() || gist.isEmpty()) return;
        java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
        byte[] h = md.digest(("friday-presence:" + gist + ":" + tok).getBytes(java.nio.charset.StandardCharsets.UTF_8));
        StringBuilder hex = new StringBuilder();
        for (byte x : h) hex.append(String.format("%02x", x));
        String topic = "friday-p-" + hex.substring(0, 40);
        JSONObject m = new JSONObject().put("v", 1).put("id", deviceId(this))
                .put("name", p.getString("name", "Projeksiyon") + " (alıcı)").put("kind", "receiver")
                .put("seen", now()).put("active", false).put("claim", "").put("bye", bye);
        java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL("https://ntfy.sh/" + topic).openConnection();
        try {
            byte[] body = m.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
            c.setRequestMethod("POST"); c.setDoOutput(true);
            c.setConnectTimeout(10000); c.setReadTimeout(10000);
            c.setRequestProperty("Content-Type", "text/plain");
            c.setFixedLengthStreamingMode(body.length);
            try (java.io.OutputStream o = c.getOutputStream()) { o.write(body); }
            c.getResponseCode();
        } finally { c.disconnect(); }
    }

    private static String orEmpty(String s, String d) { return s == null || s.trim().isEmpty() ? d : s; }

    private JSONObject beat(String me) throws Exception {
        if (DeviceOps.isPhone(this)) return new JSONObject().put("id", me).put("name", "Taşınan telefon").put("kind", "receiver").put("carried", true)
                .put("seen", now()).put("commands", true).put("active", false).put("model", Build.MANUFACTURER + " " + Build.MODEL).put("android", Build.VERSION.RELEASE)
                .put("caps", new JSONArray().put("devices")).put("home", home().list(false));
        String name = prefs(this).getString("name", "Projeksiyon");
        JSONArray apps = new JSONArray();
        for (String a : appLabels().keySet()) apps.put(a);
        return new JSONObject().put("id", me).put("name", name + " (alıcı)").put("kind", "receiver")
                .put("controls", name).put("seen", now()).put("commands", true).put("active", false)
                .put("model", Build.MANUFACTURER + " " + Build.MODEL).put("android", Build.VERSION.RELEASE)
                .put("a11y", RemoteAccessibility.instance != null).put("apps", apps)
                .put("caps", caps())
                .put("home", home().list(!ReceiverTokenStore.getMemoryKey(this).isEmpty()))
                // The phone's home-screen app picks this up by itself (Safari and the home-screen
                // app keep separate storage on iOS, so a QR scan alone cannot reach it).
                .put("lan", lanAddress != null && lanAddress.startsWith("http") ? lanAddress : "");
    }

    // ── what the receiver can do ───────────────────────────────────────────
    private String run(JSONObject c, Map<String, String> files, Map<String, String> writes) {
        String op = c.optString("op", c.optString("kind")), arg = c.optString("arg", c.optString("text", ""));
        if (DeviceOps.isPhone(this) && !"home".equals(op)) return "Taşınan telefon yalnız bulunduğu evin televizyon, projeksiyon ve modemini yönetir.";
        try {
            switch (op) {
                case "key": return key(arg);
                case "app": return openApp(arg);
                case "url": return openUrl(arg);
                case "search": return search(arg, c.optString("where", "youtube"));
                case "type": {
                    RemoteAccessibility a = RemoteAccessibility.instance;
                    return a == null ? needA11y() : a.type(arg, c.optBoolean("enter", true));
                }
                case "look": return look(c, files, writes);
                case "wifi": return wifi(arg, c.optString("password", ""));
                case "friday": return openUrl(WEB);
                case "apps": return "Uygulamalar: " + String.join(", ", appLabels().keySet());
                case "do": ProjectorAgent.preferModel(c.optString("model")); return startAgent(arg, c.optString("key"), c.optString("reply_to"));
                case "stop": {
                    ProjectorAgent ag = ProjectorAgent.current;
                    if (ag == null) return "Projeksiyonda süren bir iş yok.";
                    ag.stop();
                    return "Durduruyorum.";
                }
                case "home": return homeOrder(arg, c.optString("reply_to"));
                default: return "Bilinmeyen komut: " + op;
            }
        } catch (Exception e) {
            return "Olmadı: " + e.getMessage();
        }
    }

    /** "projeksiyonda Netflix'te X'i aç": FRIDAY does it HERE, looking at this screen —
     *  no laptop. The Gemini key arrives with the command and is not stored. */
    private String startAgent(String goal, String key, String replyTo) {
        if (goal.trim().isEmpty()) return "Ne yapayım?";
        if (RemoteAccessibility.instance == null) return needA11y();
        if (Build.VERSION.SDK_INT < 30) return "Kendi başıma çalışmak için Android 11 gerekiyor (ekran görüntüsü).";
        if (ProjectorAgent.current != null) return "Projeksiyonda zaten bir iş yapıyorum; önce 'dur' de.";
        ProjectorAgent.Ops ops = this.ops.agentOps();
        ProjectorAgent agent = new ProjectorAgent(goal.trim(), key, ops, text -> {
            // Straight to the phone over the HTTPS relay (seconds), and the Gist as the fallback.
            RelayRemote relay = relayRemote;
            if (relay == null || !relay.notifyPhone(text)) results.add(new String[]{replyTo, text});
        });
        new Thread(agent, "friday-projector-agent").start();
        return "Projeksiyonda başladım: ekrana bakıp kumandayı kendim kullanıyorum. Bitince telefona haber vereceğim.";
    }

    /** The televisions, the other projectors and the modem of the house (HomeDevices.java). */
    private HomeDevices home;

    private synchronized HomeDevices home() {
        if (home == null) home = new HomeDevices(new HomeDevices.Store() {
            @Override public String load() { return ReceiverTokenStore.getHome(ReceiverService.this); }
            @Override public void save(String text) throws Exception { ReceiverTokenStore.saveHome(ReceiverService.this, text); }
        }, new HomeDevices.Net() {
            @Override public String gateway() { return address(true); }
            @Override public String own() { return address(false); }
        });
        return home;
    }

    /** This projector's own IPv4 address, or the modem's. */
    private String address(boolean gateway) {
        android.net.ConnectivityManager cm = getSystemService(android.net.ConnectivityManager.class);
        android.net.LinkProperties lp = cm == null || cm.getActiveNetwork() == null ? null : cm.getLinkProperties(cm.getActiveNetwork());
        if (lp == null) return "";
        if (gateway) {
            for (android.net.RouteInfo r : lp.getRoutes()) if (r.isDefaultRoute() && r.getGateway() instanceof java.net.Inet4Address) return r.getGateway().getHostAddress();
        } else for (android.net.LinkAddress a : lp.getLinkAddresses()) if (a.getAddress() instanceof java.net.Inet4Address) return a.getAddress().getHostAddress();
        return "";
    }

    private void tellPhone(String replyTo, String text) {
        RelayRemote relay = relayRemote;
        if (relay == null || !relay.notifyPhone(text)) results.add(new String[]{replyTo, text});
    }

    /** Most orders take a second and are answered at once; one that waits for the owner (a question on the television) or for a device
     *  to wake up goes on by itself, and its end is told to the phone. */
    private String homeOrder(String order, String replyTo) throws Exception {
        final Object lock = new Object();
        final String[] said = {null};
        final boolean[] late = {false};
        new Thread(() -> {
            String text = home().run(order, step -> tellPhone(replyTo, step));
            boolean tell;
            synchronized (lock) { said[0] = text; tell = late[0]; lock.notifyAll(); }
            if (tell) tellPhone(replyTo, text);
        }, "friday-home").start();
        long until = SystemClock.elapsedRealtime() + 9000;
        synchronized (lock) {
            for (long left; said[0] == null && (left = until - SystemClock.elapsedRealtime()) > 0; ) lock.wait(left);
            if (said[0] != null) return said[0];
            late[0] = true;
        }
        return "SÜRÜYOR — daha bitmedi; sonucu ayrıca haber vereceğim.";
    }

    private String needA11y() { return ops.needA11y(); }
    private String key(String k) { return ops.key(k); }
    private Context launcher() { return ops.launcher(); }
    private Map<String, String> appLabels() { return ops.appLabels(); }
    private String openApp(String name) { return ops.openApp(name); }
    private String openUrl(String url) { return ops.openUrl(url); }
    private String store(String q) throws Exception { return ops.store(q); }
    private String search(String q, String where) throws Exception { return ops.search(q, where); }

    private String look(JSONObject c, Map<String, String> files, Map<String, String> writes) throws Exception {
        RemoteAccessibility a = RemoteAccessibility.instance;
        if (a == null) return needA11y();
        String jpg = a.screenshotJpeg();
        if (jpg == null) return "Ekran görüntüsü alınamadı (Android 11 ve üstü gerekir).";
        String to = c.optString("reply_to");
        if (to.isEmpty()) return "Görüntü alındı ama kime gönderileceği bilinmiyor.";
        String name = "inbox-" + to + ".json";
        JSONArray box = new JSONArray(orEmpty(writes.containsKey(name) ? writes.get(name) : files.get(name), "[]"));
        box.put(new JSONObject().put("id", deviceId(this) + "-s" + Long.toString(System.currentTimeMillis(), 36))
                .put("kind", "image").put("data", jpg).put("mime", "image/jpeg").put("see", true)
                .put("question", c.optString("question")).put("from", prefs(this).getString("name", "Projeksiyon"))
                .put("title", prefs(this).getString("name", "Projeksiyon") + " ekranı").put("ts", now()));
        writes.put(name, box.toString());
        return "Ekran görüntüsü gönderildi.";
    }

    private String wifi(String ssid, String pass) {
        if (ssid.isEmpty()) return "Ağ adı lazım.";
        if (Build.VERSION.SDK_INT >= 29) {
            WifiNetworkSuggestion.Builder b = new WifiNetworkSuggestion.Builder().setSsid(ssid);
            if (!pass.isEmpty()) b.setWpa2Passphrase(pass);
            List<WifiNetworkSuggestion> list = new ArrayList<>();
            list.add(b.build());
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE);
            int r = wm.addNetworkSuggestions(list);
            Intent i = new Intent(Settings.ACTION_WIFI_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try { launcher().startActivity(i); } catch (Exception ignored) { }
            return r == WifiManager.STATUS_NETWORK_SUGGESTIONS_SUCCESS
                    ? "'" + ssid + "' ağı eklendi; Android bağlanmak için ekranda onay isteyebilir."
                    : "Ağ eklenemedi (kod " + r + ").";
        }
        return "Bu Android sürümünde uygulama Wi-Fi'ye bağlanamıyor; Wi-Fi ayarlarını açtım.";
    }
}
