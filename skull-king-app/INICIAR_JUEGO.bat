@echo off
title Skull King - Servidor Portatil
color 0E
echo =======================================================
echo 🏴‍☠️ INICIANDO SERVIDOR PORTATIL DE SKULL KING
echo =======================================================
echo.
start /b python server.py
timeout /t 2 >nul
start http://localhost:3000/host.html
echo.
echo Servidor en ejecucion. Abre la pantalla del Host en tu navegador.
echo Para cerrar el servidor, simplemente cierra esta ventana.
echo =======================================================
pause
