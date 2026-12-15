import json
from pathlib import Path

import h3
from osgeo import ogr, osr

# OGR otwiera źródło danych wektorowych; UseExceptions() powoduje zgłaszanie błędów jako wyjątków.
ogr.UseExceptions()

# Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
SOURCE = Path("/data/powiat.shp")
# Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
OUTPUT = Path("/output")
RESOLUTIONS = (6, 7, 8)


# Odczyt granicy powiatu z SHP i weryfikacja geometrii oraz układu współrzędnych.
def read_shapes():
    if not SOURCE.exists():
        # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
        raise FileNotFoundError(f"Brak pliku: {SOURCE}")

    # OGR otwiera źródło danych wektorowych; UseExceptions() powoduje zgłaszanie błędów jako wyjątków.
    dataset = ogr.Open(str(SOURCE))
    if dataset is None:
        raise RuntimeError("Nie można otworzyć powiat.shp")

    # Metody OGR pobierają warstwę, jej układ współrzędnych lub geometrię danego obiektu.
    layer = dataset.GetLayer()
    # Metody OGR pobierają warstwę, jej układ współrzędnych lub geometrię danego obiektu.
    source_crs = layer.GetSpatialRef()

    if source_crs is None:
        raise RuntimeError("Brak układu współrzędnych. Sprawdź plik powiat.prj")

    # Clone() tworzy kopię, FlattenTo2D() usuwa dodatkowy wymiar; IsValid/IsEmpty kontrolują geometrię.
    source_crs = source_crs.Clone()
    # OSR tworzy transformację CRS; ImportFromEPSG ustala układ, SetAxisMappingStrategy określa kolejność osi.
    source_crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    # Przygotowanie transformacji do WGS84 (EPSG:4326), wymaganego przez H3.
    target_crs = osr.SpatialReference()
    # OSR tworzy transformację CRS; ImportFromEPSG ustala układ, SetAxisMappingStrategy określa kolejność osi.
    target_crs.ImportFromEPSG(4326)
    target_crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    transform = osr.CoordinateTransformation(source_crs, target_crs)
    shapes = []

    for feature in layer:
        geometry = feature.GetGeometryRef()
        # Clone() tworzy kopię, FlattenTo2D() usuwa dodatkowy wymiar; IsValid/IsEmpty kontrolują geometrię.
        if geometry is None or geometry.IsEmpty():
            continue

        geometry = geometry.Clone()
        geometry.Transform(transform)
        geometry.FlattenTo2D()

        if not geometry.IsValid():
            raise RuntimeError("Niepoprawna geometria granicy powiatu")

        # json.loads() zamienia tekst JSON na obiekt Pythona, dumps() wykonuje odwrotną operację.
        geojson = json.loads(geometry.ExportToJson())
        # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
        # H3 zamienia geometrię na kształt H3, wyznacza pokrywające go komórki i zwraca współrzędne granic.
        shapes.append(h3.geo_to_h3shape(geojson))

    if not shapes:
        raise RuntimeError("Plik powiat.shp nie zawiera geometrii")

    return shapes


# Generowanie siatek dla kolejnych rozdzielczości H3 i przygotowanie katalogu wynikowego.
def main():
    shapes = read_shapes()
    # mkdir() tworzy katalog; parents=True tworzy katalogi nadrzędne, exist_ok=True toleruje istniejący katalog.
    OUTPUT.mkdir(parents=True, exist_ok=True)

    for resolution in RESOLUTIONS:
        # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
        cells = set()

        # Wybór komórek H3 przecinających obszar źródłowy, bez duplikatów identyfikatorów.
        for shape in shapes:
            # H3 zamienia geometrię na kształt H3, wyznacza pokrywające go komórki i zwraca współrzędne granic.
            cells.update(
                h3.h3shape_to_cells_experimental(
                    shape,
                    resolution,
                    contain="overlap",
                )
            )

        # Utworzenie obiektów GeoJSON na podstawie identyfikatorów i granic komórek.
        features = []

        # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        for cell in sorted(cells):
            # H3 zwraca (latitude, longitude).
            # GeoJSON wymaga [longitude, latitude].
            # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
            # H3 zamienia geometrię na kształt H3, wyznacza pokrywające go komórki i zwraca współrzędne granic.
            ring = [
                [longitude, latitude]
                for latitude, longitude in h3.cell_to_boundary(cell)
            ]
            # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
            ring.append(ring[0])

            features.append({
                "type": "Feature",
                "properties": {
                    "h3_id": cell,
                    "resolution": resolution,
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [ring],
                },
            })

        # Zapis kolekcji obiektów do osobnego pliku GeoJSON dla każdej rozdzielczości.
        destination = OUTPUT / f"h3_r{resolution}.geojson"
        # json.loads() zamienia tekst JSON na obiekt Pythona, dumps() wykonuje odwrotną operację.
        # read_text()/write_text() odczytują/zapisują tekst pliku, read_bytes() odczytuje surowe bajty.
        destination.write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": features,
            }),
            encoding="utf-8",
        )

        print(
            f"Rozdzielczosc {resolution}: "
            f"{len(features)} komorek -> {destination}"
        )


if __name__ == "__main__":
    main()