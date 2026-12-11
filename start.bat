@echo off
rem ---------------------------------------------------------------------------
rem PigHoush Fly - compatibility launcher.
rem
rem Normal way to start: double-click "PigHoush Fly.exe" in this folder.
rem It is a 27 KB native Windows GUI executable (built from app\launcher.cs by
rem build-exe.bat) - no console, its own taskbar icon, and it asks for admin
rem rights only when config.json has "tun": true.
rem
rem This .bat exists for scripting and as a fallback: it prefers the exe and
rem falls back to launch.vbs (pure Windows Script Host, needs no .NET).
rem A .bat can never avoid a console itself: cmd is created before line 1 runs.
rem
rem To see tracebacks while debugging, run:
rem   runtime\python\python.exe app\main.pyw
rem ---------------------------------------------------------------------------
if exist "%~dp0PigHoush Fly.exe" (
  start "" "%~dp0PigHoush Fly.exe" %*
  exit /b 0
)
start "" wscript.exe "%~dp0launch.vbs" %*
exit /b 0