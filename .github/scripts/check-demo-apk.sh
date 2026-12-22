#!/usr/bin/env bash
# Installs the demo APK on the running emulator, opens it and checks that it stays open.
set -euo pipefail
APP=org.smartnutri.smartnutri_app

adb install -r Smart-Nutrition-Demo.apk
adb logcat -c
adb shell am start -W -n "$APP/.MainActivity"
sleep 25

adb shell pidof "$APP"
if adb logcat -d | grep -E "FATAL EXCEPTION|E/flutter"; then
  echo "The app reported an error."
  exit 1
fi

# Print the text on screen, to show that the first page was drawn.
adb shell uiautomator dump /sdcard/screen.xml
adb shell cat /sdcard/screen.xml | tee screen.xml | grep -oE '(text|content-desc)="[^"]+"' | sort -u | head -40
grep -q "$APP" screen.xml
