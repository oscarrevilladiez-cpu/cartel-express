@echo off
title Cartel Express
cd /d "%~dp0"
set "PY="

rem 1) Lanzador "py" de Windows
py -3 --version >nul 2>&1 && set "PY=py -3"

rem 2) "python" normal (si no es el aviso de la Microsoft Store)
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)

rem 3) Carpetas habituales de instalacion
if not defined PY (
  for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "C:\Program Files\Python3*" "C:\Python3*") do (
    if exist "%%~D\python.exe" set "PY="%%~D\python.exe""
  )
)

if not defined PY (
  echo.
  echo  =====================================================
  echo   No encuentro Python en este ordenador.
  echo   Instalalo desde python.org/downloads
  echo   y marca la casilla "Add python.exe to PATH".
  echo  =====================================================
  echo.
  pause
  exit /b
)

echo Python encontrado:
%PY% --version
echo.
echo Comprobando lo necesario (la primera vez tarda un poco)...
%PY% -m pip install --quiet --disable-pip-version-check flask pillow waitress
echo.
%PY% cartel_express.py
pause
