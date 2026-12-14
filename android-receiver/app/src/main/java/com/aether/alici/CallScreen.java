package com.aether.alici;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioAttributes;
import android.media.Ringtone;
import android.media.RingtoneManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * The call screen: "FRIDAY arıyor" with why, over the lock screen, ringing and buzzing
 * for 45 seconds. Cevapla → FRIDAY opens and talks; Reddet → quiet (and she knows).
 * Not answered → a missed-call notification that opens FRIDAY with the reason.
 */
public class CallScreen extends Activity {
    static final long RING_MS = 45000;
    private final Handler main = new Handler(Looper.getMainLooper());
    private Ringtone tone;
    private Vibrator vib;
    private String reason = "", text = "";
    private boolean settled;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        CrashGuard.install(this);
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true); }
        else getWindow().addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        take(getIntent());
        if (settled) return;
        build();
        startRinging();
        main.postDelayed(this::missed, RING_MS);
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); take(i); }

    /** On screen: the banner of the same call would cover it (this screen rings; a missed call leaves its own note). */
    @Override protected void onResume() {
        super.onResume();
        if (!settled) Ring.stopRinging(this);
    }

    /** The notification's own Cevapla / Reddet buttons come here too. */
    private void take(Intent i) {
        if (i == null) return;
        if (i.getStringExtra("reason") != null) reason = i.getStringExtra("reason");
        if (i.getStringExtra("text") != null) text = i.getStringExtra("text");
        if (i.getBooleanExtra("answer", false)) answer();
        else if (i.getBooleanExtra("decline", false)) decline();
    }

    private void build() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setBackgroundColor(Color.rgb(7, 6, 26));
        int pad = dp(28);
        root.setPadding(pad, dp(110), pad, dp(60));

        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.friday_logo);
        root.addView(logo, new LinearLayout.LayoutParams(dp(132), dp(132)));

        TextView who = new TextView(this);
        who.setText("FRIDAY arıyor");
        who.setTextColor(Color.rgb(205, 180, 255));
        who.setTextSize(30); who.setTypeface(Typeface.DEFAULT_BOLD);
        who.setGravity(Gravity.CENTER);
        who.setPadding(0, dp(28), 0, dp(10));
        root.addView(who);

        TextView why = new TextView(this);
        why.setText(reason);
        why.setTextColor(Color.rgb(241, 235, 255));
        why.setTextSize(18);
        why.setGravity(Gravity.CENTER);
        root.addView(why);

        View space = new View(this);
        root.addView(space, new LinearLayout.LayoutParams(1, 0, 1f));

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);
        row.addView(button("Reddet", Color.rgb(255, 79, 123), v -> decline()));
        View gap = new View(this);
        row.addView(gap, new LinearLayout.LayoutParams(dp(24), 1));
        row.addView(button("Cevapla", Color.rgb(75, 210, 170), v -> answer()));
        root.addView(row, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        setContentView(root);
    }

    private Button button(String label, int color, View.OnClickListener click) {
        Button bt = new Button(this);
        bt.setText(label);
        bt.setTextColor(Color.WHITE);
        bt.setTextSize(17);
        bt.setAllCaps(false);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color); bg.setCornerRadius(dp(40));
        bt.setBackground(bg);
        bt.setOnClickListener(click);
        bt.setLayoutParams(new LinearLayout.LayoutParams(0, dp(64), 1f));       // two equal halves: never off the screen
        return bt;
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private void startRinging() {
        try {
            tone = RingtoneManager.getRingtone(this, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE));
            if (tone != null) {
                tone.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
                if (Build.VERSION.SDK_INT >= 28) tone.setLooping(true);
                tone.play();
            }
        } catch (Exception ignored) { }
        try {
            vib = (Vibrator) getSystemService(VIBRATOR_SERVICE);
            long[] pattern = {0, 800, 700};
            if (vib != null) {
                if (Build.VERSION.SDK_INT >= 26) vib.vibrate(VibrationEffect.createWaveform(pattern, 0)); else vib.vibrate(pattern, 0);
            }
        } catch (Exception ignored) { }
    }

    private void stopRinging() {
        main.removeCallbacksAndMessages(null);
        try { if (tone != null) tone.stop(); } catch (Exception ignored) { }
        try { if (vib != null) vib.cancel(); } catch (Exception ignored) { }
        Ring.stopRinging(this);
    }

    private void answer() {
        if (settled) return;
        settled = true;
        stopRinging();
        startActivity(new Intent(this, FridayActivity.class)
                .putExtra(FridayActivity.CALL_REASON, reason).putExtra(FridayActivity.CALL_TEXT, text)
                .putExtra(FridayActivity.LISTEN, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT));
        finish();
    }

    private void decline() {
        if (settled) return;
        settled = true;
        stopRinging();
        try { Hub.emit(Hub.event("ring_declined").put("reason", reason)); } catch (Exception ignored) { }
        finish();
    }

    private void missed() {
        if (settled) return;
        settled = true;
        stopRinging();
        Ring.missed(this, reason, text);
        try { Hub.emit(Hub.event("ring_missed").put("reason", reason)); } catch (Exception ignored) { }
        finish();
    }

    @Override public void onBackPressed() { decline(); }

    @Override protected void onDestroy() {
        if (!settled) { settled = true; stopRinging(); }
        super.onDestroy();
    }

}
