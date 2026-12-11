@echo off
rem ---------------------------------------------------------------------------
rem PigHoush Fly - compatibility launcher.
rem
rem The real start logic lives in launch.vbs:
rem   * runs app\main.pyw with pythonw.exe, so no console window is created
rem   * reads the interpreter path from config.json (same rule as the app)
rem   * asks for admin rights ONLY when config.json has "tun": true
rem
rem A .bat can never fully avoid a console: cmd is created before line 1 runs.
rem For a completely window-less start, use the shortcut "PigHoush Fly.lnk"
rem in this folder (it targets wscript.exe launch.vbs).
rem
rem To see tracebacks while debugging, run:
rem   runtime\python\python.exe app\main.pyw
rem ---------------------------------------------------------------------------
start "" wscript.exe "%~dp0launch.vbs" %*
exit /b 0