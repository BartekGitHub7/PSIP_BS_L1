"""PSIP: mapa przejezdnosci na siatkach H3 R6/R7/R8.
Wizualizacja od -1 do 1; BDOT pozostaje w bazie jako zrodlo obliczen.
Kafelki MVT z PostGIS bez serwera HTTP i pobierania pelnych warstw.
"""
# Importy: matematyka, obsługa okna Tkinter, połączenie z bazą, dekodowanie MVT i renderowanie obrazów.
import math
from iop_display import (passability_color, legend_value, preview_value, load_preview, NO_DATA_COLOR, RAMP)
import json
import argparse
import sys
from pathlib import Path as FilePath
import queue
import re
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import psycopg
from psycopg import sql
import mapbox_vector_tile
from PIL import Image, ImageTk, ImageDraw
from shapely.geometry import shape
from shapely.geometry.polygon import orient
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PathCollection, LineCollection
from matplotlib.path import Path

# The source checkout and the Windows bundle use the same IOP model.
# append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
# Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
# resolve() ustala ścieżkę bezwzględną; with_name()/with_suffix() zmieniają nazwę/rozszerzenie ścieżki.
# sys.path.insert(0, ...) umieszcza katalog na początku ścieżki wyszukiwania importów Pythona.
sys.path.insert(0, str(FilePath(__file__).resolve().parents[1]))
from map_tools import MapTools
from map_layers import HALF_WORLD, WORLD, TILE_SIZE, EXTENT, ORTO_SOURCE, ortho_tile, scale_bar, tile_bounds, vector_tile

# Konfiguracja mapy: kolory, parametry kafelków w Web Mercator i limity pamięci podręcznej.
COLORS = ["#70a9d1", "#e49b55", "#86b875", "#b28bc4", "#df7777"]
BUFFER = 64
CACHE_LIMIT = 192  # około 48 MiB obrazów RGBA
# Queue przekazuje wyniki między wątkami; ThreadPoolExecutor zarządza pulą; Lock synchronizuje dostęp.
RENDER_LOCK = threading.Lock()  # Matplotlib nie jest bezpieczny wielowątkowo


# set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
THEME = dict(bg="#0b1120", panel="#111c2e", surface="#19283e",
             hover="#243952", border="#2a3b52", text="#e6edf7",
             muted="#94a3b8", accent="#38bdf8", map="#0f172a")


# copy() tworzy płytką kopię; deepcopy() kopiuje także zagnieżdżone obiekty.
DARK_THEME = THEME.copy()
# set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
LIGHT_THEME = dict(bg="#f1f5f9", panel="#ffffff", surface="#e2e8f0",
                   hover="#cbd5e1", border="#94a3b8", text="#172033",
                   muted="#475569", accent="#0369a1", map="#e5edf4")


# Wygląd aplikacji: generowanie ikony i konfiguracja motywu interfejsu.
def application_icon():
    """Ikona generowana z geometrii, bez zewnętrznych zasobów."""
    # Pillow tworzy/odczytuje obrazy; PhotoImage opakowuje obraz w format wyświetlany przez Tkinter.
    image = Image.new("RGBA",(256,256),(0,0,0,0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((4,4,252,252),radius=54,fill=THEME["bg"])
    for cx,cy,color in [(87,88,"#164e63"),(163,88,"#0c4a6e"),(125,155,"#0891b2")]:
        # Funkcje math: floor zaokrągla w dół, log2/log10 liczą logarytm, radians przelicza stopnie, copysign kopiuje znak.
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        points=[(cx+47*math.cos(math.radians(a)),cy+47*math.sin(math.radians(a)))
                for a in (30,90,150,210,270,330)]
        draw.polygon(points,fill=color)
        draw.line(points+[points[0]],fill=THEME["accent"],width=5,joint="curve")
    return image


def apply_dark_theme(root):
    root.configure(background=THEME["bg"])
    root.option_add("*Font", "{Segoe UI} 10")
    root.option_add("*Menu.background",THEME["panel"])
    root.option_add("*Menu.foreground",THEME["text"])
    root.option_add("*Menu.activeBackground",THEME["surface"])
    root.option_add("*Menu.activeForeground",THEME["accent"])
    root.option_add("*Menu.borderWidth",0)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",background=THEME["panel"],foreground=THEME["text"],
                    font=("Segoe UI",10),bordercolor=THEME["border"],
                    lightcolor=THEME["border"],darkcolor=THEME["border"])
    style.configure("TFrame",background=THEME["panel"])
    style.configure("Header.TFrame",background=THEME["bg"])
    style.configure("TLabel",background=THEME["panel"],foreground=THEME["text"])
    style.configure("Muted.TLabel",foreground=THEME["muted"])
    style.configure("Brand.TLabel",background=THEME["bg"],font=("Segoe UI",22,"bold"))
    style.configure("BrandSub.TLabel",background=THEME["bg"],foreground=THEME["muted"],font=("Segoe UI",10))
    style.configure("Badge.TLabel",background=THEME["surface"],foreground=THEME["accent"],padding=(12,6),font=("Segoe UI",9,"bold"))
    style.configure("Title.TLabel",font=("Segoe UI",11,"bold"))
    style.configure("TButton",padding=(12,9),background=THEME["surface"],
                    foreground=THEME["text"],borderwidth=0,focusthickness=1,
                    focuscolor=THEME["accent"],font=("Segoe UI",10))
    style.map("TButton",background=[("disabled",THEME["panel"]),("pressed",THEME["border"]),("active",THEME["hover"])],
              foreground=[("disabled","#66758b")])
    style.configure("Primary.TButton",background=THEME["accent"],foreground=THEME["bg"],font=("Segoe UI",10,"bold"))
    style.map("Primary.TButton",background=[("disabled",THEME["surface"]),("pressed","#0284c7"),("active","#7dd3fc")],
              foreground=[("disabled",THEME["muted"]),("!disabled",THEME["bg"])])
    style.configure("Danger.TButton",foreground="#fda4af")
    style.map("Danger.TButton",background=[("active","#4c2435")])
    style.configure("TEntry",fieldbackground=THEME["bg"],foreground=THEME["text"],
                    insertcolor=THEME["accent"],padding=7,borderwidth=1)
    style.map("TEntry",bordercolor=[("focus",THEME["accent"])])
    style.configure("TCombobox", fieldbackground=THEME["bg"], foreground=THEME["text"])
    style.map("TCombobox", fieldbackground=[("readonly", THEME["bg"])],
              foreground=[("readonly", THEME["text"])])
    root.option_add("*TCombobox*Listbox.background", THEME["bg"])
    root.option_add("*TCombobox*Listbox.foreground", THEME["text"])
    style.configure("Treeview",background=THEME["bg"],fieldbackground=THEME["bg"],
                    foreground=THEME["text"],rowheight=32,borderwidth=0)
    style.map("Treeview",background=[("selected","#164e63")],foreground=[("selected","#f0f9ff")])
    style.configure("Treeview.Heading",background=THEME["surface"],foreground=THEME["muted"],
                    padding=(8,9),font=("Segoe UI",9,"bold"),relief="flat")
    style.map("Treeview.Heading",background=[("active",THEME["hover"])])
    style.configure("TScrollbar",background=THEME["surface"],troughcolor=THEME["bg"],
                    arrowcolor=THEME["muted"],borderwidth=0)
    style.configure("TPanedwindow",background=THEME["border"])
    style.configure("TLabelframe",background=THEME["panel"],bordercolor=THEME["border"],borderwidth=1)
    style.configure("TLabelframe.Label",background=THEME["panel"],foreground=THEME["muted"],font=("Segoe UI",9,"bold"))
    style.configure("Status.TLabel",background=THEME["bg"],foreground=THEME["muted"],padding=(14,8),font=("Segoe UI",9))
    # Pillow tworzy/odczytuje obrazy; PhotoImage opakowuje obraz w format wyświetlany przez Tkinter.
    root._app_icon = ImageTk.PhotoImage(application_icon(),master=root)
    root.iconphoto(True,root._app_icon)
    if sys.platform == "win32":
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        # Tkinter after() planuje wywołanie w pętli zdarzeń po podanej liczbie ms; after_cancel() je anuluje.
        root.after(100, lambda: dark_titlebar(root))


def dark_titlebar(window):
    if sys.platform != "win32":
        return
    # try/except obsługuje wyjątki; pozwala przechwycić błąd zamiast niekontrolowanie zakończyć program.
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
        enabled = ctypes.c_int(int(not getattr(window, "light_theme", False)))
        for attribute in (20,19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,attribute,ctypes.byref(enabled),ctypes.sizeof(enabled))
            if result == 0:
                break
    except (AttributeError,OSError):
        pass


# Odczyt metadanych warstwy z PostGIS: geometria, układ współrzędnych, zasięg i dostępne atrybuty.
def describe_layer(connection, row, settings):
    schema, table, geom, srid = row
    srid = int(srid)
    if srid <= 0:
        # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
        raise ValueError(f"{schema}.{table}: nieznany SRID")
    display_name = f"{schema}.{table}"
    # Te konkretne widoki utworzono wcześniej jako aliasy naszych tabel H3.
    # re.search szuka dopasowania w napisie; re.fullmatch wymaga dopasowania całego napisu.
    match = re.fullmatch(r"h3_r([678])_(2180|3857)", table)
    if schema == "grid" and match:
        # group() pobiera fragment dopasowany przez wyrażenie regularne; numer oznacza grupę nawiasową.
        source = f"h3_r{match.group(1)}"
        # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
        # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
        source_row = connection.execute(
            "SELECT f_geometry_column, srid FROM public.geometry_columns "
            "WHERE f_table_schema=%s AND f_table_name=%s", (schema, source)
        ).fetchone()
        if source_row:
            table, (geom, srid) = source, source_row
            srid = int(srid)
    # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
    columns = {r[0] for r in connection.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema=%s AND table_name=%s", (schema, table)
    )}
    # iter() tworzy iterator; next() pobiera następny element lub podaną wartość domyślną.
    identity = next((c for c in ("h3_id", "ogc_fid", "fid", "id") if c in columns), None)
    if identity is None:
        raise ValueError(f"{display_name}: brak kolumny ID (h3_id / ogc_fid / fid / id)")
    # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
    # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
    # ST_MakePoint() tworzy punkt, ST_SetSRID() nadaje oznaczenie układu bez transformacji, ST_Intersects() sprawdza przecięcie.
    q = sql.SQL("""
        WITH e AS (
            SELECT ST_Envelope(ST_Transform(ST_SetSRID(ST_Extent({geom})::geometry,
                   %s),3857)) AS g FROM {table}
        )
        SELECT ST_XMin(g), ST_YMin(g), ST_XMax(g), ST_YMax(g) FROM e
    """).format(geom=sql.Identifier(geom), table=sql.Identifier(schema, table))
    # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
    bounds = connection.execute(q, (srid,)).fetchone()
    # re.search szuka dopasowania w napisie; re.fullmatch wymaga dopasowania całego napisu.
    # copy() tworzy płytką kopię; deepcopy() kopiuje także zagnieżdżone obiekty.
    return dict(name=display_name, schema=schema, table=table, geom=geom,
                srid=srid, identity=identity, settings=dict(settings),
                is_grid=(schema == "grid" and bool(re.fullmatch(r"h3_r[678]",table))),
                has_passability=("przejezdnosc" in columns),
                has_coverage=("ot_adja_a_area_m2" in columns),
                bounds=None if bounds[0] is None else tuple(map(float, bounds)))


