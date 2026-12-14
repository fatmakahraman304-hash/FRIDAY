package com.aether.alici;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.telephony.PhoneStateListener;
import android.telephony.TelephonyManager;

/**
 * FRIDAY in the background on the phone: hears "FRIDAY" (Wake), says who is calling
 * and takes the answer (CallFlow), and keeps her page alive so the brain can finish
 * a job and speak while another app is in front. Android shows its "FRIDAY arka planda"
 * notification while this runs; its "Konuş" button opens FRIDAY listening.
 */
public class PhoneService extends Service {
    static volatile PhoneService instance;
    private final Handler main = new Handler(Looper.getMainLooper());
    private Wake wake;
    private PhoneStateListener calls;
    private volatile boolean running;

    static void start(Context c) {
        Intent i = new Intent(c, PhoneService.class);
        try {
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
        } catch (Exception ignored) { }
    }

    static String wakeStatus() {
        PhoneService s = instance;
        return s == null ? "FRIDAY arka plan hizmeti kapalı" : Wake.status;
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        CrashGuard.install(this);
        instance = this;
        foreground();            // every start: from FRIDAY's own screen this also gives the microphone
        if (!running) {
            running = true;
            if (wake == null) wake = new Wake(this, this::woken);
            watchCalls();
            main.post(tick);
        }
        return START_STICKY;
    }

    private void foreground() {
        if (Build.VERSION.SDK_INT < 26) return;
        try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel("friday", "FRIDAY arka planda", NotificationManager.IMPORTANCE_LOW));
            int f = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
            PendingIntent open = PendingIntent.getActivity(this, 1, new Intent(this, FridayActivity.class), f);
            PendingIntent talk = PendingIntent.getActivity(this, 2,
                    new Intent(this, FridayActivity.class).putExtra(FridayActivity.LISTEN, true)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP), f);
            Notification n = new Notification.Builder(this, "friday")
                    .setContentTitle("FRIDAY arka planda")
                    .setContentText(Hub.wake(this) ? "'FRIDAY' de ya da Konuş'a dokun" : "Konuşmak için dokun")
                    .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                    .setContentIntent(open)
                    .addAction(new Notification.Action.Builder(null, "Konuş", talk).build())
                    .setOngoing(true).build();
            startForeground(2, n);
        } catch (Exception e) {
            ReceiverService.prefs(this).edit().putString(CrashGuard.KEY, "FRIDAY bildirimi: " + e.getClass().getSimpleName()).apply();
        }
    }

    /** Every second: listen for the wake word only when nothing else uses the microphone. */
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!running) return;
            try {
                boolean want = Hub.wake(PhoneService.this) && !Hub.uiVisible && !Hub.webMic && !Hub.callActive && !Announcer.busy;
                if (want && !wake.listening()) wake.start();
                else if (!want && wake.listening()) wake.stop();
                if (!Hub.wake(PhoneService.this)) Wake.status = "kapalı (ayarlardan açılır)";
            } catch (Exception ignored) { }
            main.postDelayed(this, 1000);
        }
    };

    /** "FRIDAY": remember the screen as it is, buzz once, and open FRIDAY listening. */
    private void woken() {
        main.post(() -> {
            if (wake != null) wake.stop();
            Hub.webMic = true;               // until her page takes the microphone (it tells us when it lets go)
            new Thread(() -> {
                RemoteAccessibility a = RemoteAccessibility.instance;
                if (a != null) {
                    String shot = a.screenshotJpeg();
                    if (shot != null) {
                        Hub.lastShot = shot; Hub.lastShotAt = System.currentTimeMillis();
                        Hub.lastShotText = a.screenText(3000);
                    }
                }
            }, "friday-wake-shot").start();
            try {
                Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v != null) {
                    if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(60, 200)); else v.vibrate(60);
                }
            } catch (Exception ignored) { }
            Intent i = new Intent(this, FridayActivity.class).putExtra(FridayActivity.LISTEN, true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
            try { new DeviceOps(this).launcher().startActivity(i); }
            catch (Exception e) { Hub.webMic = false; }
            // safety: if her page never took over, listen again after a while
            main.postDelayed(() -> { if (!Hub.uiVisible) Hub.webMic = false; }, 20000);
        });
    }

    @SuppressWarnings("deprecation")
    private void watchCalls() {
        if (calls != null) return;
        try {
            TelephonyManager tm = (TelephonyManager) getSystemService(TELEPHONY_SERVICE);
            if (tm == null || !Phone.has(this, android.Manifest.permission.READ_PHONE_STATE)) return;
            calls = new PhoneStateListener() {
                @Override public void onCallStateChanged(int state, String number) {
                    if (state == TelephonyManager.CALL_STATE_RINGING) {
                        String n = number == null ? "" : number;
                        CallFlow.incoming(PhoneService.this, Phone.nameFor(PhoneService.this, n), n, false);
                    } else if (state == TelephonyManager.CALL_STATE_OFFHOOK) {
                        Hub.callActive = true;
                    } else {
                        CallFlow.ended(PhoneService.this);
                    }
                }
            };
            tm.listen(calls, PhoneStateListener.LISTEN_CALL_STATE);
        } catch (Exception ignored) { calls = null; }
    }

    /** Permissions changed (FRIDAY's screen asked for them): pick up what is now allowed. */
    static void refresh(Context c) {
        PhoneService s = instance;
        if (s == null) { start(c); return; }
        s.main.post(() -> { s.watchCalls(); s.foreground(); });
    }

    @Override public void onDestroy() {
        running = false;
        main.removeCallbacks(tick);
        if (wake != null) wake.stop();
        try {
            TelephonyManager tm = (TelephonyManager) getSystemService(TELEPHONY_SERVICE);
            if (calls != null && tm != null) tm.listen(calls, PhoneStateListener.LISTEN_NONE);
        } catch (Exception ignored) { }
        if (instance == this) instance = null;
        super.onDestroy();
    }
}
