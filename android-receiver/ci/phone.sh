#!/usr/bin/env bash
# The Alıcı on an ordinary phone (the one taken along to another house): its short screen, linking, listening, and nothing open on the network.
set -u
APK="${1:-out/friday-receiver-debug.apk}"; OUT="${2:-shots}"; mkdir -p "$OUT"
PKG=com.friday.alici.debug
result() { echo "$1" | tee -a "$OUT/phone.txt"; }
screen() { adb shell uiautomator dump /sdcard/s.xml >/dev/null 2>&1; adb shell cat /sdcard/s.xml | tr -d '\r'; }
adb install -r "$APK" || { result "FAIL install"; exit 1; }
adb shell am start -n "$PKG/com.friday.alici.MainActivity"; sleep 8
adb exec-out screencap -p > "$OUT/11-phone.png"
s=$(screen)
[[ "$s" == *"TAŞINAN TELEFON"* && "$s" == *"Pil kısıtlamasını"* && "$s" != *"Geliştirici ayarlarını"* ]] && result "OK phone screen" || result "FAIL phone screen ($(echo "$s" | grep -o 'text="[^"]*"' | head -12 | tr '\n' ' '))"
# a link that is well-formed and belongs to nobody
code=$(printf '{"t":"ghp_%036d","i":"%032d"}' 0 0 | base64 -w0 | tr '+/' '-_' | tr -d '=')
adb shell am start -a android.intent.action.VIEW -d "fridayalici://setup?s=$code" "$PKG"; sleep 4
box=$(screen | grep -oi 'text="Bağlan"[^>]*bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -o '\[.*' | tr '[],' '   ')
if [ -n "$box" ]; then read -r a b c d _ <<< "${box%\"}"; adb shell input tap $(((a + c) / 2)) $(((b + d) / 2)); sleep 12; else result "FAIL no confirm button"; fi
adb exec-out screencap -p > "$OUT/12-phone-linked.png"
[[ "$(screen)" == *"Bağlantı: kurulu"* ]] && result "OK linked" || result "FAIL linked"
[[ "$(adb shell dumpsys activity services $PKG)" == *ReceiverService* ]] && result "OK listening" || result "FAIL not listening"
[[ "$(adb shell dumpsys power)" == *friday:arac* ]] && result "OK stays awake" || result "FAIL no wake lock"
adb shell cat /proc/net/tcp /proc/net/tcp6 | grep -qi ':494D .* 0A ' && result "FAIL local page open" || result "OK no local page"
adb logcat -d | grep -q "FATAL EXCEPTION" && { adb logcat -d | grep -A12 "FATAL EXCEPTION" | head -30; result "FAIL crash"; } || result "OK no crash"
! grep -q FAIL "$OUT/phone.txt"
