# Uruchamianie, kontrola i zapis

## Sprawdzenie istniejącego środowiska

Z katalogu repozytorium, w Windows PowerShell:

```powershell
git fetch origin
git status --short --branch
git worktree list
docker ps -a --filter "label=com.docker.compose.service=postgis"
docker exec remote-db-env-test-postgis-1 pg_isready -U psip -d psip
Get-Content -Raw .\tools\check_test.sql | docker exec -i remote-db-env-test-postgis-1 psql -X -U psip -d psip -v ON_ERROR_STOP=1
```

`check_test.sql` korzysta z transakcji tylko do odczytu. Pokazuje granicę, warstwy BDOT, SRID, kolumny agregacji, indeksy i liczbę komórek. Zapisane wartości można sprawdzić w TEST lub QA, jeśli dostępne są lokalne referencyjne CSV.

```powershell
.\.venv-gui\Scripts\python.exe tools/verify_iop_database.py --environment env-test --expected output/iop/audit_20261103
```

Wymagany jest katalog oczekiwanych CSV dla wszystkich trzech rozdzielczości. Skrypt porównuje wartości, testuje MVT i emuluje kliknięcie na mapie. Dane lokalne i wynik testu nie są częścią historii Git.

## Przepływ zmian

Utwórz gałąź roboczą z aktualnego `origin/env-test` i otwórz PR do `env-test`. Zatwierdzone zmiany można promować do `env-qa`, a następnie do `main` osobnymi PR. Push na te trzy gałęzie uruchamia workflow bazy na runnerze self-hosted. Push na zwykłą gałąź roboczą nie uruchamia tego workflow. Każdy projekt Compose korzysta z własnego wolumenu. Zobacz [obsługę lokalnego runnera](RUNNER.md).

Przed zapisem sprawdź `git diff` i `git status`. Konta i hasła pobiera runner z GitHub Environments. Dane BDOT, kopie bazy, wyniki audytu i środowiska Pythona trzymaj poza historią repo.

## Kopia i migracje

`tools/backup_test.ps1` wykonuje `pg_dump -Fc`, kopiuje plik z kontenera i zapisuje SHA-256. `pg_restore --list` sprawdza czytelność archiwum. Pełne odtworzenie sprawdza się w osobnej bazie.

`gui/add_passability.sql` dodaje pole i migruje ograniczenie do zakresu −1…+1. Wyniki oblicza oddzielny `app/iop.py`. Procedura zapisu i odtworzenia jest w [IOP_DEPLOYMENT.md](IOP_DEPLOYMENT.md).

`app/load.py` i `app/python/load_bdot.py` zastępują tabele. Ponowny import może usunąć agregaty albo zatrzymać się na zależnych widokach. **Stop Remote Database** zatrzymuje kontener z zachowaniem wolumenu. **Destroy Remote Database** oraz `docker compose down -v` usuwają dane i nie są poleceniami do codziennej obsługi.

## Najczęstsze problemy

| Objaw | Co sprawdzić |
|---|---|
| Brak połączenia | Docker Desktop, kontener i port 5444 dla TEST, 5445 dla QA. |
| Szare heksagony | Wybrane źródło, obecność kolumny i liczbę gotowych wyników. Po przygotowaniu pokazu baza main ma zapisane wyniki. Sprawdź port i wybrane źródło. |
| Brak tła BDOT w QA | QA otrzymało agregaty. Surowe tabele BDOT znajdują się w TEST i main. |
| Odrzucony dry-run | Odcisk i dane bazy muszą pasować do raportu. Wygeneruj nowy podgląd do nowego katalogu. |
| Okno ma stare przyciski | Sprawdź gałąź i uruchom kod bezpośrednio. Launcher wybiera EXE jako pierwsze. |
