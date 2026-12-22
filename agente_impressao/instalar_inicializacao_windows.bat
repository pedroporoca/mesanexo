@echo off
chcp 65001 >nul
cd /d "%~dp0"

python agente.py --instalar-windows
if errorlevel 1 (
    echo.
    echo [ERRO] Nao foi possivel concluir a instalacao. Verifique a mensagem acima.
)
echo.
pause
