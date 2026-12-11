@echo off
rem ---------------------------------------------------------------------------
rem Build "PigHoush Fly.exe" from app\launcher.cs.
rem
rem Uses the csc.exe that ships inside .NET Framework 4.x, which is present on
rem every Windows 10/11 machine. Nothing is downloaded, no pip, no PyInstaller,
rem and the bundled runtime\python is left untouched.
rem
rem Re-run this only when app\launcher.cs or app\assets\app.ico changes.
rem Editing app\*.py does NOT require a rebuild: the exe just starts pythonw.
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo [ERR] csc.exe not found - .NET Framework 4.x is required to build.
  exit /b 1
)

if not exist "app\launcher.cs" (
  echo [ERR] app\launcher.cs is missing.
  exit /b 1
)
if not exist "app\assets\app.ico" (
  echo [ERR] app\assets\app.ico is missing.
  exit /b 1
)

tasklist /fi "imagename eq PigHoush Fly.exe" 2>nul | find /i "PigHoush Fly.exe" >nul
if not errorlevel 1 (
  echo [ERR] "PigHoush Fly.exe" is running - close it first.
  exit /b 1
)

"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ ^
  /reference:System.dll ^
  /win32icon:"app\assets\app.ico" ^
  /out:"PigHoush Fly.exe" ^
  "app\launcher.cs"

if errorlevel 1 (
  echo [ERR] build failed.
  exit /b 1
)

echo [OK] built: %~dp0PigHoush Fly.exe
for %%F in ("%~dp0PigHoush Fly.exe") do echo [OK] size: %%~zF bytes
exit /b 0