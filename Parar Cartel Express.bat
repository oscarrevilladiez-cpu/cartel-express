@echo off
title Parar Cartel Express
powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*cartel_express.py*' -or $_.CommandLine -like '*cierre_express.py*' }; if($p){ $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Write-Host ''; Write-Host '  Cartel Express parado.' } else { Write-Host ''; Write-Host '  Cartel Express no estaba en marcha.' }"
echo.
pause
