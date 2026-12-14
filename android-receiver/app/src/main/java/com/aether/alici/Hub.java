package com.aether.alici;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

/**
 * What FRIDAY's phone parts share: whether her screen is in front, whether her web
 * brain has the microphone, the last look at the screen, the user's phone settings,
 * and the line that carries events (a call, a message, a finished job) to the brain.
 *
 * The brain is the same FRIDAY page every device runs (web/app.js + web/android.js):
 * the same memory, conversation and tasks as the laptop and the other devices.
 */
final class Hub {
    interface Sink { boolean emit(JSONObject event); }

    /** FridayActivity is on screen. */
    static volatile boolean uiVisible;
    /** The brain is listening or talking (its own microphone is open). */
    static volatile boolean webMic;
    /** A phone call is ringing or going on: the wake word stays off. */
    static volatile boolean callActive;
    /** "FRIDAY" was heard / Konuş pressed: the page opens its microphone as soon as it is ready. */
    static volatile boolean listenPending;
    /** The user answered "FRIDAY arıyor": why she called, for the page to say (JSON, or null). */
    static volatile String answeredCall;
    /** Set by FridayActivity while its page is alive (even when it is not in front). */
    static volatile Sink sink;

    // the screen as it was when the user called FRIDAY (before her own screen covered it)
    static volatile String lastShot;
    static volatile String lastShotText = "";
    static volatile long lastShotAt;

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("friday_phone", Context.MODE_PRIVATE); }

    static boolean wake(Context c) { return prefs(c).getBoolean("wake", true); }
    static boolean announceCalls(Context c) { return prefs(c).getBoolean("calls", true); }
    static boolean readMessages(Context c) { return prefs(c).getBoolean("messages", false); }
    static String callReply(Context c) {
        return prefs(c).getString("call_reply", "Şu an müsait değilim, sonra arayacağım.");
    }

    /** Tell the brain; false when FRIDAY's page is not running (the caller then speaks itself). */
    static boolean emit(JSONObject event) {
        Sink s = sink;
        if (s == null) return false;
        try { return s.emit(event); } catch (Exception e) { return false; }
    }

    static JSONObject event(String type) {
        try { return new JSONObject().put("type", type).put("ts", System.currentTimeMillis()); }
        catch (Exception e) { return new JSONObject(); }
    }

    private Hub() { }
}
