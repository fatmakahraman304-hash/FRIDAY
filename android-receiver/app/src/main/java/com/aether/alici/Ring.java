package com.aether.alici;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * "FRIDAY arıyor": the phone rings like a real call — full screen, over the lock screen,
 * with the ringtone — and answering opens FRIDAY talking (she says why she called).
 * No phone number, no operator, no cost: it is this app's own call screen.
 *
 * Now (ring), or later (schedule: "yarın 9'da beni ara"), kept across restarts.
 */
final class Ring {
    static final String CHANNEL = "friday_call";
    static final int NOTE_ID = 77;

    static void channel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm.getNotificationChannel(CHANNEL) != null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "FRIDAY arıyor", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("FRIDAY seni aradığında (iş bitince, istediğin saatte)");
        ch.setSound(null, null);                     // the call screen rings (looping); the notification only buzzes
        ch.enableVibration(true);
        ch.setVibrationPattern(new long[]{0, 800, 600, 800, 600, 800});
        ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        nm.createNotificationChannel(ch);
    }

    private static int flags() {
        return PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
    }

    /** Ring now. A real phone call going on: try again in a minute. */
    static String ring(Context c, String reason, String text) {
        String why = reason == null || reason.trim().isEmpty() ? "Seninle konuşmak istiyor" : reason.trim();
        if (Hub.callActive) {
            scheduleAt(c, why, text, System.currentTimeMillis() + 60000);
            return "Şu an telefonda bir arama var; bir dakika sonra arayacağım.";
        }
        channel(c);
        Intent screen = new Intent(c, CallScreen.class).putExtra("reason", why).putExtra("text", text == null ? "" : text)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_USER_ACTION);
        PendingIntent full = PendingIntent.getActivity(c, 30, screen, flags());
        PendingIntent answer = PendingIntent.getActivity(c, 31, new Intent(screen).putExtra("answer", true), flags());
        PendingIntent decline = PendingIntent.getActivity(c, 32, new Intent(screen).putExtra("decline", true), flags());
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, CHANNEL) : new Notification.Builder(c);
        b.setSmallIcon(android.R.drawable.sym_call_incoming)
                .setContentTitle("FRIDAY arıyor")
                .setContentText(why)
                .setCategory(Notification.CATEGORY_CALL)
                .setPriority(Notification.PRIORITY_MAX)
                .setOngoing(true).setAutoCancel(false)
                .setFullScreenIntent(full, true)
                .setContentIntent(full)
                .addAction(new Notification.Action.Builder(null, "Reddet", decline).build())
                .addAction(new Notification.Action.Builder(null, "Cevapla", answer).build());
        if (Build.VERSION.SDK_INT >= 31) b.setTimeoutAfter(CallScreen.RING_MS + 5000);
        try {
            c.getSystemService(NotificationManager.class).notify(NOTE_ID, b.build());
        } catch (Exception e) { return "Arama ekranı açılamadı: " + e.getMessage(); }
        // With the screen on and unlocked Android shows only a banner: open the call screen itself too
        // (allowed from the background because FRIDAY's accessibility / notification services are on).
        try { new DeviceOps(c).launcher().startActivity(screen); } catch (Exception ignored) { }
        return "Telefonu arıyorum: " + why;
    }

    static void stopRinging(Context c) {
        try { c.getSystemService(NotificationManager.class).cancel(NOTE_ID); } catch (Exception ignored) { }
    }

    /** A missed call stays as a notification; touching it opens FRIDAY with the reason. */
    static void missed(Context c, String reason, String text) {
        channel(c);
        Intent open = new Intent(c, FridayActivity.class).putExtra(FridayActivity.CALL_REASON, reason)
                .putExtra(FridayActivity.CALL_TEXT, text).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, "friday") : new Notification.Builder(c);
        b.setSmallIcon(android.R.drawable.sym_call_missed).setContentTitle("FRIDAY aradı")
                .setContentText(reason).setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, 33, open, flags()));
        try { c.getSystemService(NotificationManager.class).notify(NOTE_ID + 1, b.build()); } catch (Exception ignored) { }
    }

    // ── later: "yarın 9'da beni ara" ─────────────────────────────────────────
    static String scheduleAt(Context c, String reason, String text, long at) {
        if (at <= System.currentTimeMillis() + 2000) return ring(c, reason, text);
        try {
            JSONArray all = saved(c);
            String id = "r" + Long.toString(at, 36) + (int) (Math.random() * 1000);
            all.put(new JSONObject().put("id", id).put("at", at).put("reason", reason).put("text", text == null ? "" : text));
            Hub.prefs(c).edit().putString("rings", all.toString()).apply();
            arm(c, id, at);
            return "Tamam, " + new SimpleDateFormat("d MMMM EEEE HH:mm", new Locale("tr")).format(new Date(at)) + " arayacağım: " + reason;
        } catch (Exception e) { return "Arama kurulamadı: " + e.getMessage(); }
    }

    private static PendingIntent alarm(Context c, String id) {
        return PendingIntent.getBroadcast(c, id.hashCode(), new Intent(c, RingReceiver.class).setAction("friday.ring").putExtra("id", id), flags());
    }

    private static void arm(Context c, String id, long at) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = alarm(c, id);
        if (Build.VERSION.SDK_INT >= 23) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
        else am.setExact(AlarmManager.RTC_WAKEUP, at, pi);
    }

    static JSONArray saved(Context c) {
        try { return new JSONArray(Hub.prefs(c).getString("rings", "[]")); } catch (Exception e) { return new JSONArray(); }
    }

    /** The alarm went off: ring for that entry and forget it. */
    static void fire(Context c, String id) {
        JSONArray all = saved(c), keep = new JSONArray();
        JSONObject hit = null;
        for (int i = 0; i < all.length(); i++) {
            JSONObject o = all.optJSONObject(i);
            if (o == null) continue;
            if (id.equals(o.optString("id"))) hit = o; else keep.put(o);
        }
        Hub.prefs(c).edit().putString("rings", keep.toString()).apply();
        if (hit != null) ring(c, hit.optString("reason"), hit.optString("text"));
    }

    /** After a restart alarms are gone: arm them again (a missed one rings now). */
    static void rearm(Context c) {
        JSONArray all = saved(c);
        long now = System.currentTimeMillis();
        for (int i = 0; i < all.length(); i++) {
            JSONObject o = all.optJSONObject(i);
            if (o == null) continue;
            if (o.optLong("at") <= now) fire(c, o.optString("id"));
            else arm(c, o.optString("id"), o.optLong("at"));
        }
    }

    static String list(Context c) {
        JSONArray all = saved(c);
        if (all.length() == 0) return "Kurulu bir arama yok.";
        SimpleDateFormat f = new SimpleDateFormat("d MMM HH:mm", new Locale("tr"));
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < all.length(); i++) {
            JSONObject o = all.optJSONObject(i);
            if (o != null) out.append(i + 1).append(". ").append(f.format(new Date(o.optLong("at")))).append(" — ").append(o.optString("reason")).append('\n');
        }
        return out.toString().trim();
    }

    static String cancelAll(Context c) {
        JSONArray all = saved(c);
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        for (int i = 0; i < all.length(); i++) {
            JSONObject o = all.optJSONObject(i);
            if (o != null) am.cancel(alarm(c, o.optString("id")));
        }
        Hub.prefs(c).edit().putString("rings", "[]").apply();
        return all.length() == 0 ? "Kurulu arama yoktu." : all.length() + " arama iptal edildi.";
    }

    private Ring() { }
}