# Budowanie zapytania SQL dla kafelka wektorowego MVT. Nazwy tabel i kolumn składane są przez psycopg.sql.
def tile_query(layer):
    # Indeksowana kolumna po LEWEJ stronie && pozostaje bez transformacji.
    # Transformujemy bufor kafelka do SRID tabeli. Geometrię wybranych
    # obiektów transformujemy do 3857 dopiero do kodowania MVT.
    # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
    # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
    # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
    return sql.SQL("""
        WITH bounds AS (
            SELECT ST_TileEnvelope(%s,%s,%s) AS tile,
                   ST_Transform(ST_Segmentize(
                       ST_TileEnvelope(%s,%s,%s, margin => 64.0/4096),
                       %s), %s) AS search
        ), features AS (
            SELECT {id}::text AS id{value}{coverage},
                   ST_AsMVTGeom(ST_Transform(ST_Force2D(t.{geom}),3857),
                                b.tile,4096,64,true) AS geom
            FROM {table} t CROSS JOIN bounds b
            WHERE t.{geom} && b.search AND t.{geom} IS NOT NULL
        )
        SELECT ST_AsMVT(f,'features',4096,'geom')
        FROM features f WHERE f.geom IS NOT NULL
    """).format(id=sql.Identifier("t",layer["identity"]),
                 value=(sql.SQL(', t."przejezdnosc"::double precision AS przejezdnosc')
                        if layer.get("has_passability") else
                        sql.SQL(', NULL::double precision AS przejezdnosc'))
                        if layer.get("is_grid") else sql.SQL(""),
                 coverage=(sql.SQL(', t.ot_adja_a_area_m2 / NULLIF(ST_Area(t.{}),0) AS coverage').format(sql.Identifier(layer["geom"]))
                           if layer.get("is_grid") and layer.get("has_coverage") and layer["srid"]==2180 else sql.SQL("")),
                 geom=sql.Identifier(layer["geom"]),
                 table=sql.Identifier(layer["schema"],layer["table"]))


def tile_intersects(bounds, z, x, y):
    if bounds is None:
        return True
    left, bottom, right, top = tile_bounds(z, x, y)
    xmin, ymin, xmax, ymax = bounds
    margin = (right - left) * BUFFER / EXTENT
    return (left <= xmax + margin and right >= xmin - margin
            and bottom <= ymax + margin and top >= ymin - margin)


# Pobieranie kafelka zależnie od źródła: WMS, lokalna warstwa wektorowa lub PostGIS.
def fetch_tile(layer, z, x, y):
    # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
    if layer.get("ortho"):
        return ortho_tile(z, x, y)
    if "features" in layer:
        return vector_tile(layer, z, x, y, paint_tile)
    # Kilkanaście odcinków na bok: bezpieczniejsza transformacja obwiedni
    # z Mercatora do lokalnego układu niż transformacja samych narożników.
    segment = WORLD / (2**z) / 16
    # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
    # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
    with psycopg.connect(**layer["settings"]) as connection:
        # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
        blob = connection.execute(tile_query(layer),
            (z,x,y,z,x,y,segment,layer["srid"])).fetchone()[0]
    blob = bytes(blob) if blob else b""
    # decode() rozpakowuje binarny kafelek MVT do struktur Pythona zawierających obiekty i atrybuty.
    features = [] if not blob else mapbox_vector_tile.decode(blob)["features"]["features"]
    for feature in features:
        # setdefault() pobiera lub tworzy klucz; pop() usuwa i zwraca wskazany element.
        props=feature.setdefault('properties',{})
        # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
        props['przejezdnosc'],props['coverage']=preview_value(layer,props.get('id'),props.get('przejezdnosc'),props.get('coverage'))
    image=paint_tile(features, layer['color'], layer.get('is_grid',False),
                     layer.get('scale_mode','reference'),layer.get('low_threshold',0.1))
    if layer.get('context'):
        for table,color in [('ot_skdr_l','#242424'),('ot_swrs_l','#0066cc')]:
            context=dict(layer,schema='bdot',table=table,identity='ogc_fid',geom='geom',is_grid=False,has_passability=False,has_coverage=False)
            # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
            # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
            with psycopg.connect(**layer['settings']) as connection:
                overlay=connection.execute(tile_query(context),(z,x,y,z,x,y,segment,layer['srid'])).fetchone()[0]
            overlay=bytes(overlay) if overlay else b''
            context_features=[] if not overlay else mapbox_vector_tile.decode(overlay)['features']['features']
            image.alpha_composite(paint_tile(context_features,color))
            blob+=overlay
    return image,len(blob),len(features)


# Przygotowanie geometrii do rysowania: poligony (także z otworami), linie i punkty.
def polygon_patch(polygon):
    polygon = orient(polygon, sign=1.0)
    vertices = []
    codes = []

    for ring in [polygon.exterior, *polygon.interiors]:
        coordinates = list(ring.coords)
        # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
        vertices.extend((x, y) for x, y, *_ in coordinates)
        codes.extend(
            [Path.MOVETO]
            + [Path.LINETO] * (len(coordinates) - 2)
            + [Path.CLOSEPOLY]
        )

    # Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
    return Path(vertices, codes)


