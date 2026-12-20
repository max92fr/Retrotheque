@echo off
rem Lance Retrothèque et ouvre l'interface dans le navigateur.
title Retrotheque
pushd "%~dp0"
where py >nul 2>nul && (py -3 retrotheque.py %*) || (python retrotheque.py %*)
if errorlevel 1 (
  echo.
  echo Python 3.10+ est necessaire : https://www.python.org/downloads/
  pause
)
