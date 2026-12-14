#!/usr/bin/env bash
# Runs on an Android PHONE emulator in CI: install the app, open FRIDAY (the same page as
# every device, inside the app), check that her background service runs, that a real
# incoming call (the emulator's GSM line) is noticed without a crash, that the
# notification listener connects, and keep screenshots + logcat.
set -u
APK="${1:-out/friday-receiver-debug.apk}"
OUT="${2:-phone-shots}"
mkdir -p "$OUT"
PKG=com.aether.alici.debug
shot() { adb exec-out screencap -p > "$OUT/$1.png"; }
result() { echo "$1" | tee -a "$OUT/results.txt"; }

adb install -r "$APK" || { result "FAIL install"; exit 1; }
for p in RECORD_AUDIO CALL_PHONE ANSWER_PHONE_CALLS READ_PHONE_STATE READ_CONTACTS READ_CALL_LOG SEND_SMS CAMERA; do
  adb shell pm grant "$PKG" "android.permission.$p" 2>/dev/null || true
done
adb shell cmd notification allow_listener "$PKG/com.aether.alici.Notifs" && result "OK notification access"

adb shell am start -n "$PKG/com.aether.alici.FridayActivity"; sleep 25; shot 01-friday
pid=$(adb shell pidof "$PKG" | tr -d '\r')
[ -n "$pid" ] && result "OK app running ($pid)" || result "FAIL app not running"
top=$(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -d '\r')
[[ "$top" == *FridayActivity* ]] && result "OK FRIDAY in front" || result "FAIL FRIDAY not in front ($top)"
svc=$(adb shell dumpsys activity services "$PKG" | tr -d '\r')
[[ "$svc" == *PhoneService* ]] && result "OK background service" || result "FAIL no background service"
[[ "$svc" == *Notifs* ]] && result "OK notification listener bound" || result "WARN notification listener not listed"

# the page has loaded and found the phone bridge (the page title is set by the FRIDAY page)
title=$(adb shell dumpsys activity top | grep -m1 -i "FRIDAY" | tr -d '\r')
echo "top: $title" >> "$OUT/results.txt"

# a notification from another app: read without a crash
adb shell cmd notification post -S bigtext -t "Annem" smoke "Geliyor musun?" >/dev/null 2>&1; sleep 3

# another app in front: FRIDAY keeps running behind it
adb shell am start -a android.settings.SETTINGS; sleep 5; shot 02-settings-front
pid2=$(adb shell pidof "$PKG" | tr -d '\r')
[ -n "$pid2" ] && result "OK still running behind another app" || result "FAIL stopped behind another app"

# a real incoming call on the emulator's phone line: FRIDAY notices it (announces, listens) without a crash
adb emu gsm call 5551234; sleep 12; shot 03-ringing
adb emu gsm cancel 5551234; sleep 4
pid3=$(adb shell pidof "$PKG" | tr -d '\r')
[ -n "$pid3" ] && result "OK incoming call handled, still running" || result "FAIL stopped on an incoming call"

# "FRIDAY arıyor": the call screen rings, then is declined with the back key
adb shell am start -n "$PKG/com.aether.alici.FridayActivity" --es friday_ring_test "Test araması"; sleep 6; shot 04-friday-calling
top=$(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -d '\r')
[[ "$top" == *CallScreen* ]] && result "OK FRIDAY call screen rings" || result "FAIL no call screen ($top)"
adb shell input keyevent 4; sleep 3
top=$(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -d '\r')
[[ "$top" != *CallScreen* ]] && result "OK call declined" || result "FAIL call screen stayed ($top)"

# back to FRIDAY from the launcher icon
adb shell am start -n "$PKG/com.aether.alici.FridayActivity"; sleep 6; shot 05-friday-again

adb logcat -d > "$OUT/logcat-all.txt"
grep -E "FATAL EXCEPTION|AndroidRuntime|FRIDAY|alici|vosk|chromium" "$OUT/logcat-all.txt" | tail -400 > "$OUT/logcat.txt"
grep -A20 "FATAL EXCEPTION" "$OUT/logcat-all.txt" | grep -q "com.aether.alici" && result "FAIL crash in logcat" || result "OK no crash"
! grep -q FAIL "$OUT/results.txt"
