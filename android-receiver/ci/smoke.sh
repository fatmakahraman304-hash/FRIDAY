#!/usr/bin/env bash
# Runs on an Android TV emulator in CI: install the Alıcı, open its screens, check the
# accessibility self-heal and the FRIDAY home cover, and keep screenshots + logcat.
set -u
APK="${1:-out/friday-receiver-debug.apk}"
OUT="${2:-shots}"
mkdir -p "$OUT"
PKG=com.aether.alici.debug
A11Y="$PKG/com.aether.alici.RemoteAccessibility"
shot() { adb exec-out screencap -p > "$OUT/$1.png"; }
result() { echo "$1" | tee -a "$OUT/results.txt"; }

adb install -r "$APK" || { result "FAIL install"; exit 1; }
adb shell wm size | tee "$OUT/wm.txt"
adb shell am start -n "$PKG/com.aether.alici.MainActivity"; sleep 8; shot 01-alici

adb shell pm grant "$PKG" android.permission.WRITE_SECURE_SETTINGS && result "OK grant"
adb shell settings put secure enabled_accessibility_services "$A11Y"
adb shell settings put secure accessibility_enabled 1
sleep 6; shot 02-alici-a11y

# self-heal: Android (or a ROM) switches the service off → the Alıcı puts it back within seconds
adb shell settings delete secure enabled_accessibility_services
sleep 8
now=$(adb shell settings get secure enabled_accessibility_services | tr -d '\r')
[[ "$now" == *"$A11Y"* ]] && result "OK self-heal ($now)" || result "FAIL self-heal ($now)"

# FRIDAY home screen
adb shell am start -n "$PKG/com.aether.alici.HomeActivity" --ez friday_home true; sleep 6; shot 03-home
adb shell input keyevent 22; sleep 1; adb shell input keyevent 22; sleep 1; shot 04-home-focus
adb shell input keyevent 20; sleep 1; shot 05-home-row2

# the home key: the stock launcher comes up and FRIDAY's covers it
adb shell input keyevent 3; sleep 6; shot 06-after-home-key
top=$(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -d '\r')
[[ "$top" == *HomeActivity* ]] && result "OK home cover ($top)" || result "FAIL home cover ($top)"

# the phone's Wi-Fi remote path: real commands into the Alıcı over its local HTTP server
SECRET=$(adb shell run-as "$PKG" cat shared_prefs/alici.xml 2>/dev/null | sed -n 's/.*name="lan_secret">\([a-f0-9]*\)<.*/\1/p' | tr -d '\r')
if [ -n "$SECRET" ]; then
  # A cloud emulator is "offline" for seconds at a time: ask again before calling the Alıcı deaf. One that does not answer in a minute has failed.
  adb wait-for-device; adb forward tcp:18765 tcp:18765
  cmd() { curl -s -m 15 --retry 6 --retry-delay 3 --retry-all-errors --retry-max-time 60 "http://127.0.0.1:18765/$SECRET/cmd?op=$1&arg=$2&csrf=$SECRET"; echo; }
  r=$(cmd app ayarlar); echo "app ayarlar → $r" >> "$OUT/results.txt"
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 2; top=$(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -d '\r')
    [[ "$top" == *settings* ]] && break
  done
  shot 07-remote-settings
  [[ "$top" == *settings* ]] && result "OK remote opens Settings" || result "FAIL remote opens Settings ($r | $top)"
  r=$(cmd key back); echo "key back → $r" >> "$OUT/results.txt"; sleep 3
  r=$(cmd key volume_up); [[ "$r" == *Ses* ]] && result "OK remote volume ($r)" || result "FAIL remote volume ($r)"
  r=$(cmd search "lofi%20müzik"); echo "search → $r" >> "$OUT/results.txt"; sleep 6; shot 08-remote-search
  r=$(cmd key home); sleep 4; shot 09-after-remote-home
else
  result "FAIL no lan secret"
fi
adb shell am start -n "$PKG/com.aether.alici.MainActivity"; sleep 4; shot 10-alici-again

adb logcat -d > "$OUT/logcat-all.txt"
grep -E "FATAL EXCEPTION|AndroidRuntime|FRIDAY|alici" "$OUT/logcat-all.txt" | tail -400 > "$OUT/logcat.txt"
grep -q "FATAL EXCEPTION" "$OUT/logcat-all.txt" && result "FAIL crash in logcat" || result "OK no crash"
! grep -q FAIL "$OUT/results.txt"
