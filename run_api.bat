@echo off
cd /d "%~dp0backend"
"%~dp0SocialAI\Scripts\python.exe" -m uvicorn app.main:app --reload --port 8000
pause
