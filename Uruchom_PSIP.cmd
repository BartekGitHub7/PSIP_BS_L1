@echo off
REM Uruchomienie GUI: najpierw gotowe EXE, w razie jego braku Python z lokalnego srodowiska.
REM %~dp0 to dysk i katalog skryptu, niezaleznie od biezacego katalogu roboczego.
setlocal
if exist "%~dp0dist\PSIP_Mapa\PSIP_Mapa.exe" (
    REM start uruchamia program; pierwsze puste cudzyslowy to tytul okna, exit /b 0 oznacza sukces.
    start "" "%~dp0dist\PSIP_Mapa\PSIP_Mapa.exe"
    exit /b 0
)
rem Brak automatycznego wyboru historycznego jednoplikowego EXE.
REM Awaryjnie uruchamiamy kod main.py przez pythonw bez dodatkowego okna konsoli.
if exist "%~dp0.venv-gui\Scripts\pythonw.exe" (
    start "" "%~dp0.venv-gui\Scripts\pythonw.exe" "%~dp0gui\main.py"
    exit /b 0
)
if exist "%~dp0.venv-build\Scripts\pythonw.exe" (
    start "" "%~dp0.venv-build\Scripts\pythonw.exe" "%~dp0gui\main.py"
    exit /b 0
)
REM Gdy zadna wersja nie jest dostepna, wyswietlamy instrukcje i kod bledu.
echo Brak gotowej aplikacji. Uruchom Zbuduj_EXE.cmd albo przygotuj .venv-gui.
pause
exit /b 1
