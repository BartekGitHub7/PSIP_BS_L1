# Lokalny runner GitHub Actions

Runner repozytorium `BartekGitHub7/PSIP_BS_L1` działa w kontenerze `github-runner` z Docker Desktop, na obrazie `myoung34/github-runner`. Na GitHubie ma nazwę `PSIP_BS` i etykietę `self-hosted`. Runner ma dostęp do silnika Docker przez `/var/run/docker.sock`. Używaj go do workflow z zaufanych pushy w tym repozytorium.

Push na `env-test`, `env-qa` lub `main` uruchamia **Start Remote Database**. Workflow odczytuje sekrety z GitHub Environment o nazwie gałęzi i uruchamia projekt Compose `remote-db-<gałąź>` z istniejącym obrazem `psip_bs_l1-postgis:latest`. Dane każdego środowiska są w odrębnym wolumenie. Runner Windows budujący EXE jest usługą GitHuba i działa osobno.

## Uruchomienie istniejącego kontenera

Uruchom Docker Desktop. Następnie w PowerShell:

```powershell
docker ps -a --filter 'name=^/github-runner$'
docker inspect --format 'status={{.State.Status}} restarts={{.RestartCount}} exit={{.State.ExitCode}}' github-runner
```

Jeśli kontener jest zatrzymany, użyj `docker start github-runner`. Stan `online` w GitHub oznacza gotowość do odebrania zadania. Weryfikacja nie wymaga odczytu zmiennych kontenera z jego sekretami.

```powershell
gh api repos/BartekGitHub7/PSIP_BS_L1/actions/runners --jq '.runners[] | {name,status,busy}'
docker exec github-runner /actions-runner/bin/Runner.Listener --version
```

Stan jest widoczny też w [Settings → Actions → Runners](https://github.com/BartekGitHub7/PSIP_BS_L1/settings/actions/runners).

## Naprawa brakującego Runner.Listener

W listopadzie 2026 aktualizacja 2.338.0 → 2.338.2 pobrała i sprawdziła paczkę. Skrypt przeniósł stary `bin`, a log urwał się przy przenoszeniu `externals`, przed odtworzeniem `bin`. W warstwie kontenera brakowało całego `/actions-runner/bin`, mimo że niezmieniony obraz zawierał pliki. To powodowało błędy `ldd`, `Runner.Listener: No such file or directory` i restarty z kodem 127.

Przy takiej awarii odtwórz sam kontener runnera z obrazu zawierającego aktualną wersję listenera. Zatrzymaj i zachowaj uszkodzony kontener pod inną nazwą do diagnostyki. Użyj tych samych ustawień rejestracji (`REPO_URL`, `RUNNER_NAME=PSIP_BS`, `RUNNER_SCOPE=repo`, istniejący `ACCESS_TOKEN`) oraz tego samego montowania socketu. Przy odtwarzaniu 7.12.2026 wyłączono automatyczną podmianę plików w kontenerze (`DISABLE_AUTO_UPDATE=1`). Zainstalowany listener to 2.338.2. Zatrzymany kontener diagnostyczny nosi nazwę `github-runner-broken-20261207`. Aktualizacje wykonuj przez wymianę obrazu, sprawdzając wersję przed uruchomieniem nowego kontenera.

Przykład dla nowej instalacji lub ponownego odtworzenia z przygotowaną konfiguracją. Plik dla `--env-file` trzymaj w prywatnym katalogu poza repozytorium. Zawiera ustawienia rejestracji i sekret bez wyświetlania jego wartości w konsoli.

```powershell
docker pull myoung34/github-runner:latest
$runnerImage = docker image inspect myoung34/github-runner:latest --format '{{index .RepoDigests 0}}'
docker run --rm --network none --entrypoint /actions-runner/bin/Runner.Listener $runnerImage --version

$runnerConfig = Join-Path $env:LOCALAPPDATA 'PSIP\runner.env'
docker run -d --name github-runner --restart unless-stopped --env-file $runnerConfig --env DISABLE_AUTO_UPDATE=1 -v /var/run/docker.sock:/var/run/docker.sock $runnerImage
```

Jeżeli po odtworzeniu runner pozostaje offline, sprawdź wersję listenera, autoryzację rejestracji repozytorium i dostęp kontenera do GitHuba. Skonfigurowany sekret musi mieć uprawnienia do rejestracji runnera w tym repozytorium. W historii poleceń, zrzutach ekranu i zgłoszeniach używaj tylko nazw zmiennych oraz selektywnych odczytów Docker.

[Opcje obrazu i sposób rejestracji](https://github.com/myoung34/docker-github-actions-runner/wiki/Usage).

## Wynik testu po naprawie

[Weryfikacja tylko do odczytu](https://github.com/BartekGitHub7/PSIP_BS_L1/actions/runs/47788120948) zakończyła się sukcesem dla TEST, QA i main. Zadania użyły `runs-on: self-hosted` i rzeczywistych GitHub Environments. Sprawdziły checkout, dostęp do Dockera, konfigurację Compose, obraz PostGIS, przypisanie portu oraz zalogowanie do istniejących baz i odczyt PostGIS przez TCP. Testowa definicja jest na osobnej [gałęzi operacyjnej](https://github.com/BartekGitHub7/PSIP_BS_L1/commit/3fc1f4087626824a0e9afa22f5814f557eb429cb). Nie uruchamiano poleceń `up`, `stop` ani `down` na bazach.

Definicja weryfikacji została włączona do głównej historii projektu i uruchamia się
po pushu na każdą z trzech docelowych gałęzi oraz ręcznie. Historyczny commit
operacyjny pozostaje w historii po usunięciu pomocniczej gałęzi.

Start bazy ma limit pięciu minut i oczekuje na rzeczywistą gotowość PostgreSQL.
Uruchamianie i zatrzymywanie mają wspólną blokadę dla danego środowiska.
`stop` zachowuje wolumen; workflow `Destroy Remote Database` usuwa dane, wymaga
osobnego ręcznego wywołania i potwierdzenia `USUN` i nie jest częścią testów.

Jeśli zadania mają status oczekujący, sprawdź najpierw Docker Desktop i stan runnera.
Pojedynczy runner wykonuje zadania kolejno. Zatrzymanie Dockera uniemożliwia ich
odbiór; sam status `queued` nie oznacza błędu kodu. Kontrola Windows odbywa się
na osobnym runnerze GitHuba i nie wymaga tego lokalnego kontenera.
