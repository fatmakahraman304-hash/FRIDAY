package com.aether.alici;

import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;

import java.util.ArrayList;
import java.util.Locale;

/**
 * FRIDAY's short voice when her page is not open: "Annen arıyor, açayım mı?" and one
 * answer heard back ("aç", "reddet", "mesaj at"). Everything runs on the main thread,
 * as Android's speech classes require.
 */
final class Announcer {
    interface Heard { void heard(String text); }

    private static Announcer one;
    private final Context ctx;
    private final Handler main = new Handler(Looper.getMainLooper());
    private TextToSpeech tts;
    private boolean ready;
    static volatile boolean busy;

    static synchronized Announcer get(Context c) {
        if (one == null) one = new Announcer(c.getApplicationContext());
        return one;
    }

    private Announcer(Context c) {
        ctx = c;
        main.post(() -> tts = new TextToSpeech(ctx, status -> {
            if (status == TextToSpeech.SUCCESS) {
                tts.setLanguage(new Locale("tr", "TR"));
                ready = true;
            }
        }));
    }

    /** The phone's speech engine is up and speaks Turkish. */
    boolean turkishReady() {
        try { return ready && tts != null && tts.isLanguageAvailable(new Locale("tr", "TR")) >= TextToSpeech.LANG_AVAILABLE; }
        catch (Exception e) { return false; }
    }

    /** Speak; `then` runs (on the main thread) when done — also when speech is unavailable. */
    void say(String text, Runnable then) {
        main.post(() -> {
            if (tts == null || !ready) {                     // the engine is still starting: once, a little later
                main.postDelayed(() -> speakNow(text, then), 1200);
                return;
            }
            speakNow(text, then);
        });
    }

    private void speakNow(String text, Runnable then) {
        if (tts == null || !ready) { if (then != null) then.run(); return; }
        busy = true;
        String id = "f" + System.nanoTime();
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String u) { }
            @Override public void onDone(String u) { busy = false; if (then != null) main.post(then); }
            @Override public void onError(String u) { busy = false; if (then != null) main.post(then); }
        });
        Bundle p = new Bundle();
        p.putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, AudioManager.STREAM_MUSIC);
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, p, id);
    }

    /** Ask, then listen once (about 6 seconds). `heard` gets "" when nothing was understood. */
    void ask(String question, Heard heard) {
        say(question, () -> listen(heard));
    }

    void listen(Heard heard) {
        main.post(() -> {
            if (!SpeechRecognizer.isRecognitionAvailable(ctx)
                    || !Phone.has(ctx, android.Manifest.permission.RECORD_AUDIO)) { heard.heard(""); return; }
            busy = true;
            SpeechRecognizer sr = SpeechRecognizer.createSpeechRecognizer(ctx);
            final boolean[] done = {false};
            Runnable finish = () -> { };
            sr.setRecognitionListener(new RecognitionListener() {
                void end(String text) {
                    if (done[0]) return;
                    done[0] = true; busy = false;
                    try { sr.destroy(); } catch (Exception ignored) { }
                    heard.heard(text == null ? "" : text);
                }
                @Override public void onResults(Bundle r) {
                    ArrayList<String> l = r.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    end(l == null || l.isEmpty() ? "" : String.join(" | ", l));
                }
                @Override public void onError(int e) { end(""); }
                @Override public void onReadyForSpeech(Bundle b) { }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float v) { }
                @Override public void onBufferReceived(byte[] b) { }
                @Override public void onEndOfSpeech() { }
                @Override public void onPartialResults(Bundle b) { }
                @Override public void onEvent(int t, Bundle b) { }
            });
            Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "tr-TR")
                    .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3);
            sr.startListening(i);
            main.postDelayed(() -> { if (!done[0]) try { sr.stopListening(); } catch (Exception ignored) { } }, 7000);
            main.postDelayed(() -> {
                if (!done[0]) { done[0] = true; busy = false; try { sr.destroy(); } catch (Exception ignored) { } heard.heard(""); }
            }, 10000);
        });
    }
}
