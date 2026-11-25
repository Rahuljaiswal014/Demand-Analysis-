@echo off
rem Double-click to start HomeMonde Demand Intelligence. Keep this window open while you use it; close it to stop.
rem It runs on this computer only (http://127.0.0.1:8600).
cd /d "%~dp0"
if not exist web\dist\index.html (
  echo Building the web app the first time ...
  pushd web
  call npm install
  call npm run build
  popd
)
echo Starting HomeMonde Demand Intelligence at http://127.0.0.1:8600 ...
start "" http://127.0.0.1:8600
python -m api
pause
