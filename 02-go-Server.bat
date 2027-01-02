@echo off

cd /d "%~dp0" || exit /b
call ".\00-environment.bat"

echo Starting the Flask server locally (without a Python application container)...

set "FLASK_APP=src.Server:app"

set "FLASK_BIN=%Directory_PythonEnv%\Scripts\flask"
start "" "%FLASK_BIN%" --app "%FLASK_APP%" run --debug --port "%Port%" --host=0.0.0.0

start "" "http://localhost:%Port%/"
