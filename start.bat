@echo off
pip install -r requirements.txt

REM Clear cache only on initial start
rd /s /q "%USERPROFILE%\.streamlit\cache" 2>nul

REM Start the application
python watch_app.py 