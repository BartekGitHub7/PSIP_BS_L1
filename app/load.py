import argparse
import os
import subprocess
from pathlib import Path

from osgeo import ogr

# OGR otwiera źródło danych wektorowych; UseExceptions() powoduje zgłaszanie błędów jako wyjątków.
ogr.UseExceptions()


# Import granicy powiatu i siatek H3 do wskazanej bazy PostGIS.
def main():
    # argparse definiuje opcje wiersza poleceń; parse_args() zamienia podane argumenty na obiekt z wartościami.
    parser = argparse.ArgumentParser()
    # argparse definiuje opcje wiersza poleceń; parse_args() zamienia podane argumenty na obiekt z wartościami.
    parser.add_argument("--port", required=True, type=int)
    args = parser.parse_args()

    # Parametry połączenia z bazy zmiennych środowiskowych; hasło nie jest wpisywane w kodzie.
    # os.environ.get() odczytuje zmienną środowiskową lub podaną wartość domyślną.
    host = os.environ.get("PGHOST", "host.docker.internal")
    # os.environ.get() odczytuje zmienną środowiskową lub podaną wartość domyślną.
    user = os.environ.get("PGUSER", "psip")
    database = os.environ.get("PGDATABASE", "psip")

    if not os.environ.get("PGPASSWORD"):
        # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
        raise RuntimeError("Nie ustawiono PGPASSWORD")

    connection = (
        f"PG:host={host} port={args.port} "
        f"dbname={database} user={user}"
    )

    # Powiązanie plików wejściowych z docelowymi tabelami oraz kontrola ich dostępności.
    # Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
    sources = [
        (Path("/data/powiat.shp"), "public.powiat"),
        (Path("/output/h3_r6.geojson"), "grid.h3_r6"),
        (Path("/output/h3_r7.geojson"), "grid.h3_r7"),
        (Path("/output/h3_r8.geojson"), "grid.h3_r8"),
    ]

    for source, _ in sources:
        if not source.exists():
            raise FileNotFoundError(f"Brak pliku: {source}")

    # OGR otwiera źródło danych wektorowych; UseExceptions() powoduje zgłaszanie błędów jako wyjątków.
    db = ogr.Open(connection, 1)
    if db is None:
        raise RuntimeError("Nie można połączyć się z bazą")

    db.ExecuteSQL("CREATE SCHEMA IF NOT EXISTS grid")
    db = None

    # Import przez GDAL/ogr2ogr: transformacja do EPSG:2180, geometria wieloczęściowa i indeks GiST. Uwaga: -overwrite zastępuje tabelę.
    for source, table in sources:
        # subprocess uruchamia zewnętrzny proces; check_output zwraca wyjście, a check=True w run zgłasza błąd procesu.
        subprocess.run(
            [
                "ogr2ogr",
                "-f", "PostgreSQL",
                connection,
                str(source),
                "-nln", table,
                "-t_srs", "EPSG:2180",
                "-nlt", "PROMOTE_TO_MULTI",
                "-lco", "GEOMETRY_NAME=geom",
                "-lco", "SPATIAL_INDEX=GIST",
                "-overwrite",
            ],
            check=True,
        )
        print(f"Zaladowano {source.name} -> {table}")

    print(f"Import zakonczony: {database}, port {args.port}")


if __name__ == "__main__":
    main()