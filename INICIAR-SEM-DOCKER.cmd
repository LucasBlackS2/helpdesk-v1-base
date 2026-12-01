@echo off
rem Roda o HelpDesk sem Docker (gateway em http://localhost:8000)
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul && (py -3 scripts\rodar_local.py) || (python scripts\rodar_local.py)
pause
