@echo off
chcp 65001 >nul
schtasks /delete /tn "KhachAoNau_AutoPush_MoMay" /f 2>nul
schtasks /delete /tn "KhachAoNau_AutoPush_1130" /f 2>nul
schtasks /delete /tn "KhachAoNau_AutoPush_1800" /f 2>nul
schtasks /delete /tn "KhachAoNau_AutoPush_2030" /f 2>nul
schtasks /delete /tn "KhachAoNau_AutoPush_2230" /f 2>nul
echo Da go bo toan bo lich tu dong day video TikTok @khachaonau.
pause
