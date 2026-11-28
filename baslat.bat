@echo off
rem Muhasebe Kayit Asistani'ni baslatir ve tarayicida acar. Cift tiklayarak calistirin.
rem Kapatmak icin bu pencereyi kapatin.
cd /d "%~dp0"

rem Uygulama zaten aciksa yalnizca tarayiciyi ac
netstat -ano | findstr /R /C:":8501 .*LISTENING" >nul
if %errorlevel%==0 (
    echo Uygulama zaten acik, tarayicida aciliyor...
    start "" http://localhost:8501
    timeout /t 3 /nobreak >nul
    exit /b
)

echo Muhasebe Kayit Asistani baslatiliyor...
start "" cmd /c "timeout /t 5 /nobreak >nul & start http://localhost:8501"
.venv\Scripts\python.exe -m streamlit run app.py
pause
