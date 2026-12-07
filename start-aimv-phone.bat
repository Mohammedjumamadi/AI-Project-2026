@echo off
rem تشغيل AI Media Verifier بوضع الهاتف: الموقع يستمع على الشبكة المحلية ليصل إليه تطبيق أندرويد
rem (يوقف التشغيل الحالي أولا لأن وضع الهاتف يحتاج إعادة ربط المنفذ)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-aimv.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-aimv.ps1" -Lan
pause
