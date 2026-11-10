@echo off
cd /d "%~dp0"
py -3 tw1gss.py
if errorlevel 1 pause
