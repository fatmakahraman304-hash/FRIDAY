package com.friday.alici;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/**
 * The televisions, projectors and the modem of the house, driven from this projector: with the computer off, this is the
 * part of FRIDAY that stands on the home network. The phone's orders come over the encrypted bridge (RelayRemote) or the
 * shared memory. The same devices and the same records as core/home_devices.py on the computer, which shares its own here.
 *
 * Plain Java on purpose (sockets, org.json): tests/test_home_devices_alici.py runs it against stand-in televisions.
 * Only private addresses are spoken to. A device's own certificate proves nothing the first time; it is remembered, and
 * another one in its place is refused.
 */
final class HomeDevices {
    interface Store { String load(); void save(String text) throws Exception; }
    interface Tell { void say(String text); }
    interface Net { String gateway(); String own(); }

    static final class Trouble extends Exception {
        Trouble(String said) { super(said); }
    }

    static final Map<String, Integer> PORTS = new HashMap<>();
    static {
        PORTS.put("samsung", 8001); PORTS.put("samsung_tls", 8002); PORTS.put("lg_tls", 3001); PORTS.put("lg", 3000); PORTS.put("roku", 8060);
        PORTS.put("pjlink", 4352); PORTS.put("sony", 80); PORTS.put("androidtv", 6466); PORTS.put("ssdp", 1900);
    }
    /** Only for the tests, whose stand-ins live on this computer itself. */
    static boolean anyAddress;
    static int pairSeconds = 60;

    private static final int LIMIT = 512 * 1024;
    private static final String[] ORDER = {"modem", "samsung", "lg", "roku", "pjlink", "sony", "android", "dlna"};
    private static final Map<String, String> KINDS = map("samsung", "Samsung televizyon", "lg", "LG televizyon", "sony", "Sony televizyon", "roku", "Roku",
            "pjlink", "projeksiyon (PJLink)", "android", "Android TV", "dlna", "televizyon (DLNA)", "modem", "modem");

    private final Store store;
    private final Net net;
    private final Map<String, String> waiting = new LinkedHashMap<>();       // {address: name} of those one step is missing for

    HomeDevices(Store store, Net net) { this.store = store; this.net = net; }

    static Map<String, String> map(String... pairs) {
        Map<String, String> m = new LinkedHashMap<>();
        for (int i = 0; i + 1 < pairs.length; i += 2) m.put(pairs[i], pairs[i + 1]);
        return m;
    }

    // ── what is known ──────────────────────────────────────────────────────

    private synchronized JSONObject devices() {
        try {
            String text = store.load();
            return new JSONObject(text == null || text.isEmpty() ? "{}" : text);
        } catch (Exception e) { return new JSONObject(); }
    }

    private synchronized void keep(String name, JSONObject rec) throws Exception {
        JSONObject all = devices();
        if (rec == null) all.remove(name);
        else {
            JSONObject clean = new JSONObject();
            for (Iterator<String> it = rec.keys(); it.hasNext(); ) { String k = it.next(); if (!k.startsWith("_")) clean.put(k, rec.get(k)); }
            all.put(name, clean);
        }
        store.save(all.toString());
    }

    /** For the device list the phone and the computer read. A device's own key only where that list is sealed: then the computer need not ask the television again. */
    JSONArray list(boolean sealed) {
        JSONArray out = new JSONArray();
        JSONObject all = devices();
        for (String name : names(all)) {
            JSONObject r = all.optJSONObject(name);
            try {
                out.put(new JSONObject().put("name", name).put("kind", r.optString("kind")).put("ip", r.optString("ip")).put("type", r.optString("type", "tv")).put("model", r.optString("model")).put("mac", r.optString("mac")).put("tls", r.optBoolean("tls", true)).put("token", sealed ? r.optString("token") : ""));
            } catch (Exception ignored) { /* a name that cannot be written */ }
        }
        return out;
    }

    private static List<String> names(JSONObject all) {
        List<String> out = new ArrayList<>();
        for (Iterator<String> it = all.keys(); it.hasNext(); ) { String n = it.next(); if (all.optJSONObject(n) != null && KINDS.containsKey(all.optJSONObject(n).optString("kind"))) out.add(n); }
        Collections.sort(out);
        return out;
    }

    // ── an order ───────────────────────────────────────────────────────────

    /** {"action", "device", "ip", "value", "key", "times", "code"} → a sentence. Never throws. */
    String run(String order, Tell tell) {
        try {
            JSONObject p = new JSONObject(order);
            String act = p.optString("action"), said = p.optString("device").trim(), value = p.optString("value").trim();
            JSONObject all = devices();
            switch (act) {
                case "share": return share(p.optJSONObject("devices"));
                case "add": return add(p, said, tell);
                case "scan": return scan(all);
                case "list": {
                    if (names(all).isEmpty()) return none();
                    List<String> rows = new ArrayList<>();
                    for (String n : names(all)) rows.add(n + " (" + orElse(all.getJSONObject(n).optString("model"), KINDS.get(all.getJSONObject(n).optString("kind"))) + ", " + all.getJSONObject(n).optString("ip") + ")");
                    return "Kurulu cihazlar: " + join(rows, "; ") + ".";
                }
                case "forget": {
                    String name = which(said, all, false);
                    keep(name, null);
                    return name + " silindi; yeniden kurmak için IP adresini söylemen yeter.";
                }
                case "clients": {
                    which(said, all, true);
                    List<String> ips = sweep();
                    return ips.isEmpty() ? "Ağda cevap veren cihaz bulamadım." : "Ağda " + ips.size() + " cihaz cevap verdi: " + join(ips, ", ") + ".";
                }
                default:
            }
            String name = which(said, all, "page".equals(act));
            Way way = way(name, all.getJSONObject(name));
            try {
                try { return order(way, act, value, p); }
                catch (IOException gone) {
                    if (!again(way)) throw new Trouble(name + " (" + way.ip + ") cevap vermiyor; kapalı ya da ağdan düşmüş. Ev ağının tamamına baktım, başka adreste de yok.");
                    return order(way, act, value, p);
                }
            } catch (Trouble e) {
                JSONArray likely = way.rec.optJSONArray("likely");
                return e.getMessage() + (likely != null && likely.length() > 0 ? " Bu modelde sık görülen: " + clean(likely.optString(0), 120) : "");
            } finally {
                if (way.rec.optBoolean("_changed")) keep(name, way.rec);
            }
        } catch (Trouble e) {
            return e.getMessage();
        } catch (IOException e) {
            return "Cihaz cevabı yarım bıraktı; yeniden dene.";
        } catch (Exception e) {
            return "Cihaz kontrolü başarısız: " + e.getMessage();
        }
    }

    private static String order(Way w, String act, String value, JSONObject p) throws Exception {
        int n = number(value);
        switch (act) {
            case "status": return w.status();
            case "on": return w.on();
            case "off": return w.off();
            case "volume":
                if (n < 0 || n > 100) throw new Trouble("Ses kaç olsun? 0-100.");
                return w.volumeTo(n);
            case "volume_up": case "volume_down": return w.stepVolume("volume_up".equals(act), Math.max(1, Math.min(50, n < 1 ? 5 : n)));
            case "mute": case "unmute": return w.mute("mute".equals(act));
            case "play": case "pause": case "stop": return w.media(act);
            case "key": {
                String key = fold(orElse(p.optString("key"), value)).replace(' ', '_');
                key = orElse(map("enter", "ok", "play_pause", "play", "geri", "back", "ana_ekran", "home", "tamam", "ok", "yukari", "up", "asagi", "down", "sol", "left", "sag", "right", "kaynak", "source").get(key), key);
                if (key.isEmpty()) throw new Trouble("Hangi tuş?");
                if ("power".equals(key)) return w.alive() ? w.off() : w.on();
                return w.press(key, Math.max(1, Math.min(30, p.optInt("times", 1))));
            }
            case "app": if (value.isEmpty()) throw new Trouble("Hangi uygulama?"); return w.app(value);
            case "input": if (value.isEmpty()) throw new Trouble("Hangi giriş? Örneğin HDMI 1."); return w.input(value);
            case "youtube": {
                Matcher m = Pattern.compile("(?:[?&]v=|youtu\\.be/|/shorts/|/embed/|^)([A-Za-z0-9_-]{11})(?:$|[?&#])").matcher(value);
                if (!m.find()) throw new Trouble("Videonun YouTube bağlantısı gerekli.");
                return w.youtube(m.group(1));
            }
            case "page": return w.name + " yönetim sayfası: http://" + w.ip + "/";
            default: throw new Trouble("Bilinmeyen işlem: " + act);
        }
    }

    private static String none() {
        return "Kurulu cihaz yok. Televizyonun, projeksiyonun ya da modemin IP adresini söyle; gerisini ben kurarım.";
    }

