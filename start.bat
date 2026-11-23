@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem ---- 找 Git for Windows 的 bash(刻意不用 PATH 裡的 bash,那是 WSL)----
set "GITBASH="
for %%P in ("%ProgramFiles%\Git\bin\bash.exe" "%ProgramW6432%\Git\bin\bash.exe" "%ProgramFiles(x86)%\Git\bin\bash.exe" "%LocalAppData%\Programs\Git\bin\bash.exe") do (
  if not defined GITBASH if exist "%%~P" set "GITBASH=%%~P"
)
if not defined GITBASH (
  for /f "delims=" %%G in ('where git.exe 2^>nul') do (
    if not defined GITBASH if exist "%%~dpG..\bin\bash.exe" set "GITBASH=%%~dpG..\bin\bash.exe"
  )
)
if not defined GITBASH (
  echo 找不到 Git for Windows。請先到 https://git-scm.com 下載安裝,再重新雙擊本檔案。
  pause
  exit /b 1
)
if not exist "setup.sh" (
  echo 找不到 setup.sh,請把它和本檔案放在同一個資料夾。
  pause
  exit /b 1
)
"%GITBASH%" setup.sh
echo.
pause
