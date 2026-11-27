@echo off
setlocal
cd /d "%~dp0"
echo.
echo SCM - Sistema de asistencia
echo.
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto error
)
echo Abri http://127.0.0.1:8000 en tu navegador.
echo Mantene esta ventana abierta. Para detener, presiona Ctrl+C.
echo.
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto error
exit /b 0
:error
echo.
echo No se pudo iniciar. Revisa el mensaje anterior y que Python 3.10 o superior este instalado.
pause
exit /b 1
