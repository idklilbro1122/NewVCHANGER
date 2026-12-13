@echo off
REM Double-click on Windows. Needs Python 3.11 (64-bit, "Add to PATH" ticked).
python -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt || goto :err
pyinstaller --noconfirm --windowed --name UndeadVoiceEngine --collect-all sounddevice --collect-all _sounddevice_data app.py || goto :err
echo.
echo DONE: run dist\UndeadVoiceEngine\UndeadVoiceEngine.exe
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" installer.iss && echo Installer: Output\UndeadVoiceEngine-Setup.exe) else echo Optional: install Inno Setup 6 and re-run to also get a Setup.exe installer.
pause & exit /b
:err
echo BUILD FAILED - copy the text above and send it to me.
pause
