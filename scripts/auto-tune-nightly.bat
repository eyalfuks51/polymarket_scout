@echo off
REM Nightly auto-tune agent — scheduled via Windows Task Scheduler at 02:00
REM To install:
REM   schtasks /create /tn "PolymarketScout AutoTune" /tr "%~dp0auto-tune-nightly.bat" /sc daily /st 02:00

cd /d "%~dp0.."
call .venv\Scripts\activate
scout auto-tune >> logs\auto-tune.log 2>&1
