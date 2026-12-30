@echo off
cd /d "%~dp0backend"
set /p EMAIL=Admin email: 
set /p NAME=Full name: 
"%~dp0SocialAI\Scripts\python.exe" -m app.cli create-user --email %EMAIL% --name "%NAME%" --role admin
pause
