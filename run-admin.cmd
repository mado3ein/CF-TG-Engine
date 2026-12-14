@echo off
setlocal EnableDelayedExpansion
title CF-TG-Engine ^| @iMoh4mm4D
cd /d "%~dp0"
set "CREATOR=@iMoh4mm4D"
set "PORT=8443"

rem =====================================================================
rem  Elevation without PowerShell: a VBScript shim raises the UAC prompt
rem  and re-runs this batch file inside an elevated console.
rem  NOTE: kept outside any ( ) block, because the ")" inside
rem  CreateObject("Shell.Application") would close the block early.
rem =====================================================================
net session >nul 2>&1
if not errorlevel 1 goto :elevated_ok
if /i "%~1"=="--elevated" goto :menu
echo.
echo    [UAC]  requesting Administrator rights ...
set "ELEV=%TEMP%\cf-tg-elevate.vbs"
> "!ELEV!" echo Set U = CreateObject("Shell.Application")
>>"!ELEV!" echo U.ShellExecute "%~f0", "--elevated %*", "", "runas", 1
cscript //nologo "!ELEV!" >nul 2>&1
del "!ELEV!" >nul 2>&1
exit /b 0

:elevated_ok
if /i "%~1"=="--elevated" shift
set "ARGMODE=0"
if /i "%~1"=="-Start" set "ARGMODE=1"
if /i "%~1"=="-Live"  set "ARGMODE=1"
if /i "%~1"=="-Stop"  set "ARGMODE=1"
if /i "%~1"=="-Check" set "ARGMODE=1"
if /i "%~1"=="-Update" set "ARGMODE=1"
if /i "%~1"=="-Start" goto :start_hidden
if /i "%~1"=="-Live"  goto :start_live
if /i "%~1"=="-Stop"  goto :stop_engine
if /i "%~1"=="-Check" goto :check_engine
if /i "%~1"=="-Update" goto :update_git

rem =====================================================================
:menu
cls
color 0B
echo.
echo. +==================================================================+
echo. ^|  C F - T G   E N G I N E                                  v0.1.0 ^|
echo. +------------------------------------------------------------------+
echo. ^|  MTProto  -^>  Cloudflare  -^>  Telegram                           ^|
echo. ^|  wrong_seq decoy  ^|  lane pool  ^|  worker WSS                    ^|
echo. +------------------------------------------------------------------+
echo. ^|  Creator :  @iMoh4mm4D                                           ^|
echo. +==================================================================+
echo.
call :status_block
echo.
echo    +--------------------------------------------------+
echo    ^|  [1]  Start engine      (hidden background)      ^|
echo    ^|  [2]  Start engine      (live window)            ^|
echo    ^|  [3]  Stop engine                                ^|
echo    ^|  [4]  Self-check        (worker + decoy)         ^|
echo    ^|  [5]  Show log          (last 60 lines)          ^|
echo    ^|  [6]  Refresh status                             ^|
echo    ^|  [7]  Open proxy link in Telegram                ^|
echo    ^|  [8]  Update from GitHub  (git pull)             ^|
echo    ^|  [0]  Exit                                       ^|
echo    +--------------------------------------------------+
echo.
set "SEL="
set /p "SEL=    select > "
if "%SEL%"=="1" goto :start_hidden
if "%SEL%"=="2" goto :start_live
if "%SEL%"=="3" goto :stop_engine
if "%SEL%"=="4" goto :check_engine
if "%SEL%"=="5" goto :show_log
if "%SEL%"=="6" goto :menu
if "%SEL%"=="7" goto :open_link
if "%SEL%"=="8" goto :update_git
if "%SEL%"=="0" goto :eof
goto :menu

rem =====================================================================
:status_block
set "RUNNING=0"
for /f "tokens=1,2,3,4" %%A in ('netstat -ano ^| findstr /C:":%PORT% "') do (
    if /i "%%D"=="LISTENING" set "RUNNING=1"
)
set "LASTSTATS="
if exist "engine.log" for /f "usebackq delims=" %%L in (`findstr /C:"stats |" "engine.log"`) do set "LASTSTATS=%%L"
set "LASTDECOY="
if exist "engine.log" for /f "usebackq delims=" %%L in (`findstr /C:"decoy |" "engine.log"`) do set "LASTDECOY=%%L"
set "STATS_TEXT="
set "DECOY_TEXT="
if defined LASTSTATS for /f "tokens=1,2,*" %%a in ("!LASTSTATS!") do set "STATS_TEXT=%%c"
if defined LASTDECOY for /f "tokens=1,2,*" %%a in ("!LASTDECOY!") do set "DECOY_TEXT=%%c"

