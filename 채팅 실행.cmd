@echo off
chcp 65001 >nul
setlocal
title 1대1 채팅 실행

rem Python 런처가 설치되어 있으면 Python 3의 실제 경로를 찾습니다.
set "CHAT_PYTHON="
for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "CHAT_PYTHON=%%P"
if defined CHAT_PYTHON goto launch

rem Microsoft Store의 설치 안내용 python.exe는 제외합니다.
for /f "delims=" %%P in ('where python.exe 2^>nul ^| findstr /v /i /l /c:"Microsoft\WindowsApps"') do if not defined CHAT_PYTHON set "CHAT_PYTHON=%%P"
if defined CHAT_PYTHON goto launch

rem 이 컴퓨터에서는 이미 설치된 Codex의 Python도 사용할 수 있습니다.
if exist "%ProgramFiles%\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1208-852-0_26.1208.852.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe" set "CHAT_PYTHON=%ProgramFiles%\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1208-852-0_26.1208.852.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe"
if defined CHAT_PYTHON goto launch
for /d %%D in ("%ProgramFiles%\WindowsApps\OpenAI.CodexPrimaryRuntime.*") do if exist "%%~fD\dependencies\python\python.exe" set "CHAT_PYTHON=%%~fD\dependencies\python\python.exe"
if defined CHAT_PYTHON goto launch

echo Python 3를 찾지 못했습니다. Tcl/Tk를 포함해 Python 3를 설치한 뒤 다시 실행하세요.
pause
exit /b 1

:launch
"%CHAT_PYTHON%" "%~dp0launch_chat.py"

:finished
if errorlevel 1 (
    echo.
    echo 실행하지 못했습니다. 위의 오류 내용을 확인하세요.
    pause
    exit /b 1
)
exit /b 0
