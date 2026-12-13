@echo off
setlocal enabledelayedexpansion
rem Reinstall dependencies only when requirements.txt changes (hash stamp).
set HASH=
for /f "skip=1 delims=" %%H in ('certutil -hashfile requirements.txt MD5') do (
  if not defined HASH set HASH=%%H
)
set NEED_INSTALL=1
if exist .requirements.md5 (
  set /p STORED=<.requirements.md5
  if "!STORED!"=="!HASH!" set NEED_INSTALL=0
)
if "!NEED_INSTALL!"=="1" (
  echo Installing dependencies...
  venv\Scripts\python -m pip install -r requirements.txt --quiet
  echo !HASH!>.requirements.md5
)
:while
echo Starting up server...
venv\Scripts\python start_server.py
echo Server has shut down, restarting...
timeout /t 2 /nobreak
goto :while
