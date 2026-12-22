package com.aether.alici;

import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Field;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;

/** The shared gist every FRIDAY device uses (desktop: core/sync_hub.py). */
final class Gist {
    private final String token, id, memoryKey;
    private String etag = "";
    private Map<String, String> cache;

    /** memoryKey: "" while the shared memory is not encrypted (Vault.java). */
    Gist(String token, String id, String memoryKey) { this.token = token; this.id = id; this.memoryKey = memoryKey; }

    private HttpURLConnection open(String method, String path) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL("https://api.github.com" + path).openConnection();
        try {
            c.setRequestMethod(method);
        } catch (java.net.ProtocolException e) {          // very old stacks without PATCH
            Field f = HttpURLConnection.class.getDeclaredField("method");
            f.setAccessible(true);
            f.set(c, method);
        }
        c.setConnectTimeout(15000);
        c.setReadTimeout(30000);
        c.setRequestProperty("Authorization", "Bearer " + token);
        c.setRequestProperty("Accept", "application/vnd.github+json");
        c.setRequestProperty("User-Agent", "FRIDAY-Alici");
        return c;
    }

    private static String read(InputStream in) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        return out.toString("UTF-8");
    }

    /** Keep diagnostics useful without ever displaying the token or a response body. */
    /** When GitHub's hourly allowance comes back (ms since epoch), 0 when unknown. */
    static volatile long resetAt;

    private static Exception githubError(HttpURLConnection c, int code) {
        try {
            if ("0".equals(c.getHeaderField("X-RateLimit-Remaining"))) {
                resetAt = Long.parseLong(c.getHeaderField("X-RateLimit-Reset")) * 1000L;
            }
        } catch (Exception ignored) { }
        String message = "";
        try {
            InputStream err = c.getErrorStream();
            if (err != null) {
                String raw = read(err);
                message = new JSONObject(raw).optString("message", "").toLowerCase(java.util.Locale.ROOT);
            }
        } catch (Exception ignored) { }
        String reason;
        if (message.contains("rate limit") || message.contains("secondary rate")) {
            reason = "istek sınırı";
        } else if (message.contains("resource not accessible") || message.contains("permission")) {
            reason = "erişim izni";
        } else if (message.contains("bad credentials")) {
            reason = "geçersiz anahtar";
        } else if (code == 403) {
            reason = "erişim reddedildi (izin veya istek sınırı)";
        } else if (code == 401) {
            reason = "geçersiz anahtar";
        } else if (code == 404) {
            reason = "Gist bulunamadı veya erişim yok";
        } else {
            reason = "HTTP hatası";
        }
        return new Exception("GitHub " + code + " · " + reason + " · kalan API hakkı: " + (c.getHeaderField("X-RateLimit-Remaining") == null ? "bilinmiyor" : c.getHeaderField("X-RateLimit-Remaining")));
    }

    /** Files of the gist; the cached copy when nothing changed (304). */
    Map<String, String> files() throws Exception {
        HttpURLConnection c = open("GET", "/gists/" + id);
        if (!etag.isEmpty() && cache != null) c.setRequestProperty("If-None-Match", etag);
        int code = c.getResponseCode();
        if (code == 304 && cache != null) { c.disconnect(); return cache; }
        if (code != 200) {
            try { throw githubError(c, code); } finally { c.disconnect(); }
        }
        String nextTag = c.getHeaderField("ETag");
        JSONObject files;
        try (InputStream in = c.getInputStream()) {
            files = new JSONObject(read(in)).getJSONObject("files");
        } finally {
            c.disconnect();
        }
        Map<String, String> out = new HashMap<>();
        for (Iterator<String> it = files.keys(); it.hasNext(); ) {
            String name = it.next();
            JSONObject f = files.getJSONObject(name);
            if (f.optBoolean("truncated")) {
                if (!name.startsWith("inbox-") && !name.startsWith("device-") && !name.startsWith("cmd-")) continue;   // not needed here
                URL raw = new URL(f.getString("raw_url"));
                if (!"https".equals(raw.getProtocol()) || !"gist.githubusercontent.com".equalsIgnoreCase(raw.getAuthority()))
                    throw new java.io.IOException("Beklenmeyen Gist dosya adresi.");
                HttpURLConnection r = (HttpURLConnection) raw.openConnection();
                r.setInstanceFollowRedirects(false);
                r.setConnectTimeout(15000);
                r.setReadTimeout(30000);
                r.setRequestProperty("Authorization", "Bearer " + token);
                try {
                    if (r.getResponseCode() != 200) throw new java.io.IOException("Gist dosyası alınamadı.");
                    try (InputStream in = r.getInputStream()) { out.put(name, read(in)); }
                } finally {
                    r.disconnect();
                }
            } else {
                out.put(name, f.optString("content", ""));
            }
        }
        if (out.containsKey("moved.json"))
            throw new Exception("ortak hafıza şifreli yeni yerine taşındı; kurulum bağlantısını yeniden aç");
        Map<String, String> clear = new HashMap<>();
        for (Map.Entry<String, String> e : out.entrySet()) {
            String name = e.getKey(), text = e.getValue();
            // One file that does not open fails the whole read: nothing is written after it.
            if (Vault.isSealed(text)) {
                // Files this receiver never uses are not worth the work (or a failure).
                if (name.startsWith("inbox-") || name.startsWith("device-") || name.startsWith("cmd-"))
                    clear.put(name, Vault.unseal(memoryKey, name, text));
            } else if (memoryKey.isEmpty() || Vault.plainOk(name)) clear.put(name, text);
        }
        etag = nextTag == null ? "" : nextTag;
        cache = clear;
        return clear;
    }

    void write(Map<String, String> files) throws Exception {
        JSONObject body = new JSONObject(), fs = new JSONObject();
        for (Map.Entry<String, String> e : files.entrySet())       // a null value deletes that one file
            fs.put(e.getKey(), e.getValue() == null ? JSONObject.NULL : new JSONObject().put("content",
                    memoryKey.isEmpty() ? e.getValue() : Vault.seal(memoryKey, e.getKey(), e.getValue())));
        body.put("files", fs);
        HttpURLConnection c = open("PATCH", "/gists/" + id);
        c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/json");
        try (OutputStream o = c.getOutputStream()) { o.write(body.toString().getBytes(StandardCharsets.UTF_8)); }
        int code = c.getResponseCode();
        if (code >= 300) throw githubError(c, code);
        etag = "";
        cache = null;
    }

    /** {g: gemini, t: token, i: gist, n: name} from a FRIDAY setup link (…#s=…). */
    static JSONObject parseSetup(String text) {
        try {
            String s = text.trim();
            int k = s.indexOf("s=");
            if (k >= 0) s = s.substring(k + 2);
            s = s.replaceAll("[^A-Za-z0-9_\\-]", "");
            byte[] raw = Base64.decode(s, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
            JSONObject j = new JSONObject(new String(raw, StandardCharsets.UTF_8));
            String token = j.optString("t", "").trim();
            String gist = j.optString("i", "").trim();
            // The token is sent as a Bearer credential and the ID is appended to
            // /gists/{id}; reject malformed deep-link data before persisting either.
            if (!token.matches("[A-Za-z0-9_]{20,200}") || !gist.matches("(?i)[0-9a-f]{32}"))
                return null;
            String mk = j.optString("m", "").trim();
            if (!mk.isEmpty() && !Vault.valid(mk)) return null;
            j.put("t", token);
            j.put("i", gist);
            return j;
        } catch (Exception e) {
            return null;
        }
    }
}