if "%RUNNING%"=="1" (
    echo    status  :  [ ONLINE ]   127.0.0.1:%PORT%
) else (
    echo    status  :  [ OFFLINE ]
)
if defined STATS_TEXT echo    traffic :  !STATS_TEXT!
if defined DECOY_TEXT echo    decoy   :  !DECOY_TEXT!
exit /b 0

rem =====================================================================
:start_hidden
cls & color 0B
echo.
call :status_block
if "%RUNNING%"=="1" (
    echo.
    echo    [!] engine is already running. Stop it first with [3].
    goto :hold
)
echo.
echo    starting engine in the background ...
rem pythonw has no console at all, so the engine is not attached to this
rem window and keeps running after the menu closes.
where pythonw >nul 2>&1
if errorlevel 1 (
    start "" python run.py
) else (
    start "" pythonw run.py
)
timeout /t 7 >nul
call :status_block
echo.
if exist "engine.log" (
    echo    ---- engine.log ----
    call :tail_log 14
) else (
    echo    [!] engine.log was not created; check engine-console.err
)
goto :hold

rem =====================================================================
:start_live
call :status_block
if "%RUNNING%"=="1" (
    echo.
    echo    [!] engine is already running. Stop it first with [3].
    goto :hold
)
echo.
echo    opening a live engine window ...
start "CF-TG-Engine live" cmd /k "title CF-TG-Engine live ^| %CREATOR% && python run.py"
timeout /t 3 >nul
goto :menu

rem =====================================================================
:stop_engine
cls & color 0B
echo.
echo    stopping engine ...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":%PORT% .*LISTENING"') do (
    taskkill /F /PID %%P >nul 2>&1
    echo    killed PID %%P
)
where wmic >nul 2>&1
if not errorlevel 1 (
    wmic process where "commandline like '%%run.py%%'" call terminate >nul 2>&1
)
timeout /t 1 >nul
call :status_block
echo.
echo    done.
goto :hold

rem =====================================================================
:check_engine
cls & color 0B
echo.
echo    self-check :  config  +  decoy injector  +  worker auth
echo    ---------------------------------------------------------
python run.py --check
echo    ---------------------------------------------------------
goto :hold

rem =====================================================================
:show_log
cls & color 0B
echo.
echo    last 60 lines of engine.log   (a key returns to the menu)
echo    ---------------------------------------------------------
call :tail_log 60
goto :hold

rem =====================================================================
:open_link
for /f "usebackq delims=" %%L in (`python run.py --print-link`) do set "LINK=%%L"
if not defined LINK (
    echo    [!] could not read the link from config.json
    goto :hold
)
start "" "%LINK%"
echo    opened: %LINK%
timeout /t 2 >nul
goto :menu

rem =====================================================================
:tail_log
set "N=%~1"
if not exist "engine.log" exit /b 0
set /a SKIP=0
for /f %%C in ('find /c /v "" ^< engine.log 2^>nul') do set /a TOTAL=%%C
set /a SKIP=TOTAL-N
if %SKIP% LSS 0 set /a SKIP=0
more +%SKIP% engine.log
exit /b 0

rem =====================================================================
:update_git
cls & color 0B
echo.
echo    Update from GitHub  (git pull)
echo    repo: https://github.com/mado3ein/CF-TG-Engine
echo    ---------------------------------------------------------
where git >nul 2>&1
if errorlevel 1 (
    echo    [!] Git is not installed or not in PATH.
    echo        Install Git for Windows: https://git-scm.com/download/win
    echo        Then re-open this menu and try again.
    goto :hold
)
if not exist ".git" (
    echo    [!] This folder is not a git repository (.git missing).
    echo        If you cloned it before, run: git pull
    echo        If not, clone from:
    echo        https://github.com/mado3ein/CF-TG-Engine
    goto :hold
)
echo    pulling latest changes...
git pull --ff-only
if errorlevel 1 (
    echo.
    echo    [!] git pull failed. Resolve conflicts or network issues, then retry.
    goto :hold
)
echo.
echo    done. If files changed, restart the engine (Stop then Start).
goto :hold

rem =====================================================================
:hold
if "%ARGMODE%"=="1" (
    timeout /t 5 >nul
    exit /b 0
)
echo.
echo    press any key to return to the menu ...
pause >nul
goto :menu