    private static String which(String said, JSONObject all, boolean modem) throws Trouble {
        List<String> known = names(all), hit = new ArrayList<>();
        if (known.isEmpty()) throw new Trouble(none());
        String want = fold(said).replaceAll("televizyon\\w*", "tv");
        if (want.isEmpty()) {
            for (String n : known) if ("modem".equals(all.optJSONObject(n).optString("kind")) == modem) hit.add(n);
            if (hit.isEmpty()) throw new Trouble(modem ? "Kurulu modem yok." : "Kurulu televizyon ya da projeksiyon yok.");
        } else {
            for (String n : known) if (fold(n).replaceAll("televizyon\\w*", "tv").equals(want)) hit.add(n);
            if (hit.isEmpty() && want.matches("(modem|router|internet|projeksiyon|projektor|tv)\\w*")) {
                String type = want.matches("(modem|router|internet).*") ? "modem" : want.startsWith("proje") ? "projector" : "tv";
                for (String n : known) {
                    JSONObject r = all.optJSONObject(n);
                    if (type.equals("modem".equals(r.optString("kind")) ? "modem" : r.optString("type", "tv"))) hit.add(n);
                }
            } else if (hit.isEmpty()) {
                for (String n : known) {
                    boolean every = true;
                    String[] words = fold(n).replaceAll("televizyon\\w*", "tv").split(" ");
                    for (String w : want.split(" ")) {
                        boolean one = false;
                        for (String x : words) if (x.equals(w) || x.length() > 1 && w.startsWith(x) || w.length() > 2 && x.startsWith(w)) one = true;
                        every &= one;
                    }
                    if (every) hit.add(n);
                }
            }
            if (hit.isEmpty()) throw new Trouble("“" + clean(said, 40) + "” adında bir cihaz yok. Kurulu olanlar: " + join(known, ", ") + ".");
        }
        if (hit.size() > 1) throw new Trouble("Hangisi: " + join(hit, ", ") + "?");
        return hit.get(0);
    }

    /** From the computer: devices it set up or forgot. What this projector already holds a key for keeps it. */
    private String share(JSONObject theirs) throws Exception {
        int n = 0;
        for (Iterator<String> it = theirs == null ? Collections.<String>emptyIterator() : theirs.keys(); it.hasNext(); ) {
            String name = it.next();
            JSONObject r = theirs.optJSONObject(name);
            if (r == null) { keep(name, null); n++; continue; }
            if (!KINDS.containsKey(r.optString("kind")) || "android".equals(r.optString("kind"))) continue;
            guard(r.optString("ip"));
            JSONObject mine = devices().optJSONObject(name);
            if (mine != null && mine.optString("kind").equals(r.optString("kind"))) {
                if (r.optString("token").isEmpty() && !mine.optString("token").isEmpty()) r.put("token", mine.optString("token"));
                if (mine.has("cert")) r.put("cert", mine.optString("cert"));
            }
            keep(clean(name, 40), r);
            n++;
        }
        return n + " cihaz bilgisi alındı.";
    }

    // ── from an address to a device ────────────────────────────────────────

    private String add(JSONObject p, String said, Tell tell) throws Exception {
        Set<String> ips = new LinkedHashSet<>();
        Matcher m = Pattern.compile("(?<![\\d.])\\d{1,3}(?:\\.\\d{1,3}){3}(?!\\.?\\d)").matcher(p.optString("ip") + " " + said);
        while (m.find()) ips.add(m.group());
        String code = p.optString("code").trim(), name = ips.size() > 0 && said.matches(".*\\d+\\.\\d+\\.\\d+\\.\\d+.*") ? "" : clean(said, 40);
        if (ips.isEmpty() && !code.isEmpty() && waiting.size() == 1) ips.addAll(waiting.keySet());
        if (ips.isEmpty()) throw new Trouble("Cihazın IP adresini söyle.");
        List<String> out = new ArrayList<>();
        for (String ip : ips) {
            try { out.add(install(ip, ips.size() == 1 ? name : "", code, tell)); }
            catch (Trouble e) { out.add("KURULAMADI — " + e.getMessage()); }
            catch (IOException e) { out.add("KURULAMADI — " + ip + " cevabı yarım bıraktı."); }
        }
        return join(out, " ");
    }

    private String install(String ip, String name, String code, Tell tell) throws Exception {
        guard(ip);
        if (ip.equals(net.own())) return "HAZIR — " + ip + " benim üzerinde çalıştığım cihazın kendisi; zaten bağlı.";
        if (name.isEmpty() && waiting.containsKey(ip)) name = waiting.get(ip);
        Map<String, JSONObject> ways = candidates(ip);
        if (ways.isEmpty()) { Thread.sleep(1500); ways = candidates(ip); }
        if (ways.isEmpty()) {
            List<String> open = new ArrayList<>();
            for (int port : new int[]{80, 443, 554, 1925, 1926, 7000, 8008, 8009, 8080, 8443, 9100, 55000}) if (open(ip, port, 500)) open.add(String.valueOf(port));
            if (open.isEmpty()) throw new Trouble(ip + " cevap vermiyor. Cihaz kapalı ya da başka bir ağda; açılınca adresini yeniden söylemen yeter.");
            return "TANINMADI — " + ip + " ağda ama bildiğim hiçbir yolla komut almıyor (açık kapıları: " + join(open, ", ") + ").";
        }
        JSONObject all = devices();
        String known = "";
        for (String n : names(all)) if (ip.equals(all.getJSONObject(n).optString("ip"))) known = n;
        String needs = "", why = "";
        for (Map.Entry<String, JSONObject> e : ways.entrySet()) {
            String kind = e.getKey();
            String base = orElse(name, orElse(known, "modem".equals(kind) ? "Modem" : "pjlink".equals(kind) ? "Projeksiyon" : "Televizyon")), last = base;
            for (int i = 2; all.has(last) && !ip.equals(all.getJSONObject(last).optString("ip")); i++) last = base + " " + i;
            JSONObject rec = e.getValue(), old = known.isEmpty() ? null : all.getJSONObject(known);
            if (old != null && kind.equals(old.optString("kind")) && old.has("token")) rec.put("token", old.get("token"));
            if (rec.optString("mac").isEmpty() && old != null) rec.put("mac", old.optString("mac"));
            rec.put("kind", kind).put("ip", ip).put("type", "pjlink".equals(kind) || fold(last).contains("proje") ? "projector" : "tv");
            try {
                Way w = way(last, rec);
                String missing = w.setup(code, tell);
                if (!missing.isEmpty()) { needs = orElse(needs, last + " (" + orElse(rec.optString("model"), KINDS.get(kind)) + "): " + missing); continue; }
                if (!known.isEmpty() && !known.equals(last)) keep(known, null);
                keep(last, rec);
                waiting.remove(ip);
                String more = orElse(needs, why);
                return "HAZIR — " + last + ": " + orElse(rec.optString("model"), KINDS.get(kind)) + " kuruldu ve cevap veriyor." + (more.isEmpty() ? "" : " (Tam kumandası için bir şey eksik: " + more + ")");
            } catch (Trouble t) { why = orElse(why, t.getMessage()); }
            catch (IOException t) { why = orElse(why, ip + " cevabı yarım bıraktı."); }
        }
        if (!needs.isEmpty()) { waiting.put(ip, name); return "EKSİK — " + needs; }
        throw new Trouble(why);
    }

    private Map<String, JSONObject> candidates(String ip) {
        List<Callable<JSONObject>> jobs = new ArrayList<>();
        for (String kind : ORDER) jobs.add(() -> {
            try { return way("", new JSONObject().put("kind", kind).put("ip", ip)).probe(); }
            catch (Exception e) { return null; }
        });
        Map<String, JSONObject> out = new LinkedHashMap<>();
        List<JSONObject> got = together(jobs, 8);
        for (int i = 0; i < ORDER.length; i++) if (got.get(i) != null) out.put(ORDER[i], got.get(i));
        return out;
    }

    private String scan(JSONObject all) throws Exception {
        List<String> rows = new ArrayList<>();
        for (String ip : sweep()) {
            if (ip.equals(net.own())) continue;
            Map<String, JSONObject> ways = candidates(ip);
            if (ways.isEmpty()) continue;
            String kind = ways.keySet().iterator().next(), model = ways.get(kind).optString("model"), mine = "";
            for (String n : names(all)) if (ip.equals(all.getJSONObject(n).optString("ip"))) mine = " — kurulu: " + n;
            rows.add(ip + " " + KINDS.get(kind) + (model.isEmpty() ? "" : " (" + model + ")") + mine);
        }
        return rows.isEmpty() ? "Ağda yönetebileceğim bir televizyon, projeksiyon ya da modem bulamadım. Cihazlar açık olmalı."
                : "Bulduklarım: " + join(rows, "; ") + ". Kurulmamış olanları kurayım mı?";
    }

    /** Everybody on the home network who answers at a door a television, a projector or a modem has. */
    private List<String> sweep() {
        String own = net.own();
        List<Callable<String>> jobs = new ArrayList<>();
        if (own == null || own.lastIndexOf('.') < 0) return new ArrayList<>();
        String prefix = own.substring(0, own.lastIndexOf('.') + 1);
        for (int i = 1; i < 255; i++) {
            String ip = prefix + i;
            jobs.add(() -> {
                for (int port : new int[]{80, 8001, 3000, 3001, 8060, 4352, 6466, 8009}) if (open(ip, port, 350)) return ip;
                return null;
            });
        }
        List<String> out = new ArrayList<>();
        for (String ip : together(jobs, 64)) if (ip != null) out.add(ip);
        return out;
    }

