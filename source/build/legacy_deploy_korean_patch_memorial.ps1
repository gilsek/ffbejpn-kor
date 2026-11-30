# ==============================================================================
# FFBE Memorial Edition - Korean Integrated Patch One-Click Deploy Script
# Run this script after launching LDPlayer (Android emulator).
# ==============================================================================

$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  FFBE Memorial Edition Korean Localization Deployer     " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Connect to LDPlayer
Write-Host "`n[1/4] Connecting to LDPlayer (127.0.0.1:5555)..." -ForegroundColor Yellow
adb connect 127.0.0.1:5555

$devices = adb devices
if ($devices -notmatch "127.0.0.1:5555\s+device") {
    Write-Host "[ERROR] LDPlayer is not connected or unauthorized." -ForegroundColor Red
    Write-Host "Please make sure LDPlayer is running and USB debugging is enabled." -ForegroundColor Red
    exit 1
}
Write-Host "Connected successfully!" -ForegroundColor Green

# 2. Install final integrated APK
$apkPath = "$PSScriptRoot\artifacts\korean-packaged\ffbe-korean-memorial-final.apk"
Write-Host "`n[2/4] Installing final integrated APK (Font + UI Sprites + libgame.so)..." -ForegroundColor Yellow
Write-Host "Target: $apkPath"
adb install -r "$apkPath"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] APK installation failed." -ForegroundColor Red
    exit 1
}
Write-Host "APK installed successfully!" -ForegroundColor Green

# 3. Deploy Korean UI text data (Ver265_0ThfQQWd.dat)
$datPath = "$PSScriptRoot\artifacts\korean-packaged\Ver265_0ThfQQWd.dat"
Write-Host "`n[3/4] Deploying Korean UI text data..." -ForegroundColor Yellow

$pkg = "com.exvius.memorial.korean"
# Target paths inside app files and external storage
adb root | Out-Null
adb shell "mkdir -p /data/data/$pkg/files/data/native/localized_texts/en/"
adb push "$datPath" "/data/data/$pkg/files/data/native/localized_texts/en/Ver265_0ThfQQWd.dat"
adb push "$datPath" "/data/data/$pkg/files/data/native/localized_texts/en/Ver264_0ThfQQWd.dat"
adb shell "chmod 666 /data/data/$pkg/files/data/native/localized_texts/en/Ver26*.dat"

# Also push to sdcard if directory exists
adb shell "if [ -d /sdcard/Android/data/$pkg/files/data/native/localized_texts/en ]; then cp /data/data/$pkg/files/data/native/localized_texts/en/Ver26*.dat /sdcard/Android/data/$pkg/files/data/native/localized_texts/en/; fi"

Write-Host "UI text data deployed successfully!" -ForegroundColor Green

# 4. Summary & Launch instructions
Write-Host "`n[4/4] Restarting FFBE app..." -ForegroundColor Yellow
adb shell "am force-stop $pkg"
adb shell "monkey -p $pkg -c android.intent.category.LAUNCHER 1" | Out-Null

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  [DEPLOY COMPLETED SUCCESSFULLY]                         " -ForegroundColor Green
Write-Host "  - 205 Official Korean UI Sprites Applied                " -ForegroundColor Green
Write-Host "  - 5,630 Korean UI Text Rows Applied                     " -ForegroundColor Green
Write-Host "  - Binggrae Samanco Bold Font Integrated                 " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
