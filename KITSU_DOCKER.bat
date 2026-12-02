@echo off
setlocal
set "DOCK_DIR=%~dp0"
set "KPM_PY=%DOCK_DIR%..\KITSU-PROJECT-manager\KPM 1.0\Python313\pythonw.exe"
if exist "%KPM_PY%" (
    start "" "%KPM_PY%" "%DOCK_DIR%main.py" %*
) else (
    start "" pythonw "%DOCK_DIR%main.py" %*
)
endlocal