    /** The modem gave it another address: the only other one of its kind and model that answers. */
    private boolean again(Way w) throws Exception {
        JSONObject all = devices();
        Set<String> taken = new LinkedHashSet<>();
        for (String n : names(all)) taken.add(all.getJSONObject(n).optString("ip"));
        List<String> same = new ArrayList<>();
        for (String ip : sweep()) {
            if (taken.contains(ip)) continue;
            JSONObject about;
            try { about = way("", new JSONObject().put("kind", w.rec.optString("kind")).put("ip", ip)).probe(); } catch (Exception e) { continue; }
            if (about != null && !w.rec.optString("model").isEmpty() && about.optString("model").equals(w.rec.optString("model"))
                    && (w.rec.optString("mac").isEmpty() || about.optString("mac").isEmpty() || about.optString("mac").equals(w.rec.optString("mac")))) same.add(ip);
        }
        if (same.size() != 1) return false;
        w.ip = same.get(0);
        w.rec.put("ip", w.ip).put("_changed", true);
        w.rec.remove("services");
        return true;
    }

    private static <T> List<T> together(List<Callable<T>> jobs, int hands) {
        ExecutorService pool = Executors.newFixedThreadPool(hands);
        List<T> out = new ArrayList<>();
        try {
            for (Future<T> f : pool.invokeAll(jobs)) { try { out.add(f.get()); } catch (Exception e) { out.add(null); } }
        } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        finally { pool.shutdownNow(); }
        while (out.size() < jobs.size()) out.add(null);
        return out;
    }

    // ── small things ───────────────────────────────────────────────────────

    static void guard(String ip) throws Trouble {
        if (anyAddress) return;
        if (!ip.matches("(10(\\.\\d{1,3}){3}|192\\.168(\\.\\d{1,3}){2}|172\\.(1[6-9]|2\\d|3[01])(\\.\\d{1,3}){2})")) throw new Trouble("“" + clean(ip, 40) + "” ev ağının adresi değil; yalnız 192.168.…, 10.… gibi yerel adreslere bağlanırım.");
        for (String part : ip.split("\\.")) if (Integer.parseInt(part) > 255) throw new Trouble(ip + " geçerli bir IP adresi değil.");
    }

    static String fold(String s) {
        String low = (s == null ? "" : s).replace('İ', 'i').replace('I', 'ı').toLowerCase(Locale.ROOT);
        String from = "çğıöşüâîû", to = "cgiosuaiu";
        StringBuilder b = new StringBuilder();
        for (char c : low.toCharArray()) { int i = from.indexOf(c); b.append(i >= 0 ? to.charAt(i) : Character.isLetterOrDigit(c) || c == '_' || c == '+' ? c : ' '); }
        return b.toString().replaceAll("\\s+", " ").trim();
    }

    static String clean(String s, int most) {
        String t = (s == null ? "" : s).replaceAll("[^\\p{L}\\p{N} .+/()'&:,;%-]", " ").replaceAll("\\s+", " ").trim();
        return t.length() > most ? t.substring(0, most).trim() : t;
    }

    static String orElse(String a, String b) { return a == null || a.isEmpty() ? b : a; }

    static String join(Iterable<String> parts, String with) {
        StringBuilder b = new StringBuilder();
        for (String p : parts) { if (b.length() > 0) b.append(with); b.append(p); }
        return b.toString();
    }

    static int number(String s) { Matcher m = Pattern.compile("\\d{1,4}").matcher(s); return m.find() ? Integer.parseInt(m.group()) : -1; }

