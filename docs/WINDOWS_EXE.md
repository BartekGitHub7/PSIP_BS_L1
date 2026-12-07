# Aplikacja Windows

Gotowa paczka znajduje się w `dist/PSIP_Mapa`. Uruchom `PSIP_Mapa.exe` albo
`Uruchom_PSIP.cmd` z katalogu projektu. Zachowaj cały folder paczki, również
`_internal`. Skrypt korzysta ze swojego położenia, a nie z litery dysku.
Nie wybiera historycznego pliku `dist/PSIP_Mapa.exe`.

## Baza na tym i innym komputerze

EXE zawiera Pythona i biblioteki, ale nie zawiera PostgreSQL, danych PostGIS,
Dockera ani haseł. Domyślne połączenie to `localhost:5446`, baza `psip`,
użytkownik `psip`; hasło main należy podać przy logowaniu. TEST używa portu
5444, a QA 5445. Hasło nie jest zapisywane w paczce.

Na innym komputerze trzeba osobno uruchomić PostGIS i odtworzyć własną kopię
bazy z granicą, siatkami H3, agregatami i wynikami IOP. Samo uruchomienie pustego
kontenera nie odtwarza tych danych. Alternatywą jest połączenie z dostępnym
serwerem: w oknie logowania podaj jego host, port i własne dane dostępowe.
Przeniesienie folderu EXE na inny dysk nie przenosi wolumenów Dockera.

Lokalne SHP, pomiar i tworzenie punktów nie wymagają PostGIS. Ortofotomapa
korzysta z WMS GUGiK i wymaga internetu oraz dostępności tej usługi.

## Budowa lokalna

Na Windowsie z Pythonem 3.12 i Tkinter uruchom `Zbuduj_EXE.cmd` lub:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\gui\build_windows.ps1
```

Skrypt używa `.venv-build` w katalogu projektu, instaluje zależności, wykonuje
`pip check`, wszystkie testy jednostkowe `app` i `gui`, test startu źródła,
buduje paczkę PyInstaller i uruchamia test gotowego EXE. Nie wykonuje migracji
ani nie zapisuje wyników do bazy. Opcjonalny `-OneFile` tworzy wariant jednoplikowy;
standardową paczką do przekazania pozostaje folder `dist/PSIP_Mapa`.

W paczce `build-commit.txt` identyfikuje commit kodu, a `build-dependencies.txt`
zawiera rozwiązane wersje pakietów. Po zmianie kodu należy ponownie wykonać build.
Artefakty `dist` i `build` nie trafiają do historii Git.

Diagnostyczny argument `--verify-project nowy-raport.json` uruchamia wewnątrz
źródła lub EXE rzeczywistą kontrolę GUI i PostGIS tylko do odczytu. Wymaga
prywatnie przekazanego `PSIP_VERIFY_PASSWORD`; opcjonalne `PSIP_VERIFY_HOST`,
`PSIP_VERIFY_PORT`, `PSIP_VERIFY_DB` i `PSIP_VERIFY_USER` zmieniają połączenie.
Zapisuje raport i nowe pliki testowe obok niego. Nie nadpisuje istniejącego
raportu, nie inicjuje danych i nie wykonuje migracji. Zwykłe uruchomienie
aplikacji nie korzysta z tych zmiennych i nie uruchamia diagnostyki.

## GitHub Actions

Workflow **Build Windows GUI** wykonuje testy i budowanie po każdym pushu na
`env-test`, `env-qa` i `main`; można go też uruchomić ręcznie. Brak filtrowania
ścieżek oznacza, że każdy aktualny commit tych gałęzi otrzymuje wynik kontroli.
Artefakt `PSIP_Mapa_Windows` jest przechowywany przez 14 dni. Nie jest to release
ani tag. Przy wyborze paczki zawsze porównaj SHA uruchomienia z `build-commit.txt`.
