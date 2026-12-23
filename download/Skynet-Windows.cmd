@echo off
rem A double click runs the same installer as the line in the README.
title Skynet
powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; $ErrorActionPreference = 'Stop'; irm https://ramonck.github.io/Skynet/install.ps1 | iex"
set RESULT=%ERRORLEVEL%
if not "%RESULT%"=="0" echo Skynet was not installed. The reason is above.
pause
exit /b %RESULT%
