@echo off
setlocal
where python >nul 2>nul
if errorlevel 1 (
  echo Python not found. Install Python, then run: pip install pymupdf
  pause
  exit /b 1
)
if "%~1"=="" (
  python "%~dp0hhtx2pdf.py" "%~dp0"
) else (
  python "%~dp0hhtx2pdf.py" %*
)
echo.
pause
