@echo off
REM Check if running in PowerShell
where /q powershell
if %ERRORLEVEL% EQU 0 (
    powershell -Command "Remove-Item -Path \"$env:USERPROFILE\.streamlit\cache\" -Recurse -Force"
) else (
    rd /s /q "%USERPROFILE%\.streamlit\cache"
)

REM Start the application
python watch_app.py 