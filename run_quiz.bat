@echo off
chcp 65001 >nul
title Quiz Phap Luat Dai Cuong
echo Dang khoi dong ung dung Quiz Phap Luat Dai Cuong...
"C:\Users\LENOVO\AppData\Local\Programs\Python\Python310\python.exe" -m streamlit run "%~dp0app.py"
pause
