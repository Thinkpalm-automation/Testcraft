@echo off
REM Run as administrator
powershell -Command "Start-Process cmd -Verb RunAs -ArgumentList '/c cd %cd% && streamlit run app.py'" 