package com.aether.alici;

import android.content.Context;

import org.json.JSONObject;
import org.vosk.LibVosk;
import org.vosk.LogLevel;
import org.vosk.Model;
import org.vosk.Recognizer;
import org.vosk.android.RecognitionListener;
import org.vosk.android.SpeechService;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * "FRIDAY" heard with the screen off or another app open. The word is spotted on the
 * phone itself (Vosk, offline): no sound leaves the phone until the user has called her.
 * The small model (~40 MB) is downloaded once, the first time listening is switched on.
 */
final class Wake implements RecognitionListener {
    interface Woken { void woken(); }

    static final String MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip";
    static final String GRAMMAR = "[\"friday\", \"hey friday\", \"okay friday\", \"[unk]\"]";
    static volatile String status = "kapalı";

    private final Context ctx;
    private final Woken woken;
    private Model model;
    private SpeechService service;
    private volatile boolean loading;
    private long lastWake;

    Wake(Context c, Woken w) { ctx = c.getApplicationContext(); woken = w; }

    File dir() { return new File(ctx.getFilesDir(), "vosk-en"); }

    boolean listening() { return service != null; }

    /** Start (loading or downloading the model first, on a worker thread). */
    synchronized void start() {
        if (service != null || loading) return;
        if (!Phone.has(ctx, android.Manifest.permission.RECORD_AUDIO)) { status = "mikrofon izni yok"; return; }
        if (model != null) { begin(); return; }
        loading = true;
        new Thread(() -> {
            try {
                File d = dir();
                if (!new File(d, "am/final.mdl").exists()) download(d);
                status = "model yükleniyor";
                try { LibVosk.setLogLevel(LogLevel.WARNINGS); } catch (Throwable ignored) { }
                Model m = new Model(d.getAbsolutePath());
                synchronized (this) { model = m; loading = false; begin(); }
            } catch (Throwable e) {
                loading = false;
                status = "uyandırma kelimesi hazırlanamadı: " + e.getMessage();
            }
        }, "friday-wake-model").start();
    }

    private void begin() {
        try {
            Recognizer r = new Recognizer(model, 16000.0f, GRAMMAR);
            service = new SpeechService(r, 16000.0f);
            service.startListening(this);
            status = "dinliyor — 'FRIDAY' de";
        } catch (Throwable e) {
            service = null;
            status = "mikrofon açılamadı: " + e.getMessage();
        }
    }

    synchronized void stop() {
        if (service != null) {
            try { service.stop(); service.shutdown(); } catch (Throwable ignored) { }
            service = null;
        }
        if (!loading) status = model == null ? "kapalı" : "duraklatıldı";
    }

    private void download(File d) throws Exception {
        status = "uyandırma modeli indiriliyor (bir kez, ~40 MB)";
        File tmp = new File(ctx.getCacheDir(), "vosk.zip");
        HttpURLConnection c = (HttpURLConnection) new URL(MODEL_URL).openConnection();
        c.setConnectTimeout(20000); c.setReadTimeout(60000);
        if (c.getResponseCode() != 200) throw new Exception("indirme HTTP " + c.getResponseCode());
        long total = c.getContentLengthLong(), got = 0;
        try (InputStream in = c.getInputStream(); FileOutputStream out = new FileOutputStream(tmp)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
                got += n;
                if (total > 0) status = "uyandırma modeli indiriliyor: %" + (got * 100 / total);
            }
        }
        File part = new File(ctx.getFilesDir(), "vosk-en.part");
        deleteAll(part);
        try (ZipInputStream z = new ZipInputStream(new java.io.FileInputStream(tmp))) {
            ZipEntry e;
            byte[] buf = new byte[65536];
            while ((e = z.getNextEntry()) != null) {
                String name = e.getName();
                int slash = name.indexOf('/');
                if (slash < 0) continue;                       // the zip has one top folder: drop it
                String rel = name.substring(slash + 1);
                if (rel.isEmpty() || rel.contains("..")) continue;
                File f = new File(part, rel);
                if (e.isDirectory()) { f.mkdirs(); continue; }
                f.getParentFile().mkdirs();
                try (FileOutputStream o = new FileOutputStream(f)) {
                    int n;
                    while ((n = z.read(buf)) > 0) o.write(buf, 0, n);
                }
            }
        }
        tmp.delete();
        if (!new File(part, "am/final.mdl").exists()) throw new Exception("model dosyası eksik");
        deleteAll(d);
        if (!part.renameTo(d)) throw new Exception("model yerine konamadı");
    }

    static void deleteAll(File f) {
        if (f == null || !f.exists()) return;
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteAll(k);
        f.delete();
    }

    private void heard(String hypothesis) {
        try {
            String text = new JSONObject(hypothesis).optString("text", "");
            if (!text.contains("friday")) return;
            long now = System.currentTimeMillis();
            if (now - lastWake < 3000) return;
            lastWake = now;
            woken.woken();
        } catch (Exception ignored) { }
    }

    @Override public void onPartialResult(String hypothesis) { }
    @Override public void onResult(String hypothesis) { heard(hypothesis); }
    @Override public void onFinalResult(String hypothesis) { heard(hypothesis); }
    @Override public void onError(Exception e) { status = "dinleme hatası: " + e.getMessage(); stop(); }
    @Override public void onTimeout() { }
}
