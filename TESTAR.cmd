@echo off
rem Roda os testes de todos os servicos e salva o resultado em resultado-testes.txt
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul && (py -3 scripts\rodar_local.py testes > resultado-testes.txt 2>&1) || (python scripts\rodar_local.py testes > resultado-testes.txt 2>&1)
type resultado-testes.txt
pause
