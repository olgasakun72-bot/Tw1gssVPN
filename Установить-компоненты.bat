@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Tw1gss: устанавливаем компонент окна приложения (pywebview).
echo Нужен Python 3.9+ с python.org. Другого ничего не требуется.
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python не найден. Установите Python с https://www.python.org/downloads/windows/
  echo и повторите запуск.
  pause
  exit /b 1
)
py -3 -m pip install --upgrade pywebview
if errorlevel 1 (
  echo.
  echo Не удалось установить компонент. Проверьте интернет и повторите.
  pause
  exit /b 1
)
echo.
echo Готово. Запускаем Tw1gss.
start "" py -3 tw1gss.py
