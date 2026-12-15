import os
import re
import subprocess
from pathlib import Path

from osgeo import ogr

# OGR otwiera źródło danych wektorowych; UseExceptions() powoduje zgłaszanie błędów jako wyjątków.
ogr.UseExceptions()

# Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
SOURCE = Path("/data/bdot")

# Import BDOT tylko do środowiska testowego.
CONNECTION = (
    "PG:host=host.docker.internal "
    "port=5444 dbname=psip user=psip"
)


# Import warstw BDOT10k z katalogu danych do schematu bdot w bazie TEST.
def main():
    # os.environ.get() odczytuje zmienną środowiskową lub podaną wartość domyślną.
    if not os.environ.get("PGPASSWORD"):
        # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
        raise RuntimeError("Brak hasla w PGPASSWORD")

    # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
    # glob() wyszukuje pliki według wzorca; rglob() także w podkatalogach.
    shapefiles = sorted(SOURCE.rglob("*.shp"))
    if not shapefiles:
        raise FileNotFoundError("Brak plikow SHP w /data/bdot")

    # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
    tables = set()
    sources = []

    # Weryfikacja nazw plików, utworzenie nazw tabel i wykrycie powtórzonych warstw.
    for source in shapefiles:
        # re.search szuka dopasowania w napisie; re.fullmatch wymaga dopasowania całego napisu.
        match = re.search(r"__(OT_[A-Z0-9]+_[ALP])$", source.stem)
        if not match:
            raise RuntimeError(f"Nieznana nazwa pliku: {source.name}")

        # lower()/upper() zmieniają wielkość liter; casefold() służy do porównań niezależnych od wielkości liter.
        # group() pobiera fragment dopasowany przez wyrażenie regularne; numer oznacza grupę nawiasową.
        table = match.group(1).lower()

        if table in tables:
            raise RuntimeError(f"Powtorzona warstwa: {table}")

        tables.add(table)
        # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
        sources.append((source, table))

    # Sprawdzenie połączenia z PostGIS i utworzenie schematu, jeśli jeszcze nie istnieje.
    # OGR otwiera źródło danych wektorowych; UseExceptions() powoduje zgłaszanie błędów jako wyjątków.
    db = ogr.Open(CONNECTION, 1)
    if db is None:
        raise RuntimeError("Nie mozna polaczyc sie z env-test")

    db.ExecuteSQL("CREATE SCHEMA IF NOT EXISTS bdot")
    db = None

    # Import przez GDAL/ogr2ogr: EPSG:2180, geometria 2D, naprawa geometrii i indeks GiST. -overwrite zastępuje istniejącą tabelę.
    # enumerate() zwraca pary (indeks, element); start ustala pierwszy indeks.
    for index, (source, table) in enumerate(sources, start=1):
        print(
            f"[{index}/{len(sources)}] Import bdot.{table}",
            flush=True,
        )

        # subprocess uruchamia zewnętrzny proces; check_output zwraca wyjście, a check=True w run zgłasza błąd procesu.
        subprocess.run(
            [
                "ogr2ogr",
                "-f", "PostgreSQL",
                CONNECTION,
                str(source),
                "-nln", f"bdot.{table}",
                "-t_srs", "EPSG:2180",
                "-dim", "XY",
                "-nlt", "PROMOTE_TO_MULTI",
                "-makevalid",
                "-lco", "GEOMETRY_NAME=geom",
                "-lco", "SPATIAL_INDEX=GIST",
                "-overwrite",
            ],
            check=True,
        )

    print(f"Gotowe. Zaimportowano {len(sources)} warstw BDOT.")


if __name__ == "__main__":
    main()