package com.aether.alici;

import android.content.Context;
import android.os.Looper;

/**
 * Android switches an accessibility service OFF when its app process crashes. On cheap
 * projectors one failing background job (network, Gist, agent) used to take the whole
 * process, and with it the permission the user had just granted. A crash on a worker
 * thread is now recorded and that thread ends; the process — and the permission — stay.
 * Main-thread crashes still go to Android's handler (the UI cannot continue safely).
 */
final class CrashGuard {
    static final String KEY = "last_crash";
    private static volatile boolean installed;

    static void install(Context ctx) {
        if (installed) return;
        installed = true;
        final Context app = ctx.getApplicationContext() != null ? ctx.getApplicationContext() : ctx;
        final Thread.UncaughtExceptionHandler system = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            try {
                String where = error.getStackTrace().length > 0 ? error.getStackTrace()[0].toString() : "";
                ReceiverService.prefs(app).edit()
                        .putString(KEY, error.getClass().getSimpleName() + ": " + error.getMessage() + " @ " + where)
                        .putLong(KEY + "_time", System.currentTimeMillis())
                        .commit();
            } catch (Throwable ignored) { }
            if (thread == Looper.getMainLooper().getThread() && system != null) system.uncaughtException(thread, error);
        });
    }

    private CrashGuard() { }
}
