@echo off
cd /d "%~dp0"
echo Starting AgriSense AI on the local network.
echo Use your PC LAN IP from ESP32; do not expose this port to the public internet.
python -m uvicorn api.app:app --host 0.0.0.0 --port 8000
