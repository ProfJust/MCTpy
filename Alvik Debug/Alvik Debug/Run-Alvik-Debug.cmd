@echo off
setlocal
py -3 -E -S -B -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if not errorlevel 1 goto use_py
python.exe -E -S -B -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if not errorlevel 1 goto use_python
echo Python 3.10 or later is required. Install standard Windows Python with Tcl/Tk.
echo Bitte Python 3.10 oder neuer fuer Windows mit Tcl/Tk installieren.
goto failed

:use_py
py -3 -E -S -B "%~dp0app\app.py"
goto result

:use_python
python.exe -E -S -B "%~dp0app\app.py"

:result
if not errorlevel 1 exit /b 0

:failed
echo.
echo Alvik Debug could not start. See the message above.
echo Alvik Debug konnte nicht starten. Siehe Meldung oben.
pause
exit /b 1
