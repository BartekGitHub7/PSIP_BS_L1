# Stan projektu i historia weryfikacji

## Finalizacja 7.12.2026

Aktualna ścieżka dostarczenia zmian to `env-test` → `env-qa` → `main`.
Każda z tych gałęzi uruchamia budowanie Windows, start własnej bazy i odczytową
weryfikację trzech środowisk. Repozytorium zachowuje oryginalną historię main.

Kontrola źródła obejmuje 17 testów IOP i 10 testów GUI, `pip check` oraz test
integracyjny `--verify-project`. Ten ostatni sprawdza prawdziwe logowanie do
main na 5446, trzy siatki, MVT, identyfikację, tabelę, wagi, style, SHP,
wyszukiwanie, pomiar, punkty, WMS, PDF i wylogowanie. Przed i po próbie porównuje
odciski zawartości siatek. Źródło przeszło tę kontrolę bez zapisu do bazy.
Ten sam test można wykonać w paczce EXE; wymaga jawnego przekazania danych
dostępowych przez zmienne `PSIP_VERIFY_*`, których aplikacja nie zapisuje.

Paczka zawiera `build-commit.txt` oraz listę zależności. Bieżące lokalne raporty
prób i artefakty znajdują się w ignorowanym katalogu `output/`; nie należy
traktować poniższych historycznych wyników jako raportu nowego builda.

## Audyt historyczny przed finalizacją

Na pokaz 8.12.2026 użyj kodu z `main` i bazy main na porcie 5446. Lokalna baza main ma już 68 tabel BDOT, po 68 kolumn agregacji na siatkę i 2689 zapisanych wyników IOP. Przeniesiono sprawdzone dane z TEST w transakcji po wykonaniu kopii main i porównaniu identyfikatorów oraz geometrii. [Instrukcja pokazu](OBRONA.md).

Poniżej historyczny stan odczytany w audycie przed wdrożeniem pokazu na main.

## GitHub i kopie lokalne

| Gałąź | Commit sprawdzony podczas audytu | Stan |
|---|---|---|
| `main` | [`799fe2c`](https://github.com/BartekGitHub7/PSIP_BS_L1/commit/799fe2c26a76fb696be2db81bb858570e580d6a5) | Scalony PR #17. Zawartość identyczna z env-qa. Brak lokalnej gałęzi main w sprawdzonym klonie, zdalny wskaźnik odświeżono. |
| `env-qa` | [`9d3bf00`](https://github.com/BartekGitHub7/PSIP_BS_L1/commit/9d3bf000df06eebef14c0265c8e53d1ad3216fe1) | Lokalny worktree zgodny z origin. GUI H3 i IOP v2. |
| `env-test` | [`3394d20`](https://github.com/BartekGitHub7/PSIP_BS_L1/commit/3394d20d9adda35c57a191447d358fd26c9d5146) | Lokalna gałąź zgodna z origin. Dodatkowy commit GUI z narzędziami mapy. |

Main zawiera QA w swojej historii (5 dodatkowych commitów względem QA). Main i env-test mają odpowiednio 11 i 1 własnych commitów, QA i env-test mają 6 i 1. Unikalny commit env-test dodaje m.in. narzędzia SHP, pomiar, wyszukiwanie, wagi w sesji, WMS i eksport PDF. Lokalny `INSTRUKCJA.txt` jest nieśledzony i opisuje starsze GUI. Lokalne dane, środowiska Pythona i paczkę Windows sprawdzano niezależnie od historii Git.

## Baza na komputerze użytkownika

Po uruchomieniu Docker Desktop trzy istniejące kontenery przyjmowały połączenia. Odczyt wykazał PostgreSQL 16.9 i PostGIS 3.5.2. Wszystkie trzy bazy mają granicę, 63 / 362 / 2264 komórki H3 i widoki 2180/3857.

| Baza | Tabele BDOT | Kolumny agregatów na siatkę | Zapisane wyniki |
|---|---:|---:|---|
| TEST, 5444 | 68 | 68 | 63 / 362 / 2264 |
| QA, 5445 | 0 | 68 | 63 / 362 / 2264 |
| main, 5446 | 0 | 0 | brak kolumny IOP |

W TEST i QA wszystkie zapisane wyniki są zgodne z referencyjnymi CSV z listopada (maksymalna różnica 0). Kontrola powierzchni ADJA i ADMS dała po 0 naruszeń dla każdej siatki w obu bazach.

## Testy i ograniczenia

| Obszar | Wynik |
|---|---|
| Python 3.12.3, `pip check` | OK dla użytego lokalnego środowiska. |
| `unittest discover -s app` i `-s gui` | 17 + 10 OK na env-test oraz na identycznych drzewach main/QA. |
| Tkinter i EXE | Smoke-test źródła na env-test oraz main/QA. Lokalny EXE przeszedł start bez bazy, jego powiązania z konkretnym SHA nie ustalono. |
| Compose i generator | Obie konfiguracje przeszły `config --quiet`; użyto fikcyjnych wartości do walidacji remote. Generator w istniejącym obrazie Python/GDAL zapisał 63 / 362 / 2264 komórki do katalogu tymczasowego. |
| IOP i GUI/MVT | TEST i QA: odczyt trzech rozdzielczości, aliasy CRS, odczyt po kliknięciu i dekodowanie MVT. W TEST dry-run 2689 rekordów bez błędów, podgląd CSV, legenda, tło BDOT i zmiana źródła przeszły sprawdzenie. Okno Tk z kodu main/QA połączyło się także z obiema tymi bazami i pobrało kafelki. |
| Narzędzia env-test | Programowo w oknie Tk: logowanie na 5444, kafelki R8, przełączenie R7, podgląd wag dla 2689 komórek, powrót do bazy i eksport PDF. Osobno sprawdzono odczyt SHP granicy, lokalny kafelek, pomiar i skalę, zapis/odczyt punktowego SHP oraz pobranie jednego kafelka WMS. |
| GitHub Actions | Ostatni run Start Remote Database dla env-test [został anulowany](https://github.com/BartekGitHub7/PSIP_BS_L1/actions/runs/42809089146). Job nie wystartował. Ostatnie runy dla QA i main były udane. Podczas audytu GitHub zwracał 0 zarejestrowanych runnerów repozytorium, a lokalny kontener `github-runner` restartował się z kodem 127. Po odtworzeniu runner `PSIP_BS` z listenerem 2.338.2 zgłosił status online. [Test Actions na trzech środowiskach](https://github.com/BartekGitHub7/PSIP_BS_L1/actions/runs/47788120948) przeszedł checkout, konfigurację Compose, sprawdzenie portu i odczyt PostGIS po TCP z danymi uwierzytelniającymi środowiska. Zobacz [diagnozę i procedurę](RUNNER.md). |
| Poza zakresem prób | Świeży build obrazów i EXE, import nadpisujący dane, zapis IOP i rollback, pełne odtworzenie bazy, pełny ręczny przegląd wszystkich dialogów. |

W audycie użyto istniejących danych, połączeń tylko do odczytu i nowych katalogów tymczasowych dla wyników prób. Historyczne wdrożenia i ich zakres opisuje [IOP_DEPLOYMENT.md](IOP_DEPLOYMENT.md). IOP ma postać ciągłą. Trafność dla konkretnego pojazdu lub ciągłej trasy nie była weryfikowana w terenie.
