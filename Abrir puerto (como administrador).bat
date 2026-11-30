@echo off
title Abrir puerto Cartel Express
net session >nul 2>&1
if errorlevel 1 (
  echo.
  echo  Este archivo hay que abrirlo con boton derecho - Ejecutar como administrador
  echo.
  pause
  exit /b
)
netsh advfirewall firewall delete rule name="Cierre Express" >nul 2>&1
netsh advfirewall firewall delete rule name="Cartel Express" >nul 2>&1
netsh advfirewall firewall add rule name="Cartel Express" dir=in action=allow protocol=TCP localport=5080 profile=any
echo.
echo  Listo: el puerto 5080 ya esta abierto. Prueba otra vez desde el movil.
echo.
pause
