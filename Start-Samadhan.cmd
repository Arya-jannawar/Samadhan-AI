@echo off
setlocal DisableDelayedExpansion
rem The Python launcher opens a masked account dialog only when provisioning.
"%~dp0.venv\Scripts\python.exe" -B "%~dp0tools\start_local.py" %*
exit /b %errorlevel%
