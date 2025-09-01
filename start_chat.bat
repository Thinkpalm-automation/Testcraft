@echo off
REM Install required packages
pip install streamlit openai python-dotenv pyyaml

REM Create required directories if they don't exist
mkdir chatbot\config 2>nul
mkdir chatbot\core 2>nul
mkdir chatbot\ui 2>nul
mkdir chatbot\utils 2>nul

REM Copy necessary files
copy ai_client.py chatbot\core\ai_client.py 2>nul
copy config.yaml chatbot\config\config.yaml 2>nul

REM Run the PowerShell script with full path
powershell.exe -ExecutionPolicy Bypass -NoProfile -File "%~dp0start_chat.ps1" 