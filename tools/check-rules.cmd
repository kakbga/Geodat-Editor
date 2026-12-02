@echo off
rem RuleForge round-trip check: drag files or a folder onto this file.
rem It converts every input through every export format, re-opens the result
rem and compares the rule sets.  "loss" = the format cannot carry those rules
rem (the exporter says so); "BUG" = a real difference.
setlocal
set PY=%~dp0..\vendor\python\python.exe
if not exist "%PY%" set PY=python
set REPORT=%~dp0..\roundtrip-report.json
"%PY%" "%~dp0roundtrip.py" %* --json "%REPORT%"
echo.
echo Report: %REPORT%
pause
