@echo off
chcp 65001 >nul
title Jarvis
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Avval install.bat ni ishga tushiring.
  pause
  exit /b 1
)
if not exist data mkdir data

rem --- Faqat BITTA nusxa ishlaydi ---
rem Yorliq ikki marta bosilsa, ikkinchi nusxa birinchisini to'xtatib, ikkalasi tinimsiz qayta ishga tushib
rem yotardi (2026-11-23: bir kunda 15 mingdan ortiq). Endi birinchi nusxa data\start.lock faylini band qilib
rem turadi; fayl band bo'lsa, ikkinchi nusxa faqat Jarvis oynasini ochadi va yopiladi.
9>&2 2>nul ( call :ishla 8>"data\start.lock" ) || goto ishlayapti
exit /b 0

:ishlayapti
echo.
echo  Jarvis allaqachon ishlab turibdi - oynasi ochilmoqda...
.venv\Scripts\python.exe -m jarvis.oyna
if errorlevel 1 timeout /t 15 >nul
exit /b 0

:ishla
:loop
.venv\Scripts\python.exe -m jarvis 2>&9
echo.
echo [%date% %time%] Jarvis to'xtadi, 10 soniyadan keyin qayta ishga tushadi...
echo [%date% %time%] Jarvis to'xtadi, qayta ishga tushirildi >> jarvis-restart.log
timeout /t 10 /nobreak >nul
goto loop