    private static String tag(String xml, String name) {
        Matcher m = Pattern.compile("<(?:\\w+:)?" + name + "(?:\\s[^>]*)?>([^<]*)<", Pattern.CASE_INSENSITIVE).matcher(xml);
        return m.find() ? m.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"").replace("&amp;", "&").trim() : "";
    }

    private static String xml(String s) { return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;"); }

    static boolean open(String ip, int port, int ms) {
        try (Socket s = new Socket()) { s.connect(new InetSocketAddress(ip, port), ms); return true; } catch (IOException e) { return false; }
    }

    // ── HTTP over a plain socket: Android lets an app that forbids clear text speak to its own network no other way ──

    static final class Reply {
        int code; String body = ""; final Map<String, String> heads = new HashMap<>();
    }

    private static Reply http(String method, String url, String body, String... heads) throws IOException, Trouble {
        URI u;
        try { u = URI.create(url); } catch (IllegalArgumentException e) { throw new IOException("adres"); }
        if (!"http".equals(u.getScheme()) || u.getHost() == null) throw new IOException("adres");
        guard(u.getHost());
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress(u.getHost(), u.getPort() < 0 ? 80 : u.getPort()), 3000);
            s.setSoTimeout(5000);
            byte[] b = body == null ? new byte[0] : body.getBytes(StandardCharsets.UTF_8);
            StringBuilder h = new StringBuilder(method + " " + orElse(u.getRawPath(), "/") + (u.getRawQuery() == null ? "" : "?" + u.getRawQuery()) + " HTTP/1.1\r\nHost: " + u.getHost()
                    + (u.getPort() < 0 ? "" : ":" + u.getPort()) + "\r\nConnection: close\r\n");
            for (int i = 0; i + 1 < heads.length; i += 2) if (!heads[i + 1].isEmpty()) h.append(heads[i]).append(": ").append(heads[i + 1].replaceAll("[\r\n]", "")).append("\r\n");
            if (body != null) h.append("Content-Length: ").append(b.length).append("\r\n");
            OutputStream out = s.getOutputStream();
            out.write((h + "\r\n").getBytes(StandardCharsets.UTF_8));
            out.write(b);
            out.flush();
            InputStream in = s.getInputStream();
            Reply r = new Reply();
            String first = line(in);
            Matcher m = Pattern.compile("^HTTP/\\d\\.\\d (\\d{3})").matcher(first);
            if (!m.find()) throw new IOException("beklenmeyen cevap");
            r.code = Integer.parseInt(m.group(1));
            for (String l; !(l = line(in)).isEmpty(); ) { int c = l.indexOf(':'); if (c > 0) r.heads.put(l.substring(0, c).trim().toLowerCase(Locale.ROOT), l.substring(c + 1).trim()); }
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            if (orElse(r.heads.get("transfer-encoding"), "").toLowerCase(Locale.ROOT).contains("chunked")) {
                for (int n; (n = size(line(in))) > 0 && all.size() < LIMIT; line(in)) copy(in, all, n);
            } else copy(in, all, r.heads.containsKey("content-length") ? Math.max(0, number(r.heads.get("content-length"), LIMIT)) : -1);
            r.body = all.toString("UTF-8");
            return r;
        }
    }

    private static int size(String hex) throws IOException {
        try { return Integer.parseInt(hex.split(";")[0].trim(), 16); } catch (NumberFormatException e) { throw new IOException("parça"); }
    }

    private static int number(String s, int most) { try { return (int) Math.min(most, Long.parseLong(s.trim())); } catch (NumberFormatException e) { return -1; } }

    private static void copy(InputStream in, ByteArrayOutputStream out, int n) throws IOException {
        byte[] buf = new byte[8192];
        while ((n < 0 || n > 0) && out.size() < LIMIT) {
            int got = in.read(buf, 0, n < 0 ? buf.length : Math.min(n, buf.length));
            if (got < 0) { if (n > 0) throw new EOFException(); return; }
            out.write(buf, 0, got);
            if (n > 0) n -= got;
        }
    }

    private static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        int c;
        while ((c = in.read()) >= 0 && c != '\n') { if (b.size() > 8192) throw new IOException("uzun satır"); if (c != '\r') b.write(c); }
        if (c < 0 && b.size() == 0) throw new EOFException();
        return b.toString("UTF-8");
    }

    /** What a command needs: an answer under 300, else the reason. */
    private static Reply ok(Way w, Reply r) throws Trouble {
        if (r.code >= 300) throw new Trouble(w.name + " komutu kabul etmedi (" + r.code + ").");
        return r;
    }

    // ── websocket, as the televisions speak it ─────────────────────────────

    private static final class Wire implements AutoCloseable {
        private final Socket s;
        private final InputStream in;
        private final OutputStream out;

        Wire(String url, JSONObject rec) throws Exception {
            URI u = URI.create(url);
            guard(u.getHost());
            Socket plain = new Socket();
            plain.connect(new InetSocketAddress(u.getHost(), u.getPort()), 4000);
            plain.setSoTimeout(8000);
            s = "wss".equals(u.getScheme()) ? secure(plain, u, rec) : plain;
            in = s.getInputStream();
            out = s.getOutputStream();
            byte[] k = new byte[16];
            new SecureRandom().nextBytes(k);
            out.write(("GET " + orElse(u.getRawPath(), "/") + (u.getRawQuery() == null ? "" : "?" + u.getRawQuery()) + " HTTP/1.1\r\nHost: " + u.getHost() + ":" + u.getPort()
                    + "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: " + base64(k) + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            out.flush();
            if (!line(in).contains(" 101")) { s.close(); throw new IOException("kanal açılmadı"); }
            while (!line(in).isEmpty()) { /* the other heads */ }
        }

        private static Socket secure(Socket plain, URI u, JSONObject rec) throws Exception {
            final String[] seen = {""};
            X509TrustManager own = new X509TrustManager() {
                @Override public void checkClientTrusted(X509Certificate[] c, String a) throws CertificateException { throw new CertificateException(); }
                @Override public void checkServerTrusted(X509Certificate[] c, String a) throws CertificateException {
                    if (c == null || c.length == 0) throw new CertificateException();
                    try { seen[0] = hex(MessageDigest.getInstance("SHA-256").digest(c[0].getEncoded())); } catch (Exception e) { throw new CertificateException(e); }
                }
                @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            };
            SSLContext ctx = SSLContext.getInstance("TLS");
            ctx.init(null, new TrustManager[]{own}, null);
            SSLSocket t = (SSLSocket) ctx.getSocketFactory().createSocket(plain, u.getHost(), u.getPort(), true);
            t.startHandshake();
            String before = rec.optString("cert");
            if (!before.isEmpty() && !before.equals(seen[0])) {        // before the key is said
                t.close();
                throw new Trouble("Bu adreste artık başka bir cihaz var ya da televizyon sıfırlanmış; adresini yeniden söyle, yeniden eşleştireyim.");
            }
            if (before.isEmpty()) rec.put("cert", seen[0]).put("_changed", true);
            return t;
        }

        void send(String text) throws IOException { frame(1, text.getBytes(StandardCharsets.UTF_8)); }

        private void frame(int op, byte[] b) throws IOException {
            ByteArrayOutputStream f = new ByteArrayOutputStream();
            f.write(0x80 | op);
            if (b.length < 126) f.write(0x80 | b.length);
            else if (b.length < 65536) { f.write(0x80 | 126); f.write(b.length >> 8); f.write(b.length); }
            else throw new IOException("uzun ileti");
            byte[] mask = new byte[4];
            new SecureRandom().nextBytes(mask);
            f.write(mask);
            for (int i = 0; i < b.length; i++) f.write(b[i] ^ mask[i % 4]);
            out.write(f.toByteArray());
            out.flush();
        }

        /** The next message; SocketTimeoutException when the time is over. */
        JSONObject hear(long until) throws Exception {
            ByteArrayOutputStream text = new ByteArrayOutputStream();
            while (true) {
                long left = until - System.nanoTime() / 1000000;
                if (left <= 0) throw new SocketTimeoutException();
                s.setSoTimeout((int) left);
                int a = in.read(), b = in.read();
                if (a < 0 || b < 0) throw new EOFException();
                long n = b & 127;
                int more = n == 126 ? 2 : n == 127 ? 8 : 0;
                if (more > 0) { n = 0; for (int i = 0; i < more; i++) n = n << 8 | in.read() & 255; }
                if (n < 0 || n + text.size() > LIMIT) throw new IOException("uzun ileti");
                ByteArrayOutputStream part = new ByteArrayOutputStream();
                s.setSoTimeout(5000);
                copy(in, part, (int) n);
                int op = a & 15;
                if (op == 8) throw new EOFException();
                if (op == 9) { frame(10, part.toByteArray()); continue; }
                if (op == 10) continue;
                part.writeTo(text);
                if ((a & 128) != 0) return new JSONObject(text.toString("UTF-8"));
            }
        }

        @Override public void close() { try { frame(8, new byte[0]); } catch (IOException ignored) { /* gone already */ } try { s.close(); } catch (IOException ignored) { /* the same */ } }
    }

    private static long in(int seconds) { return System.nanoTime() / 1000000 + seconds * 1000L; }

    static String hex(byte[] b) { StringBuilder s = new StringBuilder(); for (byte x : b) s.append(String.format(Locale.US, "%02x", x & 255)); return s.toString(); }

    static String base64(byte[] b) {
        String abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < b.length; i += 3) {
            int n = (b[i] & 255) << 16 | (i + 1 < b.length ? (b[i + 1] & 255) << 8 : 0) | (i + 2 < b.length ? b[i + 2] & 255 : 0);
            s.append(abc.charAt(n >> 18)).append(abc.charAt(n >> 12 & 63)).append(i + 1 < b.length ? abc.charAt(n >> 6 & 63) : '=').append(i + 2 < b.length ? abc.charAt(n & 63) : '=');
        }
        return s.toString();
    }

    // ── UPnP ───────────────────────────────────────────────────────────────

    /** Where the device at `ip` describes itself. */
    private static Set<String> ssdp(String ip, String want) {
        Set<String> out = new LinkedHashSet<>();
        try (DatagramSocket s = new DatagramSocket()) {
            byte[] ask = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: " + want + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII);
            for (String to : new String[]{ip, "239.255.255.250"})
                try { s.send(new DatagramPacket(ask, ask.length, InetAddress.getByName(to), PORTS.get("ssdp"))); } catch (IOException ignored) { /* the other way */ }
            long until = in(2);
            for (long left; (left = until - System.nanoTime() / 1000000) > 0; ) {
                s.setSoTimeout((int) left);
                DatagramPacket p = new DatagramPacket(new byte[8192], 8192);
                s.receive(p);
                Matcher m = Pattern.compile("(?im)^location:\\s*(\\S+)").matcher(new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8));
                if (p.getAddress().getHostAddress().equals(ip) && m.find() && same(m.group(1), ip)) out.add(m.group(1));
            }
        } catch (IOException ignored) { /* the time is over */ }
        return out;
    }

    private static boolean same(String url, String ip) { try { return ip.equals(URI.create(url).getHost()); } catch (IllegalArgumentException e) { return false; } }

    /** {"said": maker, name and model, "model", "services": {short type: [type, control address]}} */
    private static JSONObject upnp(String ip) throws Exception {
        String maker = "", name = "", model = "";
        JSONObject services = new JSONObject();
        for (String where : ssdp(ip, "ssdp:all")) {
            String x;
            try { x = http("GET", where, null).body; } catch (IOException e) { continue; }
            maker = orElse(maker, clean(tag(x, "manufacturer"), 50)); name = orElse(name, clean(tag(x, "friendlyName"), 50)); model = orElse(model, clean(tag(x, "modelName"), 50));
            for (String part : x.split("<(?:\\w+:)?service>")) {
                String type = tag(part, "serviceType"), control = tag(part, "controlURL");
                if (!type.contains(":service:") || control.isEmpty()) continue;
                try { control = URI.create(where).resolve(control).toString(); } catch (IllegalArgumentException e) { continue; }
                if (same(control, ip)) services.put(type.split(":service:")[1].split(":")[0], new JSONArray().put(type).put(control));
            }
        }
        return new JSONObject().put("said", maker + " " + name + " " + model).put("maker", maker).put("model", orElse(model, name)).put("services", services);
    }

    // ── the ways ───────────────────────────────────────────────────────────

    private Way way(String name, JSONObject rec) throws Trouble {
        guard(rec.optString("ip"));
        switch (rec.optString("kind")) {
            case "samsung": return new Samsung(name, rec);
            case "lg": return new Lg(name, rec);
            case "sony": return new Sony(name, rec);
            case "roku": return new Roku(name, rec);
            case "pjlink": return new PjLink(name, rec);
            case "modem": return new Modem(name, rec, net.gateway());
            case "android": return new Android(name, rec);
            default: return new Way(name, rec);
        }
    }

    /** A device that speaks UPnP only; the others fall back on it. */
    static class Way {
        final String name; final JSONObject rec; String ip;
        Map<String, String> keys = map(), apps = map();

        Way(String name, JSONObject rec) { this.name = name; this.rec = rec; this.ip = rec.optString("ip"); }

        JSONObject probe() throws Exception {
            JSONObject d = upnp(ip);
            return d.getJSONObject("services").has("RenderingControl") || d.getJSONObject("services").has("AVTransport")
                    ? new JSONObject().put("model", clean(d.optString("maker") + " " + d.optString("model"), 50)).put("services", d.get("services")) : null;
        }

        String setup(String code, Tell tell) throws Exception { return ""; }
        boolean alive() throws Exception { try { volume(); return true; } catch (Trouble | IOException e) { return false; } }

        String status() throws Exception {
            if (!alive()) return name + " kapalı ya da cevap vermiyor.";
            try { return name + " açık, ses " + volume() + "."; } catch (Trouble | IOException e) { return name + " açık."; }
        }

        String send(String key, int times) throws Exception { throw new Trouble(name + " kumanda tuşu almıyor; yalnız ses ve oynatma komutu alıyor."); }

        String press(String key, int times) throws Exception {
            if (keys.isEmpty()) return send(key, times);
            String code = keys.get(key);
            if (code == null && key.matches("\\d")) code = keys.containsKey("#") ? keys.get("#") + key : null;
            if (code == null) throw new Trouble(name + " için “" + clean(key, 30) + "” tuşu yok.");
            return send(code, times);
        }

        String[] app1(String said) throws Trouble {
            String f = fold(said);
            for (Map.Entry<String, String> a : apps.entrySet()) if (f.contains(a.getKey()) || "prime".equals(a.getKey()) && f.contains("amazon") || "youtube".equals(a.getKey()) && f.contains("you tube")) return a.getValue().split(" ");
            throw new Trouble(name + " için “" + clean(said, 40) + "” uygulamasını bilmiyorum. Bildiklerim: " + join(apps.keySet(), ", ") + ".");
        }

        String app(String said) throws Exception { throw new Trouble(name + " uygulama açma komutu almıyor."); }
        String off() throws Exception { throw new Trouble(name + " ağdan kapatılamıyor."); }
        String input(String said) throws Exception { throw new Trouble(name + " ağdan kaynak (HDMI) değiştirmiyor."); }

        String on() throws Exception {
            if (alive()) return name + " zaten açık.";
            String mac = rec.optString("mac").replaceAll("[^0-9A-Fa-f]", "");
            if (mac.length() != 12) throw new Trouble(name + " kapalı ve ağ kartı adresini bilmiyorum; bir kez kumandayla aç, sonra hep ben açarım.");
            byte[] p = new byte[102];
            Arrays.fill(p, 0, 6, (byte) 0xff);
            for (int i = 6; i < 102; i++) p[i] = (byte) Integer.parseInt(mac.substring((i % 6) * 2, (i % 6) * 2 + 2), 16);
            try (DatagramSocket s = new DatagramSocket()) {
                s.setBroadcast(true);
                for (int turn = 0; turn < 3; turn++) for (String to : new String[]{"255.255.255.255", ip}) for (int port : new int[]{9, 7})
                    try { s.send(new DatagramPacket(p, p.length, InetAddress.getByName(to), port)); } catch (IOException ignored) { /* the other address */ }
            }
            for (int i = 0; i < 9; i++) { if (alive()) return name + " açıldı."; Thread.sleep(1000); }
            throw new Trouble(name + " için uyandırma sinyali gönderdim ama cevap vermedi. Cihazın ağ ayarlarında “ağdan açma” açık olmalı.");
        }

        JSONArray service(String type) throws Exception {
            JSONObject all = rec.optJSONObject("services");
            if ((all == null || !all.has(type)) && !rec.optBoolean("_asked")) { rec.put("_asked", true); all = upnp(ip).getJSONObject("services"); rec.put("services", all); }
            return all == null ? null : all.optJSONArray(type);
        }

        String soap(JSONArray s, String action, String... fields) throws Exception {
            StringBuilder b = new StringBuilder("<?xml version=\"1.0\"?><s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\"><s:Body><u:" + action + " xmlns:u=\"" + xml(s.getString(0)) + "\">");
            for (int i = 0; i + 1 < fields.length; i += 2) b.append("<").append(fields[i]).append(">").append(xml(fields[i + 1])).append("</").append(fields[i]).append(">");
            return ok(this, http("POST", s.getString(1), b + "</u:" + action + "></s:Body></s:Envelope>", "Content-Type", "text/xml; charset=\"utf-8\"", "SOAPACTION", "\"" + s.getString(0) + "#" + action + "\"")).body;
        }

        JSONArray sound() throws Exception {
            JSONArray s = service("RenderingControl");
            if (s == null) throw new Trouble(name + " ses düzeyini sayıyla almıyor; “sesi aç” ya da “sesi kıs” de.");
            return s;
        }

        int volume() throws Exception {
            int n = number(tag(soap(sound(), "GetVolume", "InstanceID", "0", "Channel", "Master"), "CurrentVolume"));
            if (n < 0) throw new Trouble(name + " ses düzeyini söylemiyor.");
            return n;
        }

        void setVolume(int n) throws Exception { soap(sound(), "SetVolume", "InstanceID", "0", "Channel", "Master", "DesiredVolume", String.valueOf(n)); }

        String stepVolume(boolean up, int by) throws Exception { return volumeTo(volume() + (up ? by : -by)); }

        String volumeTo(int want) throws Exception {
            int n = Math.max(0, Math.min(100, want)), got = -1;
            setVolume(n);
            for (int i = 0; i < 4; i++) { Thread.sleep(250); got = volume(); if (got == n) return name + ": ses " + n + " (cihazdan okundu)."; }
            throw new Trouble(name + " sesi " + n + " yapma komutunu aldı ama ses hâlâ " + got + ".");
        }

        String muted(boolean on) { return name + ": ses " + (on ? "kapatıldı." : "açıldı."); }

        String mute(boolean on) throws Exception {
            soap(sound(), "SetMute", "InstanceID", "0", "Channel", "Master", "DesiredMute", on ? "1" : "0");
            String got = tag(soap(sound(), "GetMute", "InstanceID", "0", "Channel", "Master"), "CurrentMute");
            if (got.matches("1|true") != on) throw new Trouble(name + " sessiz komutunu aldı ama uygulamadı.");
            return muted(on);
        }

        String media(String what) throws Exception {
            JSONArray s = service("AVTransport");
            if (s == null) return press(what, 1);
            String action = "play".equals(what) ? "Play" : "pause".equals(what) ? "Pause" : "Stop";
            if ("play".equals(what)) soap(s, action, "InstanceID", "0", "Speed", "1"); else soap(s, action, "InstanceID", "0");
            return name + ": komut gitti.";
        }

        String youtube(String video) throws Exception {
            for (String where : ssdp(ip, "urn:dial-multiscreen-org:service:dial:1")) {
                String base = http("GET", where, null).heads.get("application-url");
                if (base == null || !same(base, ip)) continue;
                ok(this, http("POST", base.replaceAll("/+$", "") + "/YouTube", "v=" + video, "Content-Type", "text/plain;charset=utf-8"));
                return name + ": YouTube videoyu açıyor.";
            }
            throw new Trouble(name + " YouTube videosunu ağdan açmıyor; YouTube uygulamasını açabilirim.");
        }

        int hdmi(String said) throws Trouble { int n = number(said); if (n < 1 || n > 9) throw new Trouble("Hangi HDMI? 1, 2, 3 ya da 4."); return n; }
    }

    static final class Samsung extends Way {
        Samsung(String n, JSONObject r) {
            super(n, r);
            keys = map("home", "KEY_HOME", "back", "KEY_RETURN", "up", "KEY_UP", "down", "KEY_DOWN", "left", "KEY_LEFT", "right", "KEY_RIGHT", "ok", "KEY_ENTER", "volume_up", "KEY_VOLUP",
                    "volume_down", "KEY_VOLDOWN", "mute", "KEY_MUTE", "play", "KEY_PLAY", "pause", "KEY_PAUSE", "stop", "KEY_STOP", "rewind", "KEY_REWIND", "fast_forward", "KEY_FF",
                    "channel_up", "KEY_CHUP", "channel_down", "KEY_CHDOWN", "menu", "KEY_MENU", "settings", "KEY_MENU", "source", "KEY_SOURCE", "#", "KEY_");
            apps = map("youtube", "111299001912 9Ur5IzDKqV.TizenYouTube", "netflix", "3201907018807 11101200001", "prime", "3201910019365 3201512006785", "disney", "3201901017640 MCmYXNxgcu.DisneyPlus", "spotify", "3201606009684");
        }

        JSONObject info() throws Exception { return new JSONObject(ok(this, http("GET", "http://" + ip + ":" + PORTS.get("samsung") + "/api/v2/", null)).body).getJSONObject("device"); }

        @Override JSONObject probe() throws Exception {
            if (!open(ip, PORTS.get("samsung"), 600)) return null;
            JSONObject d = info();
            return new JSONObject().put("model", clean("Samsung " + d.optString("modelName"), 50)).put("mac", d.optString("wifiMac").toUpperCase(Locale.ROOT)).put("tls", "true".equals(d.optString("TokenAuthSupport")));
        }

        @Override boolean alive() throws Exception { try { return info().optString("PowerState", "on").matches("on|"); } catch (IOException | Trouble e) { return false; } }

        private Wire remote(int seconds) throws Exception {
            boolean tls = rec.optBoolean("tls", true);
            Wire w = new Wire((tls ? "wss://" : "ws://") + ip + ":" + PORTS.get(tls ? "samsung_tls" : "samsung") + "/api/v2/channels/samsung.remote.control?name=" + base64("FRIDAY".getBytes(StandardCharsets.US_ASCII)).replace("=", "%3D")
                    + (rec.optString("token").isEmpty() ? "" : "&token=" + rec.optString("token").replaceAll("[^A-Za-z0-9_-]", "")), rec);
            try {
                long until = in(seconds);
                while (true) {
                    JSONObject m;
                    try { m = w.hear(until); } catch (SocketTimeoutException e) { throw new Trouble(name + " ekranındaki izin sorusuna cevap verilmedi. Kumandayla “İzin ver” deyip yeniden söyle."); }
                    if ("ms.channel.unauthorized".equals(m.optString("event"))) throw new Trouble(name + " FRIDAY'e izin vermedi; adresini yeniden söyle ve ekranındaki soruya “İzin ver” de.");
                    if (!"ms.channel.connect".equals(m.optString("event"))) continue;
                    String token = m.optJSONObject("data") == null ? "" : m.getJSONObject("data").optString("token");
                    if (!token.isEmpty() && !token.equals(rec.optString("token"))) rec.put("token", token).put("_changed", true);
                    return w;
                }
            } catch (Exception e) { w.close(); throw e; }
        }

        @Override String setup(String code, Tell tell) throws Exception {
            rec.remove("cert");
            if (!alive()) { tell.say("Televizyon uykuda; önce onu açıyorum."); on(); }
            tell.say("Televizyonun ekranında izin sorusu çıkacak: kumandayla “İzin ver”e bas.");
            remote(pairSeconds).close();
            return "";
        }

        @Override String send(String key, int times) throws Exception {
            try (Wire w = remote(6)) {
                for (int i = 0; i < times; i++) {
                    if (i > 0) Thread.sleep(120);
                    w.send(new JSONObject().put("method", "ms.remote.control").put("params", new JSONObject().put("Cmd", "Click").put("DataOfCmd", key).put("Option", "false").put("TypeOfRemote", "SendRemoteKey")).toString());
                }
                Thread.sleep(250);
            }
            return name + ": tuşa basıldı.";
        }

        @Override String stepVolume(boolean up, int by) throws Exception {
            try { return super.stepVolume(up, by); }
            catch (Trouble | IOException e) { int n = Math.min(30, by); send(up ? "KEY_VOLUP" : "KEY_VOLDOWN", n); return name + ": ses tuşuna " + n + " kez basıldı."; }
        }

        @Override String app(String said) throws Exception {
            for (String id : app1(said)) if (http("POST", "http://" + ip + ":" + PORTS.get("samsung") + "/api/v2/applications/" + id, "").code < 300) return name + ": " + clean(said, 30) + " açma komutu kabul edildi.";
            throw new Trouble(name + " üzerinde " + clean(said, 30) + " bulunamadı; yüklü olmayabilir.");
        }

        @Override String off() throws Exception {
            if (!alive()) return name + " zaten kapalı görünüyor.";
            send("KEY_POWER", 1);                                     // the same key switches it on: only when it is on
            for (int i = 0; i < 6; i++) { Thread.sleep(1000); if (!alive()) return name + " kapandı."; }
            throw new Trouble(name + " kapatma tuşunu aldı ama hâlâ açık görünüyor.");
        }

        @Override String input(String said) throws Exception { throw new Trouble(name + " (Samsung) HDMI'yı ağdan doğrudan seçtirmiyor. Kaynak menüsünü açabilirim: “kaynak tuşuna bas” de."); }
    }

    static final class Lg extends Way {
        private static final String[] WANTS = {"LAUNCH", "LAUNCH_WEBAPP", "CONTROL_AUDIO", "CONTROL_DISPLAY", "CONTROL_INPUT_JOYSTICK", "CONTROL_INPUT_MEDIA_PLAYBACK", "CONTROL_INPUT_TV", "CONTROL_POWER",
                "CONTROL_MOUSE_AND_KEYBOARD", "READ_INSTALLED_APPS", "READ_RUNNING_APPS", "READ_INPUT_DEVICE_LIST", "READ_TV_CURRENT_CHANNEL", "READ_POWER_STATE"};

        Lg(String n, JSONObject r) {
            super(n, r);
            keys = map("home", "HOME", "back", "BACK", "up", "UP", "down", "DOWN", "left", "LEFT", "right", "RIGHT", "ok", "ENTER", "menu", "MENU", "settings", "QMENU", "volume_up", "VOLUMEUP", "volume_down", "VOLUMEDOWN",
                    "mute", "MUTE", "play", "PLAY", "pause", "PAUSE", "stop", "STOP", "rewind", "REWIND", "fast_forward", "FASTFORWARD", "channel_up", "CHANNELUP", "channel_down", "CHANNELDOWN", "source", "INPUT_HUB", "#", "");
            apps = map("youtube", "youtube.leanback.v4", "netflix", "netflix", "prime", "amazon", "disney", "com.disney.disneyplus-prod", "spotify", "spotify-beehive", "tarayici", "com.webos.app.browser", "ayarlar", "com.palm.app.settings", "canli yayin", "com.webos.app.livetv");
        }

        @Override boolean alive() { return open(ip, PORTS.get("lg_tls"), 600) || open(ip, PORTS.get("lg"), 600); }

        @Override JSONObject probe() throws Exception {
            if (!alive()) return null;
            JSONObject d = upnp(ip);
            return Pattern.compile("(?i)\\blg\\b|webos").matcher(d.optString("said")).find() ? new JSONObject().put("model", clean("LG " + d.optString("model"), 50)).put("services", d.get("services")) : null;
        }

        private Wire tv(int seconds, Tell tell) throws Exception {
            boolean tls = open(ip, PORTS.get("lg_tls"), 600);
            Wire w = new Wire((tls ? "wss://" : "ws://") + ip + ":" + PORTS.get(tls ? "lg_tls" : "lg") + "/", rec);
            try {
                JSONObject hello = new JSONObject().put("forcePairing", false).put("pairingType", "PROMPT")
                        .put("manifest", new JSONObject().put("manifestVersion", 1).put("appVersion", "1.0").put("permissions", new JSONArray(Arrays.asList(WANTS))));
                if (!rec.optString("token").isEmpty()) hello.put("client-key", rec.optString("token"));
                w.send(new JSONObject().put("type", "register").put("id", "register_0").put("payload", hello).toString());
                long until = in(seconds);
                while (true) {
                    JSONObject m;
                    try { m = w.hear(until); } catch (SocketTimeoutException e) { throw new Trouble(name + " ekranındaki eşleştirme sorusuna cevap verilmedi. Kumandayla “Evet” deyip yeniden söyle."); }
                    JSONObject p = m.optJSONObject("payload");
                    if ("registered".equals(m.optString("type"))) {
                        String got = p == null ? "" : p.optString("client-key");
                        if (!got.isEmpty() && !got.equals(rec.optString("token"))) rec.put("token", got).put("_changed", true);
                        return w;
                    }
                    if ("error".equals(m.optString("type"))) throw new Trouble(name + " eşleşmeyi reddetti; adresini yeniden söyle ve ekranındaki soruya “Evet” de.");
                    if (tell != null && p != null && p.has("pairingType")) { tell.say("Televizyonun ekranında eşleştirme sorusu var: kumandayla “Evet”e bas."); tell = null; }
                }
            } catch (Exception e) { w.close(); throw e; }
        }

        private JSONObject ask(Wire w, String uri, JSONObject payload) throws Exception {
            w.send(new JSONObject().put("type", "request").put("id", uri).put("uri", "ssap://" + uri).put("payload", payload == null ? new JSONObject() : payload).toString());
            long until = in(5);
            while (true) {
                JSONObject m = w.hear(until);
                if (!uri.equals(m.optString("id"))) continue;
                JSONObject p = m.optJSONObject("payload") == null ? new JSONObject() : m.getJSONObject("payload");
                if ("error".equals(m.optString("type")) || !p.optBoolean("returnValue", true)) throw new Trouble(name + " komutu kabul etmedi (" + clean(orElse(m.optString("error"), p.optString("errorText")), 50) + ").");
                return p;
            }
        }

        private JSONObject once(String uri, JSONObject payload) throws Exception { try (Wire w = tv(6, null)) { return ask(w, uri, payload); } }

        @Override String setup(String code, Tell tell) throws Exception {
            rec.remove("cert");
            try (Wire w = tv(pairSeconds, tell)) {
                try {                                                 // how to wake it up later: its network cards
                    JSONObject i = ask(w, "com.webos.service.connectionmanager/getinfo", null);
                    for (String card : new String[]{"wiredInfo", "wifiInfo"}) if (i.optJSONObject(card) != null && rec.optString("mac").isEmpty()) rec.put("mac", i.getJSONObject(card).optString("macAddress").toUpperCase(Locale.ROOT));
                } catch (Trouble | IOException ignored) { /* an older one does not tell */ }
            }
            return "";
        }

        @Override String send(String key, int times) throws Exception {
            String path;
            try (Wire w = tv(6, null)) { path = ask(w, "com.webos.service.networkinput/getPointerInputSocket", null).optString("socketPath"); }
            if (!same(path, ip)) throw new Trouble(name + " kumanda kanalını açmadı.");
            try (Wire pad = new Wire(path, rec)) {
                for (int i = 0; i < times; i++) { if (i > 0) Thread.sleep(120); pad.send("type:button\nname:" + key + "\n\n"); }
                Thread.sleep(200);
            }
            return name + ": tuşa basıldı.";
        }

        @Override int volume() throws Exception { JSONObject r = once("audio/getVolume", null); return (r.optJSONObject("volumeStatus") == null ? r : r.getJSONObject("volumeStatus")).getInt("volume"); }
        @Override void setVolume(int n) throws Exception { once("audio/setVolume", new JSONObject().put("volume", n)); }
        @Override String mute(boolean on) throws Exception { once("audio/setMute", new JSONObject().put("mute", on)); return muted(on); }
        @Override String media(String what) throws Exception { once("media.controls/" + what, null); return name + ": komutu aldı."; }
        @Override String app(String said) throws Exception { once("system.launcher/launch", new JSONObject().put("id", app1(said)[0])); return name + ": " + clean(said, 30) + " açıldı."; }

        @Override String youtube(String video) throws Exception {
            once("system.launcher/launch", new JSONObject().put("id", "youtube.leanback.v4").put("params", new JSONObject().put("contentTarget", "https://www.youtube.com/tv?v=" + video)));
            return name + ": YouTube videoyu açıyor.";
        }

        @Override String off() throws Exception {
            if (!alive()) return name + " zaten kapalı görünüyor.";
            once("system/turnOff", null);
            return name + " kapatma komutunu kabul etti.";
        }

        @Override String input(String said) throws Exception { int n = hdmi(said); once("tv/switchInput", new JSONObject().put("inputId", "HDMI_" + n)); return name + ": HDMI " + n + " açıldı."; }
    }

    static final class Sony extends Way {
        private static final Map<String, String> NAMES = map("home", "Home", "back", "Return", "up", "Up", "down", "Down", "left", "Left", "right", "Right", "ok", "Confirm", "volume_up", "VolumeUp", "volume_down", "VolumeDown",
                "mute", "Mute", "play", "Play", "pause", "Pause", "stop", "Stop", "rewind", "Rewind", "fast_forward", "Forward", "channel_up", "ChannelUp", "channel_down", "ChannelDown", "menu", "ActionMenu", "settings", "ActionMenu", "source", "Input");

        Sony(String n, JSONObject r) { super(n, r); apps = map("youtube", "youtube", "netflix", "netflix", "prime", "prime", "disney", "disney", "spotify", "spotify"); }

        static final class Denied extends IOException { }

        private String base() { return "http://" + ip + ":" + PORTS.get("sony") + "/sony/"; }
        private boolean leave() { return rec.optString("token").startsWith("auth="); }
        private String[] proof(String... more) {
            List<String> h = new ArrayList<>(Arrays.asList(more));
            if (!rec.optString("token").isEmpty()) { h.add(leave() ? "Cookie" : "X-Auth-PSK"); h.add(rec.optString("token")); }
            return h.toArray(new String[0]);
        }

        private JSONArray raw(String service, String method, Object param) throws Exception {
            JSONArray params = new JSONArray();
            if (param != null) params.put(param);
            Reply r = http("POST", base() + service, new JSONObject().put("method", method).put("id", 1).put("params", params).put("version", "1.0").toString(), proof("Content-Type", "application/json"));
            if (r.code == 401 || r.code == 403) throw new Denied();
            JSONObject j = new JSONObject(ok(this, r).body);
            if (j.has("error")) {
                int code = j.optJSONArray("error") == null ? 0 : j.getJSONArray("error").optInt(0);
                if (code == 401 || code == 403) throw new Denied();
                throw new Trouble(name + " komutu kabul etmedi (" + code + ").");
            }
            return j.optJSONArray("result") == null ? new JSONArray() : j.getJSONArray("result");
        }

        private JSONArray ask(String service, String method, Object param) throws Exception {
            try { return raw(service, method, param); }
            catch (Denied e) {
                if (leave() && register("").isEmpty()) try { return raw(service, method, param); } catch (Denied again) { /* told below */ }
                throw new Trouble(name + " beni tanımıyor; adresini yeniden söyle, ekranına bir kod çıkaracağım.");
            }
        }

        /** '' when the television gave its leave; without a pin it puts a code on its screen. */
        private String register(String pin) throws Exception {
            String body = "{\"method\":\"actRegister\",\"id\":8,\"version\":\"1.0\",\"params\":[{\"clientid\":\"FRIDAY:1\",\"nickname\":\"FRIDAY\",\"level\":\"private\"},[{\"value\":\"yes\",\"function\":\"WOL\"}]]}";
            Reply r = pin.isEmpty() ? http("POST", base() + "accessControl", body, proof("Content-Type", "application/json"))
                    : http("POST", base() + "accessControl", body, "Content-Type", "application/json", "Authorization", "Basic " + base64((":" + pin).getBytes(StandardCharsets.US_ASCII)));
            if (r.code == 401) return pin.isEmpty() ? "Televizyonun ekranında 4 haneli bir kod çıktı; o kodu söyle." : "Kod tutmadı; ekrandaki yeni 4 haneli kodu söyle.";
            Matcher m = Pattern.compile("auth=[^;\\s]+").matcher(orElse(ok(this, r).heads.get("set-cookie"), ""));
            if (!m.find()) return "Televizyon izin vermedi; ekranındaki soruyu onayla.";
            rec.put("token", m.group()).put("_changed", true);
            return "";
        }

        @Override JSONObject probe() throws Exception {
            if (!open(ip, PORTS.get("sony"), 600)) return null;
            JSONArray r = raw("system", "getInterfaceInformation", null);
            String model = r.optJSONObject(0) == null ? "" : r.getJSONObject(0).optString("modelName");
            return model.isEmpty() ? null : new JSONObject().put("model", clean("Sony " + model, 50));
        }

        @Override boolean alive() throws Exception { try { return "active".equals(raw("system", "getPowerStatus", null).getJSONObject(0).optString("status")); } catch (IOException | Trouble e) { return false; } }

        @Override String setup(String code, Tell tell) throws Exception {
            if (code.matches("\\d{4}")) {
                String missing = register(code);
                if (missing.isEmpty()) return "";
                rec.put("token", code);                                // a pre-shared key may be four digits as well
                try { raw("system", "getSystemInformation", null); return ""; } catch (Denied e) { rec.remove("token"); return missing; }
            }
            if (!code.isEmpty()) rec.put("token", code);
            try { raw("system", "getSystemInformation", null); return ""; } catch (Denied e) { rec.remove("token"); return register(""); }
        }

        @Override String press(String key, int times) throws Exception {
            String want = key.matches("\\d") ? "Num" + key : orElse(NAMES.get(key), ""), code = "";
            JSONArray all = ask("system", "getRemoteControllerInfo", null).optJSONArray(1);
            for (int i = 0; all != null && i < all.length(); i++) if (want.equals(all.getJSONObject(i).optString("name"))) code = all.getJSONObject(i).optString("value");
            if (code.isEmpty()) throw new Trouble(name + " için “" + clean(key, 30) + "” tuşu yok.");
            for (int i = 0; i < times; i++)
                ok(this, http("POST", base() + "ircc", "<?xml version=\"1.0\"?><s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\"><s:Body><u:X_SendIRCC xmlns:u=\"urn:schemas-sony-com:service:IRCC:1\"><IRCCCode>"
                        + xml(code) + "</IRCCCode></u:X_SendIRCC></s:Body></s:Envelope>", proof("Content-Type", "text/xml; charset=UTF-8", "SOAPACTION", "\"urn:schemas-sony-com:service:IRCC:1#X_SendIRCC\"")));
            return name + ": tuşa basıldı.";
        }

        @Override int volume() throws Exception {
            JSONArray rows = ask("audio", "getVolumeInformation", null).getJSONArray(0);
            for (int i = 0; i < rows.length(); i++) if ("speaker".equals(rows.getJSONObject(i).optString("target"))) return rows.getJSONObject(i).getInt("volume");
            return rows.getJSONObject(0).getInt("volume");
        }

        @Override void setVolume(int n) throws Exception { ask("audio", "setAudioVolume", new JSONObject().put("target", "speaker").put("volume", String.valueOf(n))); }
        @Override String mute(boolean on) throws Exception { ask("audio", "setAudioMute", new JSONObject().put("status", on)); return muted(on); }
        @Override String media(String what) throws Exception { return press(what, 1); }

        @Override String app(String said) throws Exception {
            String want = app1(said)[0];
            JSONArray all = ask("appControl", "getApplicationList", null).optJSONArray(0);
            for (int i = 0; all != null && i < all.length(); i++) if (fold(all.getJSONObject(i).optString("title")).contains(want)) {
                ask("appControl", "setActiveApp", new JSONObject().put("uri", all.getJSONObject(i).getString("uri")));
                return name + ": " + clean(said, 30) + " açıldı.";
            }
            throw new Trouble(name + " üzerinde " + clean(said, 30) + " yüklü değil.");
        }

        private String power(boolean on) throws Exception {
            ask("system", "setPowerStatus", new JSONObject().put("status", on));
            for (int i = 0; i < 8; i++) { Thread.sleep(700); if (alive() == on) return name + (on ? " açıldı." : " kapandı."); }
            throw new Trouble(name + " komutu aldı ama hâlâ " + (on ? "kapalı" : "açık") + " görünüyor.");
        }

        @Override String off() throws Exception { return power(false); }
        @Override String on() throws Exception { try { return power(true); } catch (IOException e) { return super.on(); } }
        @Override String input(String said) throws Exception { int n = hdmi(said); ask("avContent", "setPlayContent", new JSONObject().put("uri", "extInput:hdmi?port=" + n)); return name + ": HDMI " + n + " açıldı."; }
    }

    static final class Roku extends Way {
        Roku(String n, JSONObject r) {
            super(n, r);
            keys = map("home", "Home", "back", "Back", "up", "Up", "down", "Down", "left", "Left", "right", "Right", "ok", "Select", "volume_up", "VolumeUp", "volume_down", "VolumeDown", "mute", "VolumeMute", "play", "Play",
                    "pause", "Play", "rewind", "Rev", "fast_forward", "Fwd", "channel_up", "ChannelUp", "channel_down", "ChannelDown", "menu", "Info");
            apps = map("youtube", "837", "netflix", "12", "prime", "13", "disney", "291097", "spotify", "22297");
        }

        private String base() { return "http://" + ip + ":" + PORTS.get("roku") + "/"; }
        private String info() throws Exception { return ok(this, http("GET", base() + "query/device-info", null)).body; }

        private void post(String path) throws Exception {
            int code = http("POST", base() + path, "").code;
            if (code >= 300) throw new Trouble(name + " komutu kabul etmedi (" + code + "). Roku'nun ayarlarında Sistem → Gelişmiş → “Mobil uygulamalarla denetim” açık olmalı.");
        }

        @Override JSONObject probe() throws Exception {
            if (!open(ip, PORTS.get("roku"), 600)) return null;
            String x = info();
            return tag(x, "model-name").isEmpty() ? null : new JSONObject().put("model", clean("Roku " + tag(x, "model-name"), 50)).put("mac", tag(x, "wifi-mac").toUpperCase(Locale.ROOT));
        }

        @Override boolean alive() throws Exception { try { return orElse(tag(info(), "power-mode"), "PowerOn").equals("PowerOn"); } catch (IOException | Trouble e) { return false; } }
        @Override String send(String key, int times) throws Exception { for (int i = 0; i < times; i++) post("keypress/" + key); return name + ": tuşa basıldı."; }
        @Override String stepVolume(boolean up, int by) throws Exception { int n = Math.min(30, by); send(up ? "VolumeUp" : "VolumeDown", n); return name + ": ses tuşuna " + n + " kez basıldı."; }
        @Override String mute(boolean on) throws Exception { return send("VolumeMute", 1); }
        @Override String media(String what) throws Exception { return press(what, 1); }
        @Override String app(String said) throws Exception { post("launch/" + app1(said)[0]); return name + ": " + clean(said, 30) + " açma komutu kabul edildi."; }
        @Override String youtube(String video) throws Exception { post("launch/837?contentId=" + video); return name + ": YouTube videoyu açıyor."; }
        @Override String off() throws Exception { send("PowerOff", 1); return name + ": kapatma komutu kabul edildi."; }
        @Override String on() throws Exception { try { send("PowerOn", 1); return name + ": açma komutu kabul edildi."; } catch (IOException e) { return super.on(); } }
        @Override String input(String said) throws Exception { int n = hdmi(said); send("InputHDMI" + n, 1); return name + ": HDMI " + n + " komutu kabul edildi."; }
    }

    static final class PjLink extends Way {
        PjLink(String n, JSONObject r) { super(n, r); }

        private String ask(String order) throws Exception {
            try (Socket s = new Socket()) {
                s.connect(new InetSocketAddress(ip, PORTS.get("pjlink")), 3000);
                s.setSoTimeout(5000);
                String[] hello = cr(s.getInputStream()).split(" ");
                if (!"PJLINK".equals(hello[0])) throw new IOException("PJLink değil");
                String sign = hello.length > 2 && "1".equals(hello[1]) ? hex(MessageDigest.getInstance("MD5").digest((hello[2] + rec.optString("token")).getBytes(StandardCharsets.UTF_8))) : "";
                s.getOutputStream().write((sign + "%1" + order + "\r").getBytes(StandardCharsets.UTF_8));
                s.getOutputStream().flush();
                String said = cr(s.getInputStream()), back = said.substring(said.indexOf('=') + 1).trim();
                String[][] errors = {{"ERRA", "şifreyi kabul etmedi; projeksiyonun PJLink şifresini söyle"}, {"ERR1", "bu komutu tanımıyor"}, {"ERR2", "bu değeri kabul etmiyor"}, {"ERR3", "şu anda yapamıyor (ısınıyor, soğuyor ya da kapalı)"}, {"ERR4", "arıza bildiriyor"}};
                for (String[] e : errors) if (said.contains(e[0])) throw new Trouble(orElse(name, "Projeksiyon") + " " + e[1] + ".");
                return back;
            }
        }

        private static String cr(InputStream in) throws IOException {
            StringBuilder b = new StringBuilder();
            int c;
            while ((c = in.read()) >= 0 && c != '\r' && b.length() < 256) b.append((char) c);
            if (c < 0 && b.length() == 0) throw new EOFException();
            return b.toString().trim();
        }

        @Override JSONObject probe() throws Exception {
            if (!open(ip, PORTS.get("pjlink"), 600)) return null;
            try { return new JSONObject().put("model", clean(ask("INF1 ?") + " " + ask("INF2 ?"), 50)); } catch (Trouble e) { return new JSONObject().put("model", "PJLink projeksiyon"); }
        }

        @Override String setup(String code, Tell tell) throws Exception { if (!code.isEmpty()) rec.put("token", code); ask("POWR ?"); return ""; }
        @Override boolean alive() throws Exception { try { return ask("POWR ?").matches("1|3"); } catch (IOException | Trouble e) { return false; } }
        @Override String on() throws Exception { ask("POWR 1"); return name + ": açılıyor, ısınması yarım dakika sürebilir."; }
        @Override String off() throws Exception { ask("POWR 0"); return name + ": kapanıyor, soğuması bir iki dakika sürebilir."; }
        @Override String mute(boolean on) throws Exception { ask("AVMT 2" + (on ? 1 : 0)); return muted(on); }
        @Override String input(String said) throws Exception { int n = number(said); ask("INPT 3" + (n < 1 || n > 9 ? 1 : n)); return name + ": dijital giriş seçildi."; }
    }

    /** Another Android television: it is driven over ADB, which only the computer speaks. */
    static final class Android extends Way {
        Android(String n, JSONObject r) { super(n, r); }
        @Override JSONObject probe() throws Exception { return open(ip, PORTS.get("androidtv"), 600) ? new JSONObject().put("model", "Android TV") : null; }
        @Override String setup(String code, Tell tell) { return "bunun üstüne de FRIDAY Alıcı kurulacak. Bilgisayar açılınca FRIDAY'e bu adresi bir kez söyle, kendisi kurar; sonra bilgisayar kapalıyken de çalışır."; }
    }

    static final class Modem extends Way {
        private final String gateway;
        Modem(String n, JSONObject r, String gateway) { super(n, r); this.gateway = gateway; }

        @Override JSONObject probe() throws Exception {
            if (!ip.equals(gateway)) return null;
            JSONObject d = upnp(ip);
            return new JSONObject().put("model", orElse(clean(d.optString("maker") + " " + d.optString("model"), 50), "modem")).put("services", d.get("services"));
        }

        @Override boolean alive() { return open(ip, 80, 800) || open(ip, 443, 800) || open(ip, 53, 800); }

        @Override String status() throws Exception {
            for (String type : new String[]{"WANIPConnection", "WANPPPConnection"}) {
                JSONArray s = service(type);
                if (s == null) continue;
                String x;
                try { x = soap(s, "GetStatusInfo"); } catch (Trouble | IOException e) { continue; }
                boolean up = "Connected".equals(tag(x, "NewConnectionStatus"));
                long h = Math.max(0, number(tag(x, "NewUptime"), Integer.MAX_VALUE)) / 3600;
                return name + ": internet " + (up ? "bağlı" : "BAĞLI DEĞİL") + (up && h > 0 ? ", " + h / 24 + " gün " + h % 24 + " saattir" : "") + ".";
            }
            return alive() ? name + " çalışıyor; internet bağlantısının ayrıntısını dışarı vermiyor (UPnP kapalı)." : name + " cevap vermiyor.";
        }

        private String no() throws Trouble { throw new Trouble(name + " bir modem; ses, uygulama ve kumanda komutu almaz. Durumunu söyleyebilir, bağlı cihazları sayabilir, sayfasını açabilirim."); }
        @Override String on() throws Exception { return no(); }
        @Override String off() throws Exception { throw new Trouble(name + " ağdan kapatılamaz; kapansaydı ben de ona ulaşıp geri açamazdım."); }
        @Override String press(String k, int n) throws Exception { return no(); }
        @Override String app(String s) throws Exception { return no(); }
        @Override String input(String s) throws Exception { return no(); }
        @Override String volumeTo(int n) throws Exception { return no(); }
        @Override String stepVolume(boolean up, int by) throws Exception { return no(); }
        @Override String mute(boolean on) throws Exception { return no(); }
        @Override String media(String w) throws Exception { return no(); }
        @Override String youtube(String v) throws Exception { return no(); }
    }
}
