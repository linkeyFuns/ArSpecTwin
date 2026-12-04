@echo off
"%~dp0.venv\Scripts\python.exe" -m arspectwin.verify
exit /b %ERRORLEVEL%
