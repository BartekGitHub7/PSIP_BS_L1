"""Local vector layers, geodesy and Geoportal WMS for the PSIP map."""
from functools import lru_cache
from io import BytesIO
import math
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from PIL import Image
from pyproj import CRS, Geod, Transformer
import shapefile
from shapely import make_valid
from shapely.geometry import box, mapping, shape
from shapely.ops import transform
from shapely.strtree import STRtree

# Parametry układu EPSG:3857, transformacje współrzędnych i konfiguracja źródła WMS.
HALF_WORLD = 20037508.342789244
WORLD = 2 * HALF_WORLD
TILE_SIZE = 256
EXTENT = 4096
GEOD = Geod(ellps="WGS84")
TO_GEO = Transformer.from_crs(3857, 4326, always_xy=True)
ORTO_SOURCE = "Ortofotomapa: Geoportal / GUGiK"
ORTO_URL = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution"


# Wyznaczenie zasięgu kafelka na podstawie poziomu zoomu i jego indeksów x/y.
def tile_bounds(z, x, y):
    span = WORLD / 2**z
    left, top = x * span - HALF_WORLD, HALF_WORLD - y * span
    return left, top - span, left + span, top


# Pobranie ortofotomapy przez WMS GetMap i buforowanie ostatnich kafelków.
@lru_cache(maxsize=96)
def ortho_tile(z, x, y):
    params = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap",
                  LAYERS="Raster", STYLES="", CRS="EPSG:3857",
                  BBOX=",".join(map(str, tile_bounds(z, x, y))),
                  WIDTH=256, HEIGHT=256, FORMAT="image/jpeg")
    with urlopen(ORTO_URL + "?" + urlencode(params), timeout=6) as response:
        data = response.read(2_000_000)
    with Image.open(BytesIO(data)) as image:
        if image.size != (256, 256):
            raise ValueError("Nieoczekiwany rozmiar odpowiedzi WMS.")
        return image.convert("RGBA"), len(data), 0


# Budowa lokalnej warstwy wektorowej z obiektami, atrybutami, zasięgiem i indeksem STRtree.
def make_vector(name, features, fields, **extra):
    geometries = [geometry for geometry, _ in features]
    bounds = (min(g.bounds[0] for g in geometries), min(g.bounds[1] for g in geometries),
              max(g.bounds[2] for g in geometries), max(g.bounds[3] for g in geometries)) if geometries else None
    return dict(table=name, features=features, fields=fields, index=STRtree(geometries),
                bounds=bounds, is_grid=False, has_passability=False, **extra)


# Odczyt SHP wraz z atrybutami DBF oraz transformacja geometrii do EPSG:3857.
def read_shp(path, assumed_crs=None):
    path = Path(path)
    prj = path.with_suffix(".prj")
    source = CRS.from_user_input(prj.read_text(encoding="utf-8-sig") if prj.exists() else assumed_crs)
    project = Transformer.from_crs(source, 3857, always_xy=True).transform
    cpg = path.with_suffix(".cpg")
    encoding = cpg.read_text(encoding="ascii").strip() if cpg.exists() else "utf-8"
    if encoding.isdigit():
        encoding = "cp" + encoding
    with shapefile.Reader(str(path), encoding=encoding) as reader:
        fields = [field[0] for field in reader.fields[1:]]
        features = [(transform(project, shape(record.shape.__geo_interface__)), record.record.as_dict())
                    for record in reader.iterShapeRecords() if record.shape.shapeType != shapefile.NULL]
    return make_vector(path.stem, [(g, a) for g, a in features if not g.is_empty], fields)


# Zapis punktów do SHP wraz z informacją o układzie i kodowaniu; bez nadpisywania zestawu plików.
def write_points(path, features):
    path = Path(path).with_suffix(".shp")
    if any(path.with_suffix(ext).exists() for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg")):
        raise ValueError("Wybierz nową nazwę zestawu SHP.")
    with shapefile.Writer(str(path), shapeType=shapefile.POINT, encoding="utf-8") as writer:
        writer.field("id", "N", size=12)
        for geometry, properties in features:
            writer.point(geometry.x, geometry.y)
            writer.record(properties["id"])
    path.with_suffix(".prj").write_text(CRS.from_epsg(3857).to_wkt("WKT1_ESRI"), encoding="utf-8")
    path.with_suffix(".cpg").write_text("UTF-8", encoding="ascii")
    return path


# Wybór geometrii z indeksu przestrzennego, przycięcie do kafelka i przygotowanie do renderowania.
def vector_tile(layer, z, x, y, paint):
    left, bottom, right, top = tile_bounds(z, x, y)
    span = right - left
    margin = span / 64
    clip = box(left - margin, bottom - margin, right + margin, top + margin)
    def project(mx, my, mz=None):
        return ((mx - left) * EXTENT / span, (my - bottom) * EXTENT / span)
    features = []
    for idx in sorted(layer["index"].query(clip)):
        geometry = layer["features"][idx][0]
        if not geometry.is_valid:
            geometry = make_valid(geometry)
        clipped = geometry.intersection(clip)
        if not clipped.is_empty:
            features.append(dict(geometry=mapping(transform(project, clipped))))
    return paint(features, layer["color"]), 0, len(features)


# Obliczenie odległości geodezyjnej na elipsoidzie i dobranie długości podziałki mapy.
def distance(start, end):
    a, b = TO_GEO.transform(*start), TO_GEO.transform(*end)
    return GEOD.inv(*a, *b)[2]


def scale_bar(center, zoom, pixels=110):
    resolution = WORLD / (TILE_SIZE * 2**zoom)
    x, y = center[0] * WORLD - HALF_WORLD, HALF_WORLD - center[1] * WORLD
    metres = distance((x, y), (x + pixels * resolution, y))
    if not math.isfinite(metres) or metres <= 0:
        return 0, ""
    magnitude = 10**math.floor(math.log10(metres))
    length = max(magnitude * v for v in (1, 2, 5) if magnitude * v <= metres)
    return pixels * length / metres, f"{length / 1000:g} km" if length >= 1000 else f"{length:g} m"
