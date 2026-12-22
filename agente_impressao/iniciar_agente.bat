@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ====================================================
echo   Agente de Impressao MesaNexo (Windows / Elgin i7)
echo ====================================================
echo.
if not exist "config.ini" (
    echo [ERRO] Arquivo config.ini nao encontrado!
    echo Copie config.ini.example para config.ini e cole o token do painel MesaNexo.
    echo.
    pause
    exit /b 1
)
python agente.py
pause
