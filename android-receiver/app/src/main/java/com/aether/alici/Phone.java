package com.aether.alici;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.provider.CallLog;
import android.provider.ContactsContract;
import android.telecom.TelecomManager;
import android.telephony.SmsManager;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Locale;

/**
 * The phone's own calls and texts: call someone by name or number, answer / reject /
 * end the ringing call, send an SMS, look a contact up, the last calls. Every answer is
 * a sentence for FRIDAY to say, and says plainly when a permission is missing.
 */
final class Phone {
    static final Locale TR = new Locale("tr");

    static boolean has(Context c, String perm) {
        return c.checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED;
    }

    private static String need(String what) {
        return "Bunun için FRIDAY'e " + what + " izni gerekiyor: FRIDAY uygulamasında 'izinleri ver' de ya da "
                + "Ayarlar → Uygulamalar → FRIDAY Alıcı → İzinler'den aç.";
    }

    /** "annem", "Ahmet", "0532…" → {name, number}; null when nobody fits; {null, "Mehmet Kaya, Mehmet Demir"} when several
     *  people fit equally: the wrong one must not be rung. */
    static String[] resolve(Context c, String who) {
        String w = who == null ? "" : who.trim();
        String digits = w.replaceAll("[^0-9+]", "");
        if (digits.length() >= 3 && digits.length() >= w.replaceAll("\\s", "").length() - 2) return new String[]{w, digits};
        if (w.isEmpty() || !has(c, Manifest.permission.READ_CONTACTS)) return null;
        String[] best = null;
        int bestScore = 0;
        java.util.LinkedHashSet<String> equal = new java.util.LinkedHashSet<>();
        for (String q : candidates(w)) {
            Uri uri = Uri.withAppendedPath(ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI, Uri.encode(q));
            try (Cursor cur = c.getContentResolver().query(uri, new String[]{
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER,
                    ContactsContract.CommonDataKinds.Phone.IS_SUPER_PRIMARY}, null, null, null)) {
                while (cur != null && cur.moveToNext()) {
                    String name = cur.getString(0), num = cur.getString(1);
                    if (num == null) continue;
                    String n = name == null ? "" : name.toLowerCase(TR);
                    int score = n.equals(q.toLowerCase(TR)) ? 3 : n.startsWith(q.toLowerCase(TR)) ? 2 : 1;
                    if (cur.getInt(2) == 1) score++;
                    if (score > bestScore) { bestScore = score; best = new String[]{name, num}; equal.clear(); }
                    if (score == bestScore) equal.add(name == null ? num : name);
                }
            } catch (Exception ignored) { }
            if (best != null) break;
        }
        return equal.size() > 1 ? new String[]{null, android.text.TextUtils.join(", ", new ArrayList<>(equal).subList(0, Math.min(5, equal.size())))} : best;
    }

    /** Turkish endings: "annemi" / "Ahmet'i" / "babamı" → also try "annem", "Ahmet", "babam". */
    static java.util.List<String> candidates(String w) {
        java.util.List<String> out = new ArrayList<>();
        String s = w.replaceAll("['’]", " ").trim();
        out.add(s);
        String base = s.split("\\s+")[0];
        for (String suf : new String[]{"yı", "yi", "yu", "yü", "ı", "i", "u", "ü", "ya", "ye", "a", "e", "nı", "ni"}) {
            if (s.toLowerCase(TR).endsWith(suf) && s.length() - suf.length() >= 3) out.add(s.substring(0, s.length() - suf.length()));
        }
        if (!base.equals(s)) out.add(base);
        return out;
    }

    static String call(Context c, String who) {
        if (!has(c, Manifest.permission.CALL_PHONE)) return need("arama");
        String[] hit = resolve(c, who);
        if (hit == null) {
            return has(c, Manifest.permission.READ_CONTACTS)
                    ? "Rehberde '" + who + "' bulamadım. Adını rehberdeki gibi söyle ya da numarayı ver."
                    : need("rehber");
        }
        if (hit[0] == null) return "Hangisini arayayım? " + hit[1] + ". Aramadım.";
        Intent i = new Intent(Intent.ACTION_CALL, Uri.parse("tel:" + Uri.encode(hit[1]))).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        new DeviceOps(c).launcher().startActivity(i);
        return hit[0].equals(hit[1]) ? hit[1] + " aranıyor." : hit[0] + " aranıyor (" + hit[1] + ").";
    }

    static boolean ringing(Context c) {
        try {
            android.telephony.TelephonyManager tm = (android.telephony.TelephonyManager) c.getSystemService(Context.TELEPHONY_SERVICE);
            return tm != null && tm.getCallState() == android.telephony.TelephonyManager.CALL_STATE_RINGING;
        } catch (Exception e) { return false; }
    }

