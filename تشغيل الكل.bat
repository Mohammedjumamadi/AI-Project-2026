@echo off
rem AI Media Verifier: platform + Windows app + Android emulator in one click
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0apps\run-all.ps1"
pause