def collect_parts(geometry, polygons, lines, points):
    if geometry is None or geometry.is_empty:
        return

    kind = geometry.geom_type

    if kind == "Polygon":
        polygons.append(polygon_patch(geometry))
    elif kind in ("LineString", "LinearRing"):
        lines.append([(x, y) for x, y, *_ in geometry.coords])
    elif kind == "Point":
        points.append((geometry.x, geometry.y))
    # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            collect_parts(part, polygons, lines, points)


# Renderowanie kafelka do obrazu; dobór koloru i oznaczanie braku danych lub niskiego pokrycia.
def paint_tile(features, color, thematic=False, scale_mode="reference", low_threshold=0.1):
    polygons, lines, points = [], [], []
    polygon_colors, line_colors, point_colors = [], [], []
    low_polygons=[]
    # Dekoder domyślnie zwraca oś Y skierowaną w górę.
    for feature in features:
        np,nl,nt = len(polygons),len(lines),len(points)
        feature_color = (passability_color(feature.get("properties",{}).get("przejezdnosc"),scale_mode)
                         if thematic else color)
        # Shapely shape() tworzy geometrię z mapowania GeoJSON, mapping() odwrotnie, make_valid() naprawia niepoprawną geometrię.
        collect_parts(shape(feature["geometry"]), polygons, lines, points)
        coverage=feature.get('properties',{}).get('coverage')
        if thematic and coverage is not None and coverage < low_threshold:
            low_polygons.extend(polygons[np:])
        polygon_colors.extend([feature_color]*(len(polygons)-np))
        line_colors.extend([feature_color]*(len(lines)-nl))
        point_colors.extend([feature_color]*(len(points)-nt))
    with RENDER_LOCK:
        # Matplotlib Figure przechowuje rysunek; CanvasAgg/Pdf renderuje go do obrazu/PDF, kolekcje grupują obiekty graficzne.
        fig = Figure(figsize=(TILE_SIZE/100, TILE_SIZE/100), dpi=100)
        fig.patch.set_alpha(0)
        ax = fig.add_axes([0,0,1,1])
        ax.set_axis_off()
        ax.patch.set_alpha(0)
        ax.set_xlim(0,EXTENT)
        ax.set_ylim(0,EXTENT)
        if polygons:
            # Matplotlib Figure przechowuje rysunek; CanvasAgg/Pdf renderuje go do obrazu/PDF, kolekcje grupują obiekty graficzne.
            ax.add_collection(PathCollection(polygons, facecolors=polygon_colors,
                edgecolors="#3d4855", linewidths=0.55, antialiaseds=False), autolim=False)
        if low_polygons:
            ax.add_collection(PathCollection(low_polygons,facecolors='none',edgecolors='#444444',
                              linewidths=0.7,hatch='///'),autolim=False)
        if lines:
            ax.add_collection(LineCollection(lines, colors=line_colors,
                linewidths=0.85, antialiaseds=False), autolim=False)
        if points:
            ax.scatter([p[0] for p in points], [p[1] for p in points],
                       s=8, c=point_colors, edgecolors="#64748b", linewidths=0.3)
        ax.set_xlim(0,EXTENT)
        ax.set_ylim(0,EXTENT)
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        image = Image.frombuffer("RGBA", (TILE_SIZE,TILE_SIZE),
                                 canvas.buffer_rgba(), "raw", "RGBA", 0, 1).copy()
        fig.clear()
        return image


