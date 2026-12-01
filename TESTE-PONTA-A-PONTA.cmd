@echo off
rem Com o sistema no ar (INICIAR-SEM-DOCKER.cmd), testa o fluxo completo pelo gateway
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul && (py -3 scripts\teste_ponta_a_ponta.py --sem-docker > resultado-ponta-a-ponta.txt 2>&1) || (python scripts\teste_ponta_a_ponta.py --sem-docker > resultado-ponta-a-ponta.txt 2>&1)
type resultado-ponta-a-ponta.txt
pause