    static String answer(Context c) {
        if (Notifs.whatsappCall(true)) return "WhatsApp aramasını açtım.";
        if (!ringing(c)) return "Şu an çalan bir arama yok.";
        if (Build.VERSION.SDK_INT < 26) return "Bu Android sürümünde aramayı uygulama açamıyor.";
        if (!has(c, Manifest.permission.ANSWER_PHONE_CALLS)) return need("aramaları cevaplama");
        try {
            TelecomManager tm = (TelecomManager) c.getSystemService(Context.TELECOM_SERVICE);
            tm.acceptRingingCall();
            return "Aramayı açtım.";
        } catch (Exception e) { return "Arama açılamadı: " + e.getMessage(); }
    }

    /** Reject (or end) the call; with a message, the caller gets it as an SMS. */
    static String reject(Context c, String number, String message) {
        boolean wa = Notifs.whatsappCall(false);
        String said;
        if (wa) said = "WhatsApp aramasını reddettim.";
        else if (Build.VERSION.SDK_INT < 28) return "Bu Android sürümünde aramayı uygulama kapatamıyor.";
        else if (!has(c, Manifest.permission.ANSWER_PHONE_CALLS)) return need("aramaları cevaplama");
        else {
            try {
                TelecomManager tm = (TelecomManager) c.getSystemService(Context.TELECOM_SERVICE);
                said = tm.endCall() ? "Aramayı reddettim." : "Kapatılacak bir arama yok.";
            } catch (Exception e) { return "Arama kapatılamadı: " + e.getMessage(); }
        }
        if (message != null && !message.trim().isEmpty()) {
            if (wa) said += " WhatsApp'tan mesajı ancak sohbeti açıp yazarak gönderebilirim; ister misin?";
            else if (number == null || number.isEmpty()) said += " Arayanın numarası görünmediği için mesaj gönderemedim.";
            else said += " " + sms(c, number, message);
        }
        return said;
    }

    static String sms(Context c, String who, String text) {
        if (text == null || text.trim().isEmpty()) return "Mesajın metni boş.";
        if (!has(c, Manifest.permission.SEND_SMS)) return need("SMS");
        String[] hit = resolve(c, who);
        if (hit == null) return "Kime göndereceğimi bulamadım: " + who;
        if (hit[0] == null) return "Hangisine göndereyim? " + hit[1] + ". Göndermedim.";
        try {
            SmsManager sm = SmsManager.getDefault();
            ArrayList<String> parts = sm.divideMessage(text.trim());
            sm.sendMultipartTextMessage(hit[1], null, parts, null, null);
            return hit[0] + " kişisine SMS gönderildi: \"" + text.trim() + "\"";
        } catch (Exception e) { return "SMS gönderilemedi: " + e.getMessage(); }
    }

    /** The name in the contacts for an incoming number ("" when unknown). */
    static String nameFor(Context c, String number) {
        if (number == null || number.isEmpty() || !has(c, Manifest.permission.READ_CONTACTS)) return "";
        Uri uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(number));
        try (Cursor cur = c.getContentResolver().query(uri, new String[]{ContactsContract.PhoneLookup.DISPLAY_NAME}, null, null, null)) {
            if (cur != null && cur.moveToFirst()) return cur.getString(0);
        } catch (Exception ignored) { }
        return "";
    }

    static String recentCalls(Context c, int limit) {
        if (!has(c, Manifest.permission.READ_CALL_LOG)) return need("arama geçmişi");
        StringBuilder out = new StringBuilder();
        SimpleDateFormat f = new SimpleDateFormat("d MMM HH:mm", TR);
        try (Cursor cur = c.getContentResolver().query(CallLog.Calls.CONTENT_URI, new String[]{
                CallLog.Calls.CACHED_NAME, CallLog.Calls.NUMBER, CallLog.Calls.TYPE, CallLog.Calls.DATE},
                null, null, CallLog.Calls.DATE + " DESC")) {
            int n = 0;
            while (cur != null && cur.moveToNext() && n++ < Math.max(1, Math.min(limit, 20))) {
                String name = cur.getString(0), num = cur.getString(1);
                int type = cur.getInt(2);
                String kind = type == CallLog.Calls.MISSED_TYPE ? "cevapsız" : type == CallLog.Calls.OUTGOING_TYPE ? "giden"
                        : type == CallLog.Calls.REJECTED_TYPE ? "reddedilen" : "gelen";
                out.append(f.format(new Date(cur.getLong(3)))).append(" · ").append(kind).append(" · ")
                        .append(name == null || name.isEmpty() ? num : name).append('\n');
            }
        } catch (Exception e) { return "Arama geçmişi okunamadı: " + e.getMessage(); }
        return out.length() == 0 ? "Arama geçmişi boş." : out.toString().trim();
    }

    private Phone() { }
}