# Główna klasa aplikacji: stan mapy, kontrolki GUI, obsługa zdarzeń i zadania w tle.
class GISApp(MapTools, tk.Tk):
    def __init__(self):
        super().__init__()
        apply_dark_theme(self)
        self.title("PSIP Map — analiza terenu")
        self.geometry("1360x860")
        self.minsize(1080,700)
        self.layers = []
        self.style_revision=0
        self.preview_data=None
        self.low_threshold=0.1
        # Zmienne Tkinter przechowują wartości kontrolek; get()/set() odczytują i ustawiają ich stan.
        self.scale_mode=tk.StringVar(value="reference")
        self.context_map=tk.BooleanVar(value=False)
        self.source_info=tk.StringVar(value="Źródło IOP: PostGIS")
        self.last_settings = {}
        self.ortho_error = ""
        # Queue przekazuje wyniki między wątkami; ThreadPoolExecutor zarządza pulą; Lock synchronizuje dostęp.
        self.events = queue.Queue()
        self.tile_events = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.pending = set()
        self.cache = OrderedDict()
        self.photos = []
        self.visible_keys = set()
        self.serial = 0
        self.busy = False
        self.closing = False
        self.zoom_level = 9
        self.center = (21.0/360+0.5, 0.33)
        self.drag = None
        self.pan_origin = None
        self.pan_moved = False
        self.selected_hexagon = None
        self.timer = None
        self.error_keys = set()
        self.tile_errors = 0
        self.last_error = ""
        self.bytes_received = 0
        self.status = tk.StringVar(value="Gotowe | MVT | mapa EPSG:3857")
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        header = ttk.Frame(self,style="Header.TFrame",padding=(20,14))
        # pack()/grid() rozmieszczają kontrolki w kontenerze według wybranych zasad.
        header.pack(fill="x")
        ttk.Label(header,text="PSIP MAP",style="Brand.TLabel").pack(side="left")
        ttk.Label(header,text="Analiza terenu  /  powiat radomszczański",style="BrandSub.TLabel").pack(side="left",padx=20)
        ttk.Label(header,text="POSTGIS  ·  MVT",style="Badge.TLabel").pack(side="right")
        toolbar = ttk.Frame(self,padding=(16,10))
        toolbar.pack(fill="x",pady=(0,1))
        self.add_button = ttk.Button(toolbar,text="Zaloguj do PostGIS",style="Primary.TButton",command=self.open_database)
        self.add_button.pack(side="left")
        ttk.Button(toolbar,text="Dopasuj widok",command=self.fit_layers).pack(side="left",padx=(10,4))
        ttk.Button(toolbar,text="Odśwież mapę",command=self.clear_cache).pack(side="left",padx=4)
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        ttk.Button(toolbar,text="＋",width=3,command=lambda:self.change_zoom(1)).pack(side="left",padx=(16,4))
        ttk.Button(toolbar,text="−",width=3,command=lambda:self.change_zoom(-1)).pack(side="left")
        ttk.Label(toolbar,text="Przesuwanie: lewy przycisk   ·   Zoom: kółko",style="Muted.TLabel").pack(side="right",padx=8)
        tools_bar = ttk.Frame(self, padding=(14, 0))
        tools_bar.pack(fill="x")
        layout = ttk.Panedwindow(self,orient="horizontal")
        layout.pack(fill="both",expand=True)
        side_holder=ttk.Frame(layout,width=340)
        layout.add(side_holder,weight=0)
        self.sidebar_canvas=tk.Canvas(side_holder,width=320,bg=THEME['panel'],highlightthickness=0)
        side_scroll=ttk.Scrollbar(side_holder,orient='vertical',command=self.sidebar_canvas.yview)
        self.sidebar_canvas.configure(yscrollcommand=side_scroll.set)
        side_scroll.pack(side='right',fill='y')
        self.sidebar_canvas.pack(side='left',fill='both',expand=True)
        sidebar = ttk.Frame(self.sidebar_canvas,padding=(14,14),width=320)
        side_window=self.sidebar_canvas.create_window((0,0),window=sidebar,anchor='nw')
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        # bind() wiąże zdarzenie z funkcją obsługi, trace_add() reaguje na zmianę zmiennej Tkinter.
        sidebar.bind('<Configure>',lambda e:self.sidebar_canvas.configure(scrollregion=self.sidebar_canvas.bbox('all')))
        self.sidebar_canvas.bind('<Configure>',lambda e:self.sidebar_canvas.itemconfigure(side_window,width=e.width))
        ttk.Label(sidebar,text="WARSTWY MAPY",style="Title.TLabel").pack(anchor="w")
        ttk.Label(sidebar,text="R6, R7 i R8 mogą być widoczne razem. Kropka włącza/wyłącza warstwę. Wyższe warstwy zasłaniają niższe.",
                   wraplength=290,style="Muted.TLabel").pack(anchor="w",pady=(8,10))
        self.layer_tree = ttk.Treeview(sidebar,columns=("show","name"),show="tree headings",
                                      selectmode="browse",height=8)
        self.layer_tree.column("#0", width=47, stretch=False)
        self.layer_tree.heading("show",text="✓")
        self.layer_tree.heading("name",text="Warstwa / legenda")
        self.layer_tree.column("show",width=35,stretch=False,anchor="center")
        self.layer_tree.column("name",width=175)
        self.layer_tree.pack(fill="x",pady=(0,10))
        self.layer_tree.bind("<<TreeviewSelect>>", lambda _: self.update_layer_info())
        self.layer_tree.bind("<ButtonRelease-1>", self.layer_clicked)
        self.layer_tree.bind("<Return>", self.layer_clicked)
        self.init_tools(tools_bar, sidebar)
        self.legend_icons = []
        ttk.Button(sidebar,text="Tabela wybranej warstwy",command=self.show_attributes).pack(fill="x",pady=(0,5))
        self.layer_info = tk.StringVar(value="Połącz się z bazą, aby wczytać siatki H3.")
        ttk.Label(sidebar,textvariable=self.layer_info,wraplength=290,style="Muted.TLabel").pack(anchor="w",pady=8)
        selected_frame = ttk.LabelFrame(sidebar,text="WYBRANY HEKSAGON",padding=12)
        selected_frame.pack(fill="x",pady=(8,6))
        self.cell_info = tk.StringVar(value="Kliknij heksagon na mapie, aby zobaczyć ID i wartość przejezdności.")
        ttk.Label(selected_frame,textvariable=self.cell_info,wraplength=270).pack(anchor="w")
        legend = ttk.LabelFrame(sidebar,text="PRZEJEZDNOŚĆ · −1 DO +1",padding=12)
        legend.pack(fill="x",pady=6)
        ttk.Radiobutton(legend,text='Referencyjna −1…+1',variable=self.scale_mode,value='reference').pack(anchor='w')
        ttk.Radiobutton(legend,text='Kontrastowa −0,5…+0,5',variable=self.scale_mode,value='contrast').pack(anchor='w')
        # trace_add('write', ...) wywołuje funkcję po zmianie wartości StringVar; lambda *_ przyjmuje dodatkowe argumenty zdarzenia.
        self.scale_mode.trace_add('write',lambda *_:self.change_display())
        self.legend_bar=tk.Canvas(legend,width=240,height=48,bg=THEME['panel'],highlightthickness=0)
        self.legend_bar.pack(fill='x',pady=4)
        self.legend_note=tk.StringVar()
        ttk.Label(legend,textvariable=self.legend_note,wraplength=270,style='Muted.TLabel').pack(anchor='w')
        ttk.Label(legend,text='Szary = brak IOP • /// = małe pokrycie',wraplength=270).pack(anchor='w',pady=4)
        ttk.Checkbutton(legend,text='Tło lokalne: drogi / cieki BDOT',variable=self.context_map,command=self.change_display).pack(anchor='w')
        ttk.Label(legend,text='Drogi: czarne; cieki: niebieskie',style='Muted.TLabel').pack(anchor='w')
        ttk.Button(sidebar,text='Wczytaj wyniki dry-run…',command=self.open_preview).pack(fill='x',pady=(6,2))
        ttk.Button(sidebar,text='Pokaż wyniki z PostGIS',command=self.use_database_scores).pack(fill='x')
        ttk.Label(sidebar,textvariable=self.source_info,wraplength=290,style='Muted.TLabel').pack(anchor='w',pady=5)
        self.draw_legend()
        def bind_sidebar_wheel(widget):
            def scroll(event):
                self.sidebar_canvas.yview_scroll(-1 if event.delta>0 else 1,'units')
                return 'break'
            widget.bind('<MouseWheel>',scroll)
            # Metody winfo_* odczytują informacje o kontrolkach: istnienie, dzieci, wymiary lub klasę.
            for child in widget.winfo_children():bind_sidebar_wheel(child)
        bind_sidebar_wheel(sidebar)
        map_panel = ttk.Frame(layout)
        layout.add(map_panel,weight=1)
        map_heading = ttk.Frame(map_panel,padding=(14,10))
        map_heading.pack(fill="x")
        ttk.Label(map_heading,text="MAPA",style="Title.TLabel").pack(side="left")
        ttk.Label(map_heading,text="EPSG:3857",style="Muted.TLabel").pack(side="right")
        self.map = tk.Canvas(map_panel,bg=THEME["map"],highlightthickness=0)
        self.map.pack(fill="both",expand=True)
        self.map.bind("<Motion>", self.cursor_moved)
        self.bind("<Escape>", self.cancel_map_mode)
        self.map.bind("<Configure>",lambda e:self.schedule_draw())
        self.map.bind("<ButtonPress-1>",self.pan_start)
        self.map.bind("<B1-Motion>",self.pan_move)
        self.map.bind("<ButtonRelease-1>",self.pan_end)
        self.map.bind("<MouseWheel>",self.wheel)
        self.map.bind("<Button-4>",lambda e:self.change_zoom(1,e.x,e.y))
        self.map.bind("<Button-5>",lambda e:self.change_zoom(-1,e.x,e.y))
        ttk.Label(self,textvariable=self.status,style="Status.TLabel").pack(fill="x")
        self.schedule_draw()
        # Tkinter after() planuje wywołanie w pętli zdarzeń po podanej liczbie ms; after_cancel() je anuluje.
        self.after(100,self.process_events)
        self.after(50,self.process_tiles)

    # Legenda i źródło wyników: skale barw oraz przełączanie podglądu i odczytu z bazy.
    def draw_legend(self):
        mode=self.scale_mode.get()
        bar=self.legend_bar
        bar.delete('all')
        for x in range(240):
            bar.create_line(x,0,x,18,fill=passability_color(legend_value(-1+2*x/239,mode),mode))
        for i in range(5):
            position=-1+i/2
            x=round(i*239/4)
            bar.create_line(x,19,x,24,fill=THEME['text'])
            bar.create_text(x,35,text=f'{legend_value(position,mode):+.2f}',fill=THEME['text'],anchor='w' if i==0 else 'e' if i==4 else 'center',font=('Segoe UI',8))
        self.legend_note.set('Referencyjna: liniowo −1…+1.' if mode=='reference' else
            'Kontrast: stały zakres −0,50…+0,50; gamma 0,65. Barwy nasycone dla IOP ≤−0,50 i ≥+0,50. Wartości IOP bez zmian.')

    def change_display(self):
        self.style_revision+=1
        self.cache.clear()
        self.error_keys.clear()
        for layer in self.layers:
            layer.update(scale_mode=self.scale_mode.get(),context=self.context_map.get(),low_threshold=self.low_threshold,
                         preview=None if self.preview_data is None else self.preview_data.get(layer['table'],{}))
        self.draw_legend()
        # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
        if hasattr(self, 'layer_tree'):
            selected = self.selected_layer()
            self.refresh_layer_tree(selected['key'] if selected else None)
        self.schedule_draw()

    def open_preview(self):
        layers = [layer for layer in self.layers if layer['is_grid']]
        if not layers:
            messagebox.showinfo('Dry-run','Najpierw połącz z siatkami H3 w env-test.')
            return
        folder=filedialog.askdirectory(title='Katalog z report.json i trzema plikami CSV')
        if not folder:
            return
        def work():
            datasets,low,report=load_preview(folder)
            for layer in layers:
                if int(layer['settings'].get('port',0))!=5444 or layer['settings'].get('host') not in ('localhost','127.0.0.1'):
                    raise ValueError('Dry-run dozwolony tylko dla lokalnego env-test (5444).')
                expected=report.get('source_fingerprints',{}).get(layer['table'])
                if not expected:
                    raise ValueError('Raport nie ma odcisków danych. Uruchom aktualny dry-run.')
                # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
                with psycopg.connect(**layer['settings']) as conn:
                    # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
                    # to_jsonb()/jsonb_build_object() tworzą JSONB; string_agg() skleja wartości, md5() liczy skrót kontrolny.
                    actual=conn.execute(sql.SQL("SELECT md5(string_agg(to_jsonb(h)::text, '' ORDER BY h3_id)) FROM {} h").format(sql.Identifier('grid',layer['table']))).fetchone()[0]
                if actual!=expected:
                    raise ValueError('Dane w bazie zmieniły się od dry-run. Przelicz raport.')
            return datasets,low
        def finished(result):
            self.preview_data,self.low_threshold=result
            self.source_info.set('Źródło IOP: DRY-RUN (lokalny CSV)\n'+FilePath(folder).name)
            self.cell_info.set('Podgląd dry-run. Kliknij heksagon, aby odczytać IOP i kryteria.')
            self.change_display()
        self.run_background(work,finished)

    def use_database_scores(self):
        self.preview_data=None
        self.low_threshold=0.1
        self.source_info.set('Źródło IOP: PostGIS')
        self.cell_info.set('Wyniki zapisane w bazie; kliknij heksagon.')
        self.change_display()

    # Asynchroniczne zadania i kolejka wyników. Aktualizacje kontrolek są obsługiwane w głównym wątku Tkinter.
    def run_background(self, work, finished, failed=None):
        if self.busy:
            messagebox.showinfo("Trwa operacja", "Poczekaj na jej zakończenie.")
            return

        self.busy = True
        self.add_button.configure(state="disabled")

        def worker():
            try:
                result = work()
                self.events.put((finished, result, None, failed))
            except Exception as error:
                self.events.put((finished, None, str(error), failed))

        threading.Thread(target=worker, daemon=True).start()

    def process_events(self):
        try:
            while True:
                callback, result, error, failed = self.events.get_nowait()
                self.busy = False
                self.add_button.configure(state="normal")

                if error:
                    self.status.set("Operacja zakończona błędem")
                    messagebox.showerror("Błąd", error)
                    if failed:
                        failed()
                else:
                    callback(result)
        except queue.Empty:
            pass

        self.after(100, self.process_events)

    # Okno logowania do PostgreSQL: sprawdzenie połączenia i pobranie dostępnych siatek.
    def open_database(self):
        """Tylko polaczenie i wybor siatek H3; bez katalogu warstw BDOT."""
        if self.auth_button.instate(("!disabled",)):
            self.logout_dialog()
            return
        dialog, form = self.modal("Zaloguj do PostGIS")
        dialog.geometry("420x330")
        defaults = [
            ("Host","localhost"),("Port","5446"),("Baza","psip"),
            ("Użytkownik","psip"),("Hasło",""),
        ]
        fields = {}
        # enumerate() zwraca pary (indeks, element); start ustala pierwszy indeks.
        for idx,(label,default) in enumerate(defaults):
            ttk.Label(form,text=label).grid(row=idx,column=0,sticky="w",pady=7)
            var=tk.StringVar(value=self.last_settings.get(label,default))
            fields[label]=var
            ttk.Entry(form,textvariable=var,show="*" if label=="Hasło" else "",
                      width=26).grid(row=idx,column=1,sticky="ew",padx=10,pady=7)
        form.columnconfigure(1,weight=1)

        def connect():
            try:
                # strip() usuwa białe znaki z obu końców napisu; nie usuwa znaków ze środka.
                settings=dict(
                    host=fields["Host"].get().strip(),
                    port=int(fields["Port"].get()),
                    dbname=fields["Baza"].get().strip(),
                    user=fields["Użytkownik"].get().strip(),
                    password=fields["Hasło"].get(),
                    connect_timeout=8,
                    options="-c default_transaction_read_only=on -c statement_timeout=60000",
                )
            except ValueError:
                messagebox.showerror("Błąd","Port musi być liczbą.",parent=dialog)
                return

            def work():
                with psycopg.connect(**settings) as connection:
                    rows=connection.execute(
                        """SELECT f_table_schema,f_table_name,f_geometry_column,srid
                           FROM public.geometry_columns
                           WHERE f_table_schema='grid'
                             AND f_table_name IN ('h3_r6','h3_r7','h3_r8')
                           ORDER BY f_table_name"""
                    ).fetchall()
                    if len({row[1] for row in rows})!=3:
                        raise ValueError("W bazie muszą istnieć siatki grid.h3_r6, h3_r7 i h3_r8.")
                    loaded = []
                    for row in rows:
                        layer = describe_layer(connection, row, settings)
                        layer["fields"] = [name for name, in connection.execute(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_schema=%s AND table_name=%s AND column_name<>%s "
                            "ORDER BY ordinal_position",
                            (layer["schema"], layer["table"], layer["geom"]))]
                        loaded.append(layer)
                    return loaded, connection.execute("SELECT current_user").fetchone()[0]

            def finished(result):
                loaded, user = result
                # Metody winfo_* odczytują informacje o kontrolkach: istnienie, dzieci, wymiary lub klasę.
                if not dialog.winfo_exists():
                    return
                # items() udostępnia pary klucz–wartość, keys() klucze, values() wartości słownika.
                self.last_settings={
                    label:var.get() for label,var in fields.items() if label!="Hasło"
                }
                fields["Hasło"].set("")
                self.active_user.set(user)
                self.auth_button.configure(state="normal")
                self.add_button.configure(text="Sesja PostGIS")
                self.layers[:] = [layer for layer in self.layers if "features" in layer]
                self.preview_data=None
                self.low_threshold=0.1
                self.source_info.set("Źródło IOP: PostGIS")
                self.style_revision+=1
                self.cache.clear()
                self.error_keys.clear()
                self.pending.clear()
                for layer in loaded:
                    self.add_layer(layer)
                self.choose_resolution("h3_r8")
                self.fit_layers()
                self.cell_info.set("Kliknij heksagon, aby wyświetlić dokładną wartość.")
                self.status.set("Połączono z siatkami H3 — wybrano R8")
                dialog.destroy()

            self.status.set("Łączenie z siatkami H3…")
            self.run_background(work,finished)

        ttk.Button(form,text="Połącz",style="Primary.TButton",command=connect).grid(
            row=len(defaults),column=0,columnspan=2,sticky="ew",pady=(15,0)
        )

    # Zarządzanie warstwami: dodawanie, wybór rozdzielczości, lista warstw i dopasowanie widoku.
    def add_layer(self, layer):
        self.serial+=1
        local = "features" in layer
        layer.update(key=self.serial, color=COLORS[(self.serial-1) % len(COLORS)] if local else "#ffffff",
                     visible=tk.BooleanVar(value=local))
        layer.update(scale_mode=self.scale_mode.get(),context=self.context_map.get(),low_threshold=self.low_threshold,
                     preview=None if self.preview_data is None else self.preview_data.get(layer["table"],{}))
        self.layers.append(layer)
        self.refresh_layer_tree()

    def choose_resolution(self, name):
        """Włącz wybraną siatkę bez zmiany widoczności pozostałych warstw."""
        # iter() tworzy iterator; next() pobiera następny element lub podaną wartość domyślną.
        active=next((l for l in self.layers if l["table"]==name),None)
        if active is None:
            return
        active["visible"].set(True)
        self.cache.clear()
        self.error_keys.clear()
        self.selected_hexagon = None
        self.map.delete("selected_hex")
        self.refresh_layer_tree(active["key"])
        self.cell_info.set("Kliknij heksagon, aby odczytać przejezdność.")
        if active["bounds"]:
            self.fit_bounds([active["bounds"]])

    def selected_layer(self):
        selection=self.layer_tree.selection()
        # split() dzieli napis na listę części według separatora (domyślnie białych znaków).
        return next((l for l in self.layers
                     if selection and str(l["key"])==selection[0].split(":")[0]),None)

    def refresh_layer_tree(self, selected=None):
        for item in self.layer_tree.get_children():
            self.layer_tree.delete(item)
        self.legend_icons.clear()
        # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
        for layer in reversed(self.layers):
            key = str(layer["key"])
            self.layer_tree.insert("", "end", iid=key, open=True,
                values=("●" if layer["visible"].get() else "○", layer["table"]))
            swatch = Image.new("RGB", (28, 10), layer["color"])
            label = "Symbol warstwy"
            if layer["is_grid"]:
                mode = self.scale_mode.get()
                for x in range(28):
                    color = passability_color(legend_value(2*x/27-1, mode), mode)
                    ImageDraw.Draw(swatch).line((x, 0, x, 9), fill=color)
                label = "IOP ±1" if mode == "reference" else "IOP ±0,5 (nasycenie)"
            icon = ImageTk.PhotoImage(swatch, master=self)
            self.legend_icons.append(icon)
            self.layer_tree.insert(key, "end", iid=key+":legend", image=icon, values=("", label))
        if selected is None:
            active=next((l for l in self.layers if l["visible"].get()),None)
            selected=active["key"] if active else None
        if selected is not None and self.layer_tree.exists(str(selected)):
            self.layer_tree.selection_set(str(selected))
            self.layer_tree.focus(str(selected))
        self.update_layer_info()

    def update_layer_info(self):
        layer=self.selected_layer()
        if layer is None:
            self.layer_info.set("Połącz się z bazą, aby wczytać siatki H3.")
        elif "features" in layer:
            self.layer_info.set(f"{layer['table']} · {len(layer['features'])} obiektów · EPSG:3857")
        else:
            # lower()/upper() zmieniają wielkość liter; casefold() służy do porównań niezależnych od wielkości liter.
            self.layer_info.set(f"Aktywna siatka: {layer['table'].upper()}\n"
                "Przejezdność −1…+1; NULL = brak obliczeń."
                + ("" if layer["has_passability"] else
                   "\nBrak kolumny przejezdnosc — uruchom migrację SQL."))

    def layer_clicked(self,event=None):
        layer=self.selected_layer()
        if event and event.num == 1 and not self.layer_tree.identify_row(event.y):
            return
        # Kliknięcie symbolu widoczności przełącza tylko wybraną warstwę.
        if event and event.num == 1 and self.layer_tree.identify_column(event.x) == '#1':
            self.toggle_layer()
            return
        if layer and layer["is_grid"] and not layer["visible"].get():
            self.choose_resolution(layer["table"])

    def fit_selected(self):
        layer = self.selected_layer()
        if layer and layer["bounds"]:
            self.fit_bounds([layer["bounds"]])

    def fit_layers(self):
        self.fit_bounds([l["bounds"] for l in self.layers if l["visible"].get() and l["bounds"]])

    def fit_bounds(self,bounds):
        if not bounds:
            return
        # sum() sumuje wartości, min()/max() wybierają skrajne, abs() zwraca wartość bezwzględną.
        xmin,ymin = min(b[0] for b in bounds),min(b[1] for b in bounds)
        xmax,ymax = max(b[2] for b in bounds),max(b[3] for b in bounds)
        self.center = ((xmin+xmax)/2/WORLD+0.5, 0.5-(ymin+ymax)/2/WORLD)
        w,h = max(256,self.map.winfo_width()),max(256,self.map.winfo_height())
        fraction = max((xmax-xmin)/WORLD/w,(ymax-ymin)/WORLD/h,1e-10)
        if xmin == xmax and ymin == ymax:
            self.zoom_level = 17
            self.schedule_draw()
            return
        # Funkcje math: floor zaokrągla w dół, log2/log10 liczą logarytm, radians przelicza stopnie, copysign kopiuje znak.
        self.zoom_level = max(0,min(20,math.floor(math.log2(1/(fraction*TILE_SIZE*1.1)))))
        self.schedule_draw()

    # Odczyt atrybutów warstwy w osobnym oknie z obsługą stronicowania danych.
    def show_attributes(self):
        layer = self.selected_layer()
        if layer and "features" in layer:
            window, frame = self.modal("Atrybuty: " + layer["table"])
            table = ttk.Treeview(frame, columns=layer["fields"], show="headings")
            for field in layer["fields"]:
                table.heading(field, text=field)
                table.column(field, width=120)
            for _, attrs in layer["features"]:
                table.insert("", "end", values=[str(attrs.get(field, "")) for field in layer["fields"]])
            scroll = ttk.Scrollbar(frame, command=table.yview)
            table.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            table.pack(fill="both", expand=True)
            return
        if self.busy:
            messagebox.showinfo("Tabela", "Poczekaj na zakończenie bieżącej operacji.")
            return
        layer = self.selected_layer()
        if not layer:
            return
        dialog = tk.Toplevel(self)
        dialog.configure(background=THEME["panel"])
        dialog.after(100,lambda:dark_titlebar(dialog))
        dialog.title("Tabela — "+layer["name"])
        dialog.geometry("1000x470")
        columns = ("id","geom","przejezdnosc") if layer.get("is_grid") else ("id","geom")
        table = ttk.Treeview(dialog,columns=columns,show="headings")
        for col in columns:
            table.heading(col,text=col)
            table.column(col,width=600 if col=="geom" else 170,stretch=True)
        scroll = ttk.Scrollbar(dialog,command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        table.pack(fill="both",expand=True,padx=8,pady=8)
        info = ttk.Label(dialog,text="Geometria jako WKT w układzie tabeli źródłowej (skrócona w widoku).")
        info.pack(anchor="w",padx=8)
        nav = ttk.Frame(dialog,padding=8)
        nav.pack(fill="x")
        page = [0]
        loading = [False]
        def load(delta=0):
            if self.busy or loading[0] or not dialog.winfo_exists():
                return
            offset = max(0,page[0]+delta)
            loading[0] = True
            prev.configure(state="disabled")
            nxt.configure(state="disabled")
            def work():
                value = (sql.SQL(', "przejezdnosc"::double precision') if layer["has_passability"]
                         else sql.SQL(', NULL::double precision')) if layer.get("is_grid") else sql.SQL("")
                # ST_AsGeoJSON()/ST_AsText()/ST_AsEWKB() serializują geometrię do odpowiedniego formatu.
                query = sql.SQL("SELECT {id}::text, ST_AsText({geom}){value} FROM {table} "
                                "ORDER BY {id} LIMIT 101 OFFSET %s").format(
                    id=sql.Identifier(layer["identity"]),geom=sql.Identifier(layer["geom"]),
                    value=value,table=sql.Identifier(layer["schema"],layer["table"]))
                with psycopg.connect(**layer["settings"]) as connection:
                    return connection.execute(query,(offset*100,)).fetchall()
            def finished(rows):
                loading[0] = False
                if not dialog.winfo_exists():
                    return
                page[0] = offset
                table.delete(*table.get_children()) if table.get_children() else None
                for row in rows[:100]:
                    values = [str(row[0]), (row[1] or "NULL")[:200]]
                    if layer.get("is_grid"):
                        score,_=preview_value(layer,row[0],row[2])
                        values.append("NULL — brak danych" if score is None else f"{score:.4f}")
                    table.insert("","end",values=values)
                info.configure(text=f"Strona {offset+1} | {len(rows[:100])} rekordów | WKT skrócony do 200 znaków | "
                                    f"EPSG:{layer['srid']} | Źródło: {'DRY-RUN' if layer.get('preview') is not None else 'PostGIS'}")
                prev.configure(state="normal" if offset else "disabled")
                nxt.configure(state="normal" if len(rows)>100 else "disabled")
            def failed():
                loading[0] = False
                if dialog.winfo_exists():
                    prev.configure(state="normal" if page[0] else "disabled")
                    nxt.configure(state="normal")
                    info.configure(text="Błąd odczytu. Kliknij Odśwież tabelę, aby spróbować ponownie.")
            self.run_background(work,finished,failed)
        prev = ttk.Button(nav,text="← Poprzednie 100",command=lambda:load(-1))
        prev.pack(side="left")
        nxt = ttk.Button(nav,text="Następne 100 →",command=lambda:load(1))
        nxt.pack(side="left",padx=8)
        ttk.Button(nav,text="Odśwież tabelę",command=load).pack(side="right")
        load()

    # Harmonogram odrysowania mapy: ustalenie widocznych kafelków i zlecenie brakujących do pobrania.
    def schedule_draw(self):
        if self.closing:
            return
        if self.timer:
            self.after_cancel(self.timer)
        self.timer = self.after(70,self.draw_tiles)

    def visible_tiles(self):
        z = self.zoom_level
        n = 2**z
        size = TILE_SIZE*n
        w,h = self.map.winfo_width(),self.map.winfo_height()
        left,top = self.center[0]*size-w/2,self.center[1]*size-h/2
        for y in range(max(0,math.floor(top/TILE_SIZE)),min(n-1,math.floor((top+h)/TILE_SIZE))+1):
            for x in range(max(0,math.floor(left/TILE_SIZE)),min(n-1,math.floor((left+w)/TILE_SIZE))+1):
                yield z,x,y,round(x*TILE_SIZE-left),round(y*TILE_SIZE-top)

    def draw_tiles(self):
        self.timer = None
        if self.closing or self.drag:
            return
        tiles = list(self.visible_tiles())
        wanted = []
        self.visible_keys = set()
        self.map.delete("tile")
        self.map.delete("empty")
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        if not self.ortho and not any(layer["visible"].get() for layer in self.layers):
            cx,cy = self.map.winfo_width()/2,self.map.winfo_height()/2
            title = "Połącz z siatkami H3" if not self.layers else "Wybierz rozdzielczość H3"
            subtitle = "Zaloguj się do PostGIS lub wczytaj własne warstwy SHP." if not self.layers else "Włącz warstwy w panelu po lewej."
            self.map.create_text(cx,cy-16,text=title,fill=THEME["text"],font=("Segoe UI",20,"bold"),tags="empty")
            self.map.create_text(cx,cy+24,text=subtitle,fill=THEME["muted"],font=("Segoe UI",10),width=max(200,self.map.winfo_width()-80),tags="empty")
        self.photos.clear()
        cached = 0
        layers = [layer for layer in self.layers if layer["visible"].get()]
        if self.ortho:
            layers.insert(0, dict(key="ortho", ortho=True, bounds=None))
        for layer in layers:
            for z,x,y,px,py in tiles:
                if not tile_intersects(layer["bounds"], z, x, y):
                    continue
                key = (layer["key"], z, x, y, 0 if layer.get("ortho") else self.style_revision)
                self.visible_keys.add(key)
                if key in self.cache:
                    # setdefault() pobiera lub tworzy klucz; pop() usuwa i zwraca wskazany element.
                    image = self.cache.pop(key)
                    self.cache[key] = image
                    photo = ImageTk.PhotoImage(image,master=self)
                    self.photos.append(photo)
                    self.map.create_image(px,py,anchor="nw",image=photo,tags="tile")
                    cached += 1
                elif (key not in self.pending and key not in self.error_keys
                      and not (self.logout_pending and "settings" in layer)):
                    wanted.append((abs(px-self.map.winfo_width()/2)+abs(py-self.map.winfo_height()/2),
                                   layer,key,z,x,y))
        # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
        wanted.sort(key=lambda item:item[0])
        # Kolejka nie rośnie przy szybkim zoomie. Maksymalnie trzy aktywne kafelki.
        for _, layer, key, z, x, y in wanted:
            if len(self.pending) >= 3:
                break
            # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
            if layer.get("ortho") and any(pending[0] == "ortho" for pending in self.pending):
                continue
            self.pending.add(key)
            # submit() zleca zadanie i zwraca Future; add_done_callback() rejestruje reakcję, result() pobiera wynik lub wyjątek.
            future = self.pool.submit(fetch_tile,dict(layer),z,x,y)
            # lambda f,k=key zapamiętuje aktualny klucz kafelka w argumencie domyślnym, aby późniejsze wywołanie użyło właściwego klucza.
            future.add_done_callback(lambda f,k=key:self.tile_done(k,f))
        self.draw_selected_hexagon()
        self.draw_overlays()
        self.status.set(f"MVT | EPSG:3857 | zoom {self.zoom_level} | widoczne kafelki: {cached} | "
                        f"pobieranie: {len(self.pending)} | transfer: {self.bytes_received/1024:.0f} KiB"
                        + (f" | Błędy: {self.tile_errors} — {self.last_error[:140]}" if self.tile_errors else "")
                        + (f" | Ortofotomapa niedostępna: {self.ortho_error}" if self.ortho and self.ortho_error else ""))

    # Odbiór wyników renderowania oraz aktualizacja pamięci podręcznej i widoku.
    def tile_done(self,key,future):
        try:
            self.tile_events.put((key,future.result(),None))
        except Exception as error:
            self.tile_events.put((key,None,str(error)))

    def process_tiles(self):
        changed = False
        try:
            while True:
                key,result,error = self.tile_events.get_nowait()
                self.pending.discard(key)
                if key[0] == "ortho":
                    if self.ortho:
                        if error:
                            self.error_keys.add(key)
                            self.ortho_error = error[:100]
                        else:
                            self.cache[key] = result[0]
                            self.trim_tile_cache()
                    changed = True
                    continue
                # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
                if not any(l["key"]==key[0] for l in self.layers):
                    changed = True
                    continue
                if len(key)>4 and key[4]!=self.style_revision:
                    changed=True
                    continue
                if error:
                    self.error_keys.add(key)
                    self.tile_errors += 1
                    self.last_error = error
                    if self.tile_errors == 1:
                        messagebox.showerror("Błąd pobierania MVT",error)
                else:
                    image,nbytes,count = result
                    self.bytes_received += nbytes
                    self.cache[key] = image
                    self.trim_tile_cache()
                changed = True
        except queue.Empty:
            pass
        if changed and not self.drag:
            self.schedule_draw()
        if not self.closing:
            self.after(50,self.process_tiles)

    def trim_tile_cache(self):
        limit = max(CACHE_LIMIT, len(self.visible_keys) + 32)
        for key in list(self.cache):
            if len(self.cache) <= limit:
                break
            if key not in self.visible_keys:
                del self.cache[key]

    # Przesuwanie mapy myszą; rozróżnienie przeciągnięcia i pojedynczego kliknięcia.
    def pan_start(self,event):
        self.drag=(event.x,event.y)
        self.pan_origin=(event.x,event.y)
        self.pan_moved=False
        self.map.configure(cursor="fleur")

    def pan_move(self,event):
        if not self.drag:
            return
        if self.pan_origin and (
            abs(event.x-self.pan_origin[0])>4 or
            abs(event.y-self.pan_origin[1])>4
        ):
            self.pan_moved=True
        dx,dy=event.x-self.drag[0],event.y-self.drag[1]
        size=TILE_SIZE*2**self.zoom_level
        self.center=(self.center[0]-dx/size,self.center[1]-dy/size)
        self.map.move("tile",dx,dy)
        self.map.move("selected_hex",dx,dy)
        self.drag=(event.x,event.y)
        self.cursor_moved(event)
        self.draw_overlays()

    def pan_end(self,event):
        clicked=not self.pan_moved
        self.drag=None
        self.pan_origin=None
        self.map.configure(cursor="crosshair" if self.map_mode else "")
        self.schedule_draw()
        if clicked and not self.tool_click(event.x, event.y):
            self.inspect_cell(event.x,event.y)

    # Identyfikacja komórki po kliknięciu i prezentacja odczytanych danych w panelu.
    def inspect_cell(self,x,y):
        """Odczyt konkretnego H3 z PostGIS, bez modyfikacji danych."""
        # Kafelki są rysowane od dołu do góry; identyfikujemy najwyższą widoczną siatkę.
        layer=next((l for l in reversed(self.layers) if l.get("is_grid", True) and l["visible"].get()),None)
        if not layer:
            return
        if self.busy:
            return
        size=TILE_SIZE*2**self.zoom_level
        merc_x=(self.center[0]+(x-self.map.winfo_width()/2)/size)*WORLD-HALF_WORLD
        merc_y=HALF_WORLD-(self.center[1]+(y-self.map.winfo_height()/2)/size)*WORLD

        def work():
            # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
            # ST_Area() oblicza pole w jednostkach układu geometrii, ST_SRID() zwraca identyfikator układu.
            # ST_MakePoint() tworzy punkt, ST_SetSRID() nadaje oznaczenie układu bez transformacji, ST_Intersects() sprawdza przecięcie.
            query=sql.SQL("""
                SELECT {id}::text, {value},
                       ST_AsGeoJSON(ST_Transform({geom},3857)), {coverage}
                FROM {table}
                WHERE ST_Intersects({geom},ST_Transform(
                    ST_SetSRID(ST_MakePoint(%s,%s),3857),%s))
                ORDER BY {id}
                LIMIT 1
            """).format(
                id=sql.Identifier(layer["identity"]),
                coverage=(sql.SQL("ot_adja_a_area_m2 / NULLIF(ST_Area({}),0)").format(sql.Identifier(layer["geom"]))
                          if layer.get("has_coverage") and layer["srid"] == 2180 else sql.SQL("NULL::double precision")),
                value=(sql.Identifier("przejezdnosc") if layer["has_passability"]
                       else sql.SQL("NULL::double precision")),
                table=sql.Identifier(layer["schema"],layer["table"]),
                geom=sql.Identifier(layer["geom"])
            )
            with psycopg.connect(**layer["settings"]) as connection:
                return connection.execute(query,(merc_x,merc_y,layer["srid"])).fetchone()

        def finished(result):
            if not any(l["key"]==layer["key"] and l["visible"].get()
                       for l in self.layers):
                return  # Wynik z nieaktywnej juz siatki.
            if result is None:
                self.selected_hexagon = None
                self.draw_selected_hexagon()
                self.cell_info.set("W tym miejscu nie znaleziono heksagonu.")
            else:
                h3id,value,geojson,coverage=result
                value,coverage=preview_value(layer,h3id,value,coverage)
                low_threshold=layer.get("low_threshold",0.1)
                record=(layer.get("preview") or {}).get(str(h3id))
                # json.loads() zamienia tekst JSON na obiekt Pythona, dumps() wykonuje odwrotną operację.
                # Shapely shape() tworzy geometrię z mapowania GeoJSON, mapping() odwrotnie, make_valid() naprawia niepoprawną geometrię.
                self.selected_hexagon = {
                    "layer_key": layer["key"],
                    "geometry": shape(json.loads(geojson)) if geojson else None,
                }
                self.draw_selected_hexagon()
                if value is None:
                    score="NULL — wynik nieobliczony"
                else:
                    try:
                        numeric=float(value)
                        # math.isfinite() odrzuca NaN i nieskończoność; isclose() porównuje liczby z tolerancją.
                        score=(f"{numeric:+.4f}" if math.isfinite(numeric) and -1<=numeric<=1
                               else "Nieprawidłowa wartość poza zakresem")
                    except (ValueError,TypeError):
                        score="Nieprawidłowa wartość"
                # join() skleja napisy z kolekcji, wstawiając między nie separator.
                # lower()/upper() zmieniają wielkość liter; casefold() służy do porównań niezależnych od wielkości liter.
                self.cell_info.set(
                    f"Siatka: {layer['table'].upper()}\n"
                    f"ID H3: {h3id}\n"
                    f"Przejezdność: {score}"
                    + (f"\nPokrycie danymi: {coverage:.2%}"
                       + (f" — NISKIE (<{low_threshold:.0%})" if coverage < low_threshold else "")
                       if coverage is not None else "")
                    + ("\nŹródło: DRY-RUN" if layer.get("preview") is not None else "\nŹródło: PostGIS")
                    + ("\nK1/K2/K3/K4: " + " / ".join(f"{float(record[k]):+.3f}" for k in ("k_land","k_hydro","k_roads","k_buildings")) if record else "")
                )

        self.run_background(work,finished)

    # Rysowanie obrysu wybranej komórki na tle kafelków.
    def draw_selected_hexagon(self):
        """Podswietl obrys wybranej komorki na aktualnym widoku mapy."""
        self.map.delete("selected_hex")
        selected=self.selected_hexagon
        if not selected:
            return
        if not any(layer["key"]==selected["layer_key"] and layer["visible"].get()
                   for layer in self.layers):
            return
        geom=selected["geometry"]
        if geom is None or geom.is_empty:
            return
        polygons=([geom] if geom.geom_type=="Polygon" else
                  list(geom.geoms) if geom.geom_type=="MultiPolygon" else [])
        size=TILE_SIZE*2**self.zoom_level
        width,height=self.map.winfo_width(),self.map.winfo_height()
        for polygon in polygons:
            coordinates=[]
            for mx,my,*_ in polygon.exterior.coords:
                x=(mx+HALF_WORLD)/WORLD*size-self.center[0]*size+width/2
                y=(HALF_WORLD-my)/WORLD*size-self.center[1]*size+height/2
                coordinates.extend((x,y))
            if len(coordinates)>=6:
                self.map.create_polygon(
                    *coordinates,fill="",outline="#38bdf8",
                    width=4,joinstyle=tk.ROUND,tags="selected_hex"
                )
        self.map.tag_raise("selected_hex")

    # Zmiana poziomu powiększenia mapy oraz odświeżanie pamięci podręcznej.
    def wheel(self,event):
        if event.delta:
            self.change_zoom(1 if event.delta>0 else -1,event.x,event.y)

    def change_zoom(self,delta,x=None,y=None):
        z = max(0,min(20,self.zoom_level+delta))
        if z == self.zoom_level:
            return
        w,h = self.map.winfo_width(),self.map.winfo_height()
        x,y = w/2 if x is None else x,h/2 if y is None else y
        old_size,new_size = TILE_SIZE*2**self.zoom_level,TILE_SIZE*2**z
        self.center = (self.center[0]+(x-w/2)/old_size-(x-w/2)/new_size,
                       self.center[1]+(y-h/2)/old_size-(y-h/2)/new_size)
        self.zoom_level = z
        self.schedule_draw()

    def clear_cache(self):
        if self.pending:
            messagebox.showinfo("Odświeżanie", "Poczekaj na zakończenie pobierania kafelków.")
            return
        self.cache.clear()
        self.error_keys.clear()
        self.tile_errors = 0
        self.last_error = ""
        self.schedule_draw()

    # Przełączanie motywu jasnego i ciemnego.
    def set_theme(self, light):
        self.light_theme = light
        THEME.update(LIGHT_THEME if light else DARK_THEME)
        apply_dark_theme(self)
        for widget, color in ((self.map, "map"), (self.sidebar_canvas, "panel"), (self.legend_bar, "panel")):
            widget.configure(background=THEME[color])
        self.draw_legend()
        self.schedule_draw()

    def theme_dialog_titlebar(self, window):
        if sys.platform == "win32":
            window.after_idle(lambda: dark_titlebar(window) if window.winfo_exists() else None)

    # Złożenie aktualnego widoku z kafelków i przekazanie obrazu oraz legendy do eksportu PDF.
    def export_view(self, filename):
        from map_export import export_pdf
        width, height = self.map.winfo_width(), self.map.winfo_height()
        tiles = list(self.visible_tiles())
        layers = [dict(layer) for layer in self.layers if layer["visible"].get()]
        use_ortho = self.ortho
        ortho_cache = {(z, x, y): self.cache[("ortho", z, x, y, 0)]
                       for z, x, y, _, _ in tiles if ("ortho", z, x, y, 0) in self.cache}
        center, zoom = self.center, self.zoom_level
        background = THEME["map"]
        scale_mode = self.scale_mode.get()

        def work():
            image = Image.new("RGBA", (width, height), background)
            ortho_failed = False
            ortho_visible = False
            if use_ortho:
                for z, x, y, px, py in tiles:
                    tile = ortho_cache.get((z, x, y))
                    if tile is None and not ortho_failed:
                        try:
                            tile, _, _ = ortho_tile(z, x, y)
                        except Exception:
                            ortho_failed = True
                    if tile is not None:
                        image.alpha_composite(tile, (px, py))
                        ortho_visible = True
            for layer in layers:
                for z, x, y, px, py in tiles:
                    if not tile_intersects(layer["bounds"], z, x, y):
                        continue
                    tile, _, _ = fetch_tile(layer, z, x, y)
                    image.alpha_composite(tile, (px, py))
            export_pdf(filename, image, layers, scale_bar(center, zoom), scale_mode,
                       ORTO_SOURCE if ortho_visible else None, RENDER_LOCK)
            return ortho_failed

        def done(ortho_failed):
            note = "\nNie udało się pobrać wszystkich kafelków ortofotomapy." if ortho_failed else ""
            messagebox.showinfo("PDF", f"Zapisano {filename}{note}", parent=self)

        self.run_background(work, done)

    def close_app(self):
        self.closing = True
        self.pool.shutdown(wait=False,cancel_futures=True)
        self.destroy()


# Punkt wejścia programu: obsługa argumentów i uruchomienie głównego okna aplikacji.
def main():
    # argparse definiuje opcje wiersza poleceń; parse_args() zamienia podane argumenty na obiekt z wartościami.
    parser = argparse.ArgumentParser(description="PSIP Map — przeglądarka PostGIS")
    parser.add_argument("--write-icon",metavar="PATH",help="Zapisz ikonę ICO bez otwierania GUI")
    parser.add_argument("--smoke-test",action="store_true",help="Sprawdź inicjalizację okna bez połączenia z bazą")
    parser.add_argument("--verify-project",metavar="REPORT",help="Test integracji tylko do odczytu; poświadczenia ze zmiennych PSIP_VERIFY_*")
    args = parser.parse_args()
    # Ten sam test integracyjny może sprawdzić kod źródłowy i zamrożoną paczkę EXE.
    if args.verify_project:
        from verification import verify
        raise SystemExit(verify(sys.modules[__name__], FilePath(args.verify_project)))
    if args.write_icon:
        target = FilePath(args.write_icon)
        # mkdir() tworzy katalog; parents=True tworzy katalogi nadrzędne, exist_ok=True toleruje istniejący katalog.
        target.parent.mkdir(parents=True,exist_ok=True)
        application_icon().save(target,format="ICO",sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
        return
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError,OSError):
            pass
    app = GISApp()
    if args.smoke_test:
        app.after(600,app.close_app)
    app.mainloop()


if __name__ == "__main__":
    main()
