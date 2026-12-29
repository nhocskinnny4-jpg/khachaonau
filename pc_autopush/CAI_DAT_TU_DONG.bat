@echo off
chcp 65001 >nul
set "DIR=%~dp0"
echo === CAI DAT TU DONG DAY VIDEO TIKTOK @khachaonau KHI MO MAY ===
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [LOI] May ban chua cai Python 3. Hay tai tai https://www.python.org/downloads/ (tich Add Python to PATH).
  pause
  exit /b 1
)

rem Tao tac vu chay sau khi mo may/dang nhap 30 giay (de mang Wi-Fi on dinh)
schtasks /create /tn "KhachAoNau_AutoPush_MoMay" /tr "cmd /c timeout /t 30 /nobreak >nul && python \"%DIR%pc_auto_push.py\" --max-per-run 1 --max-per-day 4" /sc onlogon /f

rem Tao them 4 khung gio vang neu may dang mo (11:30, 18:00, 20:30, 22:30)
schtasks /create /tn "KhachAoNau_AutoPush_1130" /tr "python \"%DIR%pc_auto_push.py\" --max-per-run 1 --max-per-day 4" /sc daily /st 11:30 /f
schtasks /create /tn "KhachAoNau_AutoPush_1800" /tr "python \"%DIR%pc_auto_push.py\" --max-per-run 1 --max-per-day 4" /sc daily /st 18:00 /f
schtasks /create /tn "KhachAoNau_AutoPush_2030" /tr "python \"%DIR%pc_auto_push.py\" --max-per-run 1 --max-per-day 4" /sc daily /st 20:30 /f
schtasks /create /tn "KhachAoNau_AutoPush_2230" /tr "python \"%DIR%pc_auto_push.py\" --max-per-run 1 --max-per-day 4" /sc daily /st 22:30 /f

echo.
echo [THANH CONG] Tu gio moi khi ban MO MAY (va vao 11:30, 18:00, 20:30, 22:30),
echo may se tu dong day video tiep theo trong thu muc videos\ len TikTok @khachaonau!
echo.
pause
