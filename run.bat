@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
  echo.
  echo  파이썬이 설치되어 있지 않아요.
  echo  https://www.python.org/downloads/ 에서 설치하고,
  echo  설치 첫 화면에서 "Add python.exe to PATH" 를 꼭 체크해 주세요.
  echo  설치가 끝나면 이 파일을 다시 더블클릭하면 돼요.
  echo.
  pause
  exit /b
)

if not exist .venv (
  echo  처음 실행이라 준비하는 중이에요. 1~2분 걸려요...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt

start "" cmd /c "timeout /t 3 >nul & start http://localhost:5000"
python app.py
pause
