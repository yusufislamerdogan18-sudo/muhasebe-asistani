@echo off
rem Muhasebe Kayit Asistani'ni tarayicida acar. Cift tiklayarak calistirin.
cd /d "%~dp0"
.venv\Scripts\python.exe -m streamlit run app.py
