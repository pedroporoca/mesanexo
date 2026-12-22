@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "config.ini" (
    echo [ERRO] Crie primeiro o arquivo config.ini com o servidor_url e token do painel MesaNexo.
    pause
    exit /b 1
)

set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "ATALHO=%STARTUP%\MesaNexo-AgenteImpressao.lnk"
set "ALVO=%~dp0iniciar_silencioso.vbs"

powershell -NoProfile -Command "$s = (New-Object -COM WScript.Shell).CreateShortcut('%ATALHO%'); $s.TargetPath = '%ALVO%'; $s.WorkingDirectory = '%~dp0'; $s.Save()"

echo [OK] Inicializacao automatica instalada em:
echo      %ATALHO%
echo.
echo Iniciando o agente em segundo plano agora...
wscript.exe "%ALVO%"
echo.
echo Pronto! O agente ja esta rodando invisivel e iniciara automaticamente ao ligar o Windows.
echo Acompanhe o status verde (Online) na tela "Impressora" do MesaNexo.
echo.
pause
