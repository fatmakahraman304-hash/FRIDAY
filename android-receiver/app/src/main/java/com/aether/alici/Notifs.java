package com.aether.alici;

import android.app.Notification;
import android.app.PendingIntent;
import android.app.RemoteInput;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * The notifications FRIDAY may read: the last messages (WhatsApp, SMS, Telegram, Gmail…)
 * to read out or answer, and a WhatsApp call to answer or reject with its own buttons.
 *
 * Answering a message uses the notification's own "Yanıtla" box — the same one the user
 * types into from the notification shade — so it works without opening the app. FRIDAY's
 * brain asks the user before it sends anything (web/android.js).
 */
public class Notifs extends NotificationListenerService {
    static volatile Notifs instance;
    static final Locale TR = new Locale("tr");
    static final String[] WHATSAPP = {"com.whatsapp", "com.whatsapp.w4b"};
    static final String[] MESSAGING = {"com.whatsapp", "com.whatsapp.w4b", "org.telegram.messenger", "com.google.android.apps.messaging",
            "com.samsung.android.messaging", "com.android.mms", "com.instagram.android", "com.facebook.orca", "com.google.android.gm",
            "com.discord", "com.snapchat.android", "com.microsoft.teams", "com.Slack"};
    static final String ANSWER = "(?i).*(cevapla|yanıtla|answer|kabul|aç)$";
    static final String DECLINE = "(?i).*(reddet|decline|reject|kapat|meşgul)$";

    /** Newest last; key → notification. */
    private static final Map<String, StatusBarNotification> recent = Collections.synchronizedMap(new LinkedHashMap<>());
    private static volatile String lastCallKey = "";

    static boolean enabled(Context c) {
        String flat = Settings.Secure.getString(c.getContentResolver(), "enabled_notification_listeners");
        return flat != null && flat.contains(new ComponentName(c, Notifs.class).flattenToString());
    }

    @Override public void onListenerConnected() {
        instance = this;
        try { for (StatusBarNotification s : getActiveNotifications()) keep(s); } catch (Exception ignored) { }
    }

    @Override public void onListenerDisconnected() { if (instance == this) instance = null; }

    @Override public void onNotificationRemoved(StatusBarNotification sbn) {
        if (sbn != null && sbn.getKey().equals(lastCallKey)) {
            lastCallKey = "";
            CallFlow.ended(this);
        }
    }

    @Override public void onNotificationPosted(StatusBarNotification sbn) {
        try {
            if (sbn == null || getPackageName().equals(sbn.getPackageName())) return;
            Notification n = sbn.getNotification();
            if (isWhatsappCall(sbn)) {
                if (sbn.getKey().equals(lastCallKey)) return;
                lastCallKey = sbn.getKey();
                String who = str(n.extras.getCharSequence(Notification.EXTRA_TITLE));
                CallFlow.incoming(this, who.isEmpty() ? "Biri" : who, "", true);
                return;
            }
            if ((n.flags & Notification.FLAG_GROUP_SUMMARY) != 0 || (n.flags & Notification.FLAG_ONGOING_EVENT) != 0) return;
            keep(sbn);
            if (!messaging(sbn.getPackageName())) return;
            String title = str(n.extras.getCharSequence(Notification.EXTRA_TITLE));
            String text = str(n.extras.getCharSequence(Notification.EXTRA_TEXT));
            if (title.isEmpty() && text.isEmpty()) return;
            JSONObject ev = Hub.event("message").put("app", label(sbn.getPackageName())).put("from", title)
                    .put("text", text.length() > 300 ? text.substring(0, 300) : text).put("can_reply", replyAction(n) != null);
            ev.put("announce", Hub.readMessages(this));
            if (!Hub.emit(ev) && Hub.readMessages(this) && !Hub.callActive)
                Announcer.get(this).say(label(sbn.getPackageName()) + ", " + title + ": " + (text.length() > 160 ? text.substring(0, 160) : text), null);
        } catch (Exception ignored) { }
    }

    private static void keep(StatusBarNotification sbn) {
        recent.remove(sbn.getKey());
        recent.put(sbn.getKey(), sbn);
        while (recent.size() > 60) {
            String first = recent.keySet().iterator().next();
            recent.remove(first);
        }
    }

    static String str(CharSequence s) { return s == null ? "" : s.toString().trim(); }

    static boolean messaging(String pkg) {
        for (String m : MESSAGING) if (m.equals(pkg)) return true;
        return false;
    }

    static boolean isWhatsappCall(StatusBarNotification sbn) {
        boolean wa = false;
        for (String w : WHATSAPP) if (w.equals(sbn.getPackageName())) wa = true;
        if (!wa) return false;
        Notification n = sbn.getNotification();
        if (Notification.CATEGORY_CALL.equals(n.category)) return true;
        if (n.actions == null) return false;
        boolean a = false, d = false;
        for (Notification.Action x : n.actions) {
            String t = str(x.title);
            if (t.matches(ANSWER)) a = true;
            if (t.matches(DECLINE)) d = true;
        }
        return a && d;
    }

