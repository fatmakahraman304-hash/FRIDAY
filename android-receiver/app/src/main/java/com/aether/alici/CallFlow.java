package com.aether.alici;

import android.content.Context;
import android.media.AudioManager;

import org.json.JSONObject;

import java.util.Locale;

/**
 * A call comes in (phone or WhatsApp): FRIDAY says who it is and asks; the user answers
 * by voice — "aç" answers, "reddet" rejects, "mesaj at / meşgulüm de" rejects and texts the
 * caller the user's busy message. The ringer is turned down while she talks and listens,
 * and put back after. When nothing is understood, the phone just keeps ringing.
 * Every call is also told to FRIDAY's brain, so it is in the shared conversation.
 */
final class CallFlow {
    private static volatile String current = "";
    private static volatile long startedAt;

    static void incoming(Context c, String who, String number, boolean whatsapp) {
        String key = (whatsapp ? "wa:" : "tel:") + who + number;
        if (key.equals(current) && System.currentTimeMillis() - startedAt < 60000) return;
        current = key; startedAt = System.currentTimeMillis();
        Hub.callActive = true;
        String name = who == null || who.isEmpty() ? (number == null || number.isEmpty() ? "Gizli numara" : number) : who;
        try {
            Hub.emit(Hub.event("call").put("from", name).put("number", number == null ? "" : number)
                    .put("app", whatsapp ? "WhatsApp" : "Telefon").put("announce", Hub.announceCalls(c)));
        } catch (Exception ignored) { }
        if (!Hub.announceCalls(c)) return;
        AudioManager am = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        int ring = -1;
        try { ring = am.getStreamVolume(AudioManager.STREAM_RING); if (ring > 1) am.setStreamVolume(AudioManager.STREAM_RING, 1, 0); }
        catch (Exception ignored) { ring = -1; }
        final int restore = ring;
        String q = name + (whatsapp ? " WhatsApp'tan" : "") + " arıyor. Açayım mı, reddedeyim mi?";
        Announcer.get(c).ask(q, heard -> {
            try { if (restore > 1) am.setStreamVolume(AudioManager.STREAM_RING, restore, 0); } catch (Exception ignored) { }
            String said = decide(c, heard, number);
            if (!said.isEmpty()) {
                try { Hub.emit(Hub.event("call_done").put("from", name).put("text", said)); } catch (Exception ignored) { }
                Announcer.get(c).say(said, null);
            }
        });
    }

    /** What the user said → what was done ("" when nothing was decided). */
    static String decide(Context c, String heard, String number) {
        String h = heard == null ? "" : heard.toLowerCase(new Locale("tr"));
        if (h.isEmpty()) return "";
        if (h.matches("(?s).*(mesaj|meşgul|müsait değil|sonra ara).*")) return Phone.reject(c, number, Hub.callReply(c));
        if (h.matches("(?s).*(reddet|kapat|açma|hayır|istemiyorum|sustur).*")) return Phone.reject(c, number, "");
        if (h.matches("(?s).*(aç|cevapla|yanıtla|evet|tamam|olur|bağla).*")) return Phone.answer(c);
        return "";
    }

    static void ended(Context c) {
        Hub.callActive = false;
        current = "";
    }

    private CallFlow() { }
}
