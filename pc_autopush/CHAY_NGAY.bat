@echo off
chcp 65001 >nul
python "%~dp0pc_auto_push.py" --max-per-run 1 --max-per-day 4
pause
