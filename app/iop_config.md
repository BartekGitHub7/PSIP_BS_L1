# Konfiguracja modelu IOP

Plik [iop_config.json](iop_config.json) przechowuje parametry odczytywane przez skrypt `iop.py`. JSON nie obsługuje komentarzy, dlatego opis jest umieszczony w osobnym pliku. Zawartość JSON pozostaje niezmieniona.

| Pole | Znaczenie |
|---|---|
| `weights` | Cztery wagi kryteriów w kolejności używanej przez funkcję obliczeniową. |
| `low_coverage` | Próg sygnalizacji małego pokrycia komórki. |
| `pt_tolerance` | Dopuszczalna rozbieżność kontroli powierzchni. |
| `water_fraction`, `wetland_fraction`, `water_lines_km_km2`, `ditch_factor`, `roads_km_km2`, `roads_mode`, `buildings_fraction` | Parametry poszczególnych kryteriów; ich definicje i jednostki opisano w [dokumentacji modelu](../docs/IOP.md). |
| `land_scores` | Słownik ocen klas pokrycia terenu; klucze odpowiadają kodom BDOT10k. |
| `model_version` | Identyfikator wersji modelu. |
| `parameter_status` | Informacja o statusie i założeniach przyjętych parametrów. |

## Pliki danych

Pliki `data/powiat.*` tworzą zestaw danych granicy administracyjnej: SHP to geometria, SHX to indeks rekordów geometrii, DBF zawiera atrybuty, PRJ opisuje układ współrzędnych, CPG kodowanie znaków, a QMD metadane QGIS. Są to dane, nie skrypty; nie należy dopisywać do nich komentarzy, ponieważ mogłoby to naruszyć ich format.
