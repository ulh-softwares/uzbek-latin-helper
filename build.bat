@echo off
REM Builds dist\UzbekLatinHelper\ (PyInstaller) and the installer (Inno Setup 6).
setlocal
cd /d "%~dp0"
if not exist .venv ( py -3.12 -m venv .venv || py -3 -m venv .venv )
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller || exit /b 1
pyinstaller --noconfirm --clean ulh.spec || exit /b 1
start /wait "" "dist\UzbekLatinHelper\UzbekLatinHelper.exe" --selftest
if errorlevel 1 ( echo SELF-TEST FAILED - see %%APPDATA%%\UzbekLatinHelper\startup_error.txt & exit /b 1 )
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist %ISCC% ( %ISCC% installer\ulh.iss ) else ( echo Inno Setup 6 not found - installer skipped. Get it from https://jrsoftware.org/isinfo.php )
echo Done. Installer: dist-installer\UzbekLatinHelper_Setup_2.0.1.exe
