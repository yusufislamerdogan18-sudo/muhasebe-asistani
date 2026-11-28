@echo off
rem Muhasebe Kayit Asistani'ni baslatir ve tarayicida acar. Cift tiklayarak calistirin.
rem Kapatmak icin bu pencereyi kapatin.
cd /d "%~dp0"
echo Muhasebe Kayit Asistani baslatiliyor...
start "" cmd /c "timeout /t 5 /nobreak >nul & start http://localhost:8501"
.venv\Scripts\python.exe -m streamlit run app.py
pause
