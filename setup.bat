@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Установка ASTRO ===
if not exist venv (
    echo Создаю виртуальное окружение...
    python -m venv venv
)
echo Обновляю pip...
venv\Scripts\python.exe -m pip install --upgrade pip
echo Устанавливаю библиотеки (это займёт несколько минут)...
venv\Scripts\python.exe -m pip install customtkinter pillow numpy sounddevice webrtcvad pyautogui torch faster-whisper ollama keyboard aiogram
echo.
echo === Готово! Теперь запускайте Astro.vbs ===
pause