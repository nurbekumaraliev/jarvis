@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  Jarvis o'rnatilmoqda...
echo.
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || (echo Python topilmadi. python.org dan Python 3.12 o'rnating. & pause & exit /b 1)
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt || (echo O'rnatishda xato. & pause & exit /b 1)
echo  Qo'shimcha imkoniyatlar o'rnatilmoqda (bir necha daqiqa)...
.venv\Scripts\python.exe -m pip install -r requirements-extra.txt || echo  Ba'zi qo'shimchalar o'rnatilmadi - Jarvis baribir ishlaydi.
if not exist .env copy .env.example .env >nul
.venv\Scripts\python.exe -m jarvis.shortcut
echo.
echo  Tayyor! Endi start.bat ni ishga tushiring.
echo  Birinchi ochilishda Jarvis uchun o'z parolingizni o'ylab topasiz.
echo.
pause