    String label(String pkg) {
        try {
            PackageManager pm = getPackageManager();
            return String.valueOf(pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)));
        } catch (Exception e) { return pkg; }
    }

    static Notification.Action replyAction(Notification n) {
        if (n.actions == null) return null;
        for (Notification.Action a : n.actions) {
            RemoteInput[] ri = a.getRemoteInputs();
            if (ri != null && ri.length > 0 && a.actionIntent != null) return a;
        }
        return null;
    }

    /** "bildirimlerimi oku": the last ones, newest first; app = "whatsapp" / "" for all. */
    static String list(Context c, String app, int limit) {
        if (!enabled(c)) return needAccess();
        Notifs me = instance;
        List<StatusBarNotification> all;
        synchronized (recent) { all = new ArrayList<>(recent.values()); }
        Collections.reverse(all);
        String a = app == null ? "" : app.trim().toLowerCase(TR);
        StringBuilder out = new StringBuilder();
        int n = 0;
        for (StatusBarNotification s : all) {
            String label = me != null ? me.label(s.getPackageName()) : s.getPackageName();
            if (!a.isEmpty() && !label.toLowerCase(TR).contains(a) && !s.getPackageName().contains(a)) continue;
            Bundle x = s.getNotification().extras;
            String title = str(x.getCharSequence(Notification.EXTRA_TITLE)), text = str(x.getCharSequence(Notification.EXTRA_TEXT));
            if (title.isEmpty() && text.isEmpty()) continue;
            out.append(label).append(" · ").append(title);
            if (!text.isEmpty()) out.append(": ").append(text.length() > 200 ? text.substring(0, 200) + "…" : text);
            out.append('\n');
            if (++n >= Math.max(1, Math.min(limit, 25))) break;
        }
        return n == 0 ? (a.isEmpty() ? "Okunacak bildirim yok." : "'" + app + "' için bildirim yok.") : out.toString().trim();
    }

    /** Answer the newest message from `to` (in `app`, or any messaging app) with `text`, from its notification. */
    static String reply(Context c, String to, String app, String text) {
        if (!enabled(c)) return needAccess();
        if (text == null || text.trim().isEmpty()) return "Ne yazayım?";
        String who = to == null ? "" : to.trim().toLowerCase(TR);
        String a = app == null ? "" : app.trim().toLowerCase(TR);
        Notifs me = instance;
        List<StatusBarNotification> all;
        synchronized (recent) { all = new ArrayList<>(recent.values()); }
        Collections.reverse(all);
        for (StatusBarNotification s : all) {
            Notification n = s.getNotification();
            String title = str(n.extras.getCharSequence(Notification.EXTRA_TITLE));
            String label = me != null ? me.label(s.getPackageName()) : s.getPackageName();
            if (!who.isEmpty() && !title.toLowerCase(TR).contains(who)) continue;
            if (!a.isEmpty() && !label.toLowerCase(TR).contains(a) && !s.getPackageName().contains(a)) continue;
            Notification.Action act = replyAction(n);
            if (act == null) continue;
            try {
                Intent fill = new Intent();
                Bundle res = new Bundle();
                for (RemoteInput ri : act.getRemoteInputs()) res.putCharSequence(ri.getResultKey(), text.trim());
                RemoteInput.addResultsToIntent(act.getRemoteInputs(), fill, res);
                act.actionIntent.send(c, 0, fill);
                recent.remove(s.getKey());
                return label + " ile " + title + " kişisine yazdım: \"" + text.trim() + "\"";
            } catch (PendingIntent.CanceledException e) {
                return "Bu bildirim artık cevaplanamıyor; sohbeti açıp yazmamı istersen söyle.";
            }
        }
        return (who.isEmpty() ? "Cevaplanabilen" : "'" + to + "' kişisinden gelen ve cevaplanabilen")
                + " bir bildirim yok. İstersen uygulamayı açıp kendim yazarım ('telefonda WhatsApp'tan X'e şunu yaz' de).";
    }

    /** Press the ringing WhatsApp call's own Cevapla / Reddet button. */
    static boolean whatsappCall(boolean answer) {
        List<StatusBarNotification> all;
        synchronized (recent) { all = new ArrayList<>(recent.values()); }
        Notifs me = instance;
        if (me != null) try { for (StatusBarNotification s : me.getActiveNotifications()) all.add(s); } catch (Exception ignored) { }
        for (int i = all.size() - 1; i >= 0; i--) {
            StatusBarNotification s = all.get(i);
            if (!isWhatsappCall(s) || s.getNotification().actions == null) continue;
            for (Notification.Action a : s.getNotification().actions) {
                if (str(a.title).matches(answer ? ANSWER : DECLINE) && a.actionIntent != null) {
                    try { a.actionIntent.send(); return true; } catch (Exception ignored) { }
                }
            }
        }
        // the WhatsApp call screen is open instead of its notification: only then press its button,
        // never a "Yanıtla" in some other app
        RemoteAccessibility acc = RemoteAccessibility.instance;
        if (lastCallKey.isEmpty() || acc == null || !acc.screenText(200).contains("[com.whatsapp")) return false;
        return (answer ? acc.clickText("Cevapla", "Yanıtla", "Answer", "Kabul et")
                                      : acc.clickText("Reddet", "Decline", "Reject"));
    }

    static String needAccess() {
        return "Bildirimleri okumam için izin gerekiyor: Ayarlar → Bildirimler → Bildirim erişimi → FRIDAY Alıcı'yı aç "
                + "(açılmıyorsa önce Ayarlar → Uygulamalar → FRIDAY Alıcı → ⋮ → Kısıtlı ayarlara izin ver).";
    }
}
