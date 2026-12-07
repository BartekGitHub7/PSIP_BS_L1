# Paczka Windows

Na obronę najprościej [uruchomić sprawdzony kod ze źródeł](OBRONA.md). `Uruchom_PSIP.cmd` wybiera w pierwszej kolejności istniejący EXE, który może pochodzić ze starszej wersji. Paczka wymaga dostępu do danych PostGIS, żeby pokazać IOP.

## Budowa lokalna

W katalogu wybranej gałęzi wykonaj `Zbuduj_EXE.cmd` lub uruchom poniższe polecenie z PowerShell. Na Windowsie sprawdzono Python 3.12 dla uruchomienia kodu źródłowego.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\gui\build_windows.ps1
```

Skrypt tworzy `.venv-build`, instaluje zależności, sprawdza start z kodu, generuje ikonę, pakuje aplikację przy użyciu PyInstaller i uruchamia test gotowego EXE. Domyślny wynik to `dist/PSIP_Mapa/PSIP_Mapa.exe` z folderem `_internal`. Przenoś cały katalog. Parametr `-OneFile` buduje wariant jednoplikowy. Test `--smoke-test` otwiera GUI bez bazy.

## GitHub Actions

Workflow **Build Windows GUI** można uruchomić ręcznie dla wybranej gałęzi. Automatyczny trigger push dotyczy historycznej gałęzi `feature/gui-tkinter` i ścieżek wymienionych w workflow. Paczka `PSIP_Mapa_Windows` jest przechowywana w artefaktach przez 14 dni. [Build z października 2026](https://github.com/BartekGitHub7/PSIP_BS_L1/actions/runs/40493262781) potwierdza historyczny test startu. Do bieżącej wersji potrzebna jest paczka z właściwego commita.
