"""Modal tools shared by the Tkinter map and its layer panel."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import psycopg
from psycopg import sql
from shapely.geometry import Point, shape

from map_layers import (HALF_WORLD, WORLD, TILE_SIZE, ORTO_SOURCE, distance,
                        make_vector, read_shp, scale_bar, write_points)

from app.iop import ROOT as IOP_ROOT, calculate, validate_config

CRITERIA = (
    "K1 · Pokrycie terenu (PT)",
    "K2 · Wody, mokradła, szuwary i cieki (PTWP, OIMK, OISZ, SWRS/SWKN/SWRM)",
    "K3 · Drogi (SKDR)",
    "K4 · Budynki (BUBD)",
)


# Narzędzia dodatkowe dziedziczone przez główną klasę GISApp.
class MapTools:
    # Inicjalizacja stanu narzędzi, przycisków i kontrolek panelu.
    def init_tools(self, toolbar, sidebar):
        # Zmienne Tkinter przechowują wartości kontrolek; get()/set() odczytują i ustawiają ich stan.
        self.active_user = tk.StringVar(value="Bez logowania")
        self.cursor_position = tk.StringVar(value="EPSG:3857 [m]")
        self.ortho = False
        self.logout_pending = False
        self.map_mode = None
        self.measurement = []
        self.point_layer = None
        self.object_selection = None
        self.light_theme = False
        self.weights = None
        tools = ttk.Frame(toolbar)
        # pack()/grid() rozmieszczają kontrolki w kontenerze według wybranych zasad.
        tools.pack(fill="x")
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        actions = (
            ("Analiza i wagi", self.analysis_dialog),
            ("Szukaj", self.search_dialog),
            ("Zoom do obiektu", lambda: self.search_dialog(zoom=True)),
            ("Wczytaj SHP", self.import_dialog),
            ("Zmierz odległość", self.measure_dialog),
            ("Dodaj warstwę punktową", self.points_dialog),
            ("Motyw", self.theme_dialog),
            ("Eksportuj PDF", self.pdf_dialog),
            ("Ortofotomapa", self.ortho_dialog),
        )
        # enumerate() zwraca pary (indeks, element); start ustala pierwszy indeks.
        for index, (label, command) in enumerate(actions):
            ttk.Button(tools, text=label, command=command).grid(
                row=index // 5, column=index % 5, sticky="ew", padx=2, pady=2)
        self.auth_button = ttk.Button(tools, text="Wyloguj", command=self.logout_dialog, state="disabled")
        self.auth_button.grid(row=0, column=5, padx=2)
        ttk.Label(tools, textvariable=self.active_user).grid(row=1, column=5, padx=5)
        controls = ttk.Frame(sidebar)
        controls.pack(fill="x", pady=(0, 6))
        ttk.Button(controls, text="Pokaż/ukryj", command=self.toggle_layer).pack(side="left")
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        ttk.Button(controls, text="↑", width=3, command=lambda: self.move_layer(1)).pack(side="left")
        ttk.Button(controls, text="↓", width=3, command=lambda: self.move_layer(-1)).pack(side="left")
        ttk.Label(sidebar, textvariable=self.cursor_position).pack(fill="x")

    def modal(self, title):
        window = tk.Toplevel(self)
        window.title(title)
        window.transient(self)
        window.grab_set()
        window.light_theme = self.light_theme
        self.theme_dialog_titlebar(window)
        window.configure(background=ttk.Style(self).lookup("TFrame", "background"))
        # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
        # bind() wiąże zdarzenie z funkcją obsługi, trace_add() reaguje na zmianę zmiennej Tkinter.
        window.bind("<Escape>", lambda _: window.destroy())
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        return window, frame

    # Wylogowanie: kontrola aktywnych zadań i usunięcie stanu połączenia z interfejsu.
    def logout_dialog(self):
        window, frame = self.modal("Wylogowanie")
        self.logout_pending = True

        def resume_tiles(event):
            if event.widget is window:
                self.logout_pending = False
                self.schedule_draw()

        # bind() wiąże zdarzenie z funkcją obsługi, trace_add() reaguje na zmianę zmiennej Tkinter.
        window.bind("<Destroy>", resume_tiles)
        ttk.Label(frame, text=f"Zakończyć sesję użytkownika {self.active_user.get()}?").pack()

        def logout():
            if self.busy or self.pending_db_tiles():
                messagebox.showinfo("Wylogowanie", "Poczekaj na zakończenie operacji PostGIS.", parent=window)
                return
            for layer in self.layers:
                # setdefault() pobiera lub tworzy klucz; pop() usuwa i zwraca wskazany element.
                layer.pop("settings", None)
            # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
            # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
            self.layers[:] = [layer for layer in self.layers if not layer.get("is_grid") and "features" in layer]
            self.last_settings.clear()
            self.selected_hexagon = self.object_selection = None
            self.weights = None
            self.use_database_scores()
            # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
            self.active_user.set("Bez logowania")
            self.auth_button.configure(state="disabled")
            self.add_button.configure(state="normal", text="Zaloguj do PostGIS")
            self.refresh_layer_tree()
            window.destroy()
            self.open_database()

        ttk.Button(frame, text="Wyloguj", command=logout).pack(side="left", pady=(12, 0))
        ttk.Button(frame, text="Anuluj", command=window.destroy).pack(side="right", pady=(12, 0))

    def pending_db_tiles(self):
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        keys = {layer["key"] for layer in self.layers if "settings" in layer}
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        return any(key[0] in keys for key in self.pending)

    # Sterowanie kolejnością i widocznością warstw na mapie.
    def move_layer(self, step):
        layer = self.selected_layer()
        if layer is None:
            return
        index = self.layers.index(layer)
        other = index + step
        if 0 <= other < len(self.layers):
            self.layers[index], self.layers[other] = self.layers[other], self.layers[index]
            self.refresh_layer_tree(layer["key"])
            self.schedule_draw()

    def toggle_layer(self):
        layer = self.selected_layer()
        if layer is None:
            return
        # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
        layer["visible"].set(not layer["visible"].get())
        self.refresh_layer_tree(layer["key"])
        self.schedule_draw()

    # Import warstwy SHP i włączenie jej do lokalnego widoku mapy.
    def import_dialog(self):
        window, frame = self.modal("Wczytaj SHP")
        selection = tk.StringVar()
        ttk.Entry(frame, textvariable=selection, width=55).pack(fill="x")

        def browse(folder):
            path = (filedialog.askdirectory(parent=window) if folder else
                    filedialog.askopenfilename(parent=window, filetypes=[("Shapefile", "*.shp")]))
            if path:
                selection.set(path)

        def load():
            # Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
            path = Path(selection.get())
            # strip() usuwa białe znaki z obu końców napisu; nie usuwa znaków ze środka.
            if not selection.get().strip():
                return
            # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
            # glob() wyszukuje pliki według wzorca; rglob() także w podkatalogach.
            paths = sorted(path.glob("*.[sS][hH][pP]")) if path.is_dir() else [path]
            if not paths:
                messagebox.showerror("SHP", "Brak plików SHP w katalogu.", parent=window)
                return
            sources = {}
            for shp in paths:
                # resolve() ustala ścieżkę bezwzględną; with_name()/with_suffix() zmieniają nazwę/rozszerzenie ścieżki.
                if not shp.with_suffix(".prj").exists():
                    crs = simpledialog.askstring("Brak CRS", f"{shp.name}: podaj EPSG, np. EPSG:2180.",
                                                 parent=window)
                    if not crs:
                        return
                    sources[shp] = crs

            def finished(layers):
                for layer in layers:
                    self.add_layer(layer)
                self.refresh_layer_tree(layers[-1]["key"])
                self.fit_bounds([layer["bounds"] for layer in layers if layer["bounds"]])

            window.destroy()
            self.run_background(lambda: [read_shp(shp, sources.get(shp)) for shp in paths], finished)

        ttk.Button(frame, text="Wybierz plik…", command=lambda: browse(False)).pack(side="left", pady=(10, 0))
        ttk.Button(frame, text="Wybierz folder…", command=lambda: browse(True)).pack(side="left", pady=(10, 0))
        ttk.Button(frame, text="Wczytaj", command=load).pack(side="right", pady=(10, 0))

    # Wyszukiwanie obiektów według atrybutu: osobna obsługa warstw lokalnych i bazodanowych.
    def search_dialog(self, zoom=False):
        window, frame = self.modal("Zoom do obiektu" if zoom else "Szukaj")
        layers = {f"{layer['table']} ({layer['key']})": layer for layer in self.layers}
        # copy() tworzy płytką kopię; deepcopy() kopiuje także zagnieżdżone obiekty.
        layer_choice = ttk.Combobox(frame, state="readonly", values=list(layers), width=45)
        layer_choice.pack(fill="x")
        field_choice = ttk.Combobox(frame, state="readonly")
        field_choice.pack(fill="x", pady=5)
        value = ttk.Entry(frame)
        value.pack(fill="x")
        ttk.Label(frame, text="Wpisz fragment wartości. Puste pole pokazuje wszystkie obiekty.").pack(anchor="w")
        results = ttk.Treeview(frame, columns=("value",), show="headings", height=10, selectmode="browse")
        results.heading("value", text="Wyniki")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=results.yview)
        results.configure(yscrollcommand=scrollbar.set)
        matches = []
        found_layer = None
        generation = 0

        def choose_field(_=None):
            nonlocal generation
            generation += 1
            layer = layers.get(layer_choice.get())
            # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
            fields = layer.get("fields", []) if layer else []
            field_choice.configure(values=fields)
            field_choice.set(fields[0] if fields else "")
            matches.clear()
            results.delete(*results.get_children())

        def search():
            nonlocal found_layer
            layer = layers.get(layer_choice.get())
            field = field_choice.get()
            # lower()/upper() zmieniają wielkość liter; casefold() służy do porównań niezależnych od wielkości liter.
            needle = value.get().casefold()
            revision = generation
            if not layer or field not in layer["fields"]:
                return

            def work():
                if "features" in layer:
                    # lower()/upper() zmieniają wielkość liter; casefold() służy do porównań niezależnych od wielkości liter.
                    # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
                    return [(str(attrs.get(field, "")), geom) for geom, attrs in layer["features"]
                            if needle in str(attrs.get(field, "")).casefold()]
                # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
                # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
                # ST_AsGeoJSON()/ST_AsText()/ST_AsEWKB() serializują geometrię do odpowiedniego formatu.
                query = sql.SQL("""SELECT coalesce({field}::text, ''),
                    ST_AsGeoJSON(ST_Transform({geom},3857))
                    FROM {table} WHERE {geom} IS NOT NULL
                    AND strpos(lower(coalesce({field}::text,'')), lower(%s)) > 0""").format(
                        field=sql.Identifier(field), geom=sql.Identifier(layer["geom"]),
                        table=sql.Identifier(layer["schema"], layer["table"]))
                if not needle:
                    # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
                    # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
                    # ST_AsGeoJSON()/ST_AsText()/ST_AsEWKB() serializują geometrię do odpowiedniego formatu.
                    query = sql.SQL("""SELECT coalesce({field}::text,''),
                        ST_AsGeoJSON(ST_Transform({geom},3857)) FROM {table}
                        WHERE {geom} IS NOT NULL""").format(
                            field=sql.Identifier(field), geom=sql.Identifier(layer["geom"]),
                            table=sql.Identifier(layer["schema"], layer["table"]))
                # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
                # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
                with psycopg.connect(**layer["settings"]) as conn:
                    # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
                    # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
                    rows = conn.execute(query, (needle,) if needle else ()).fetchall()
                # json.loads() zamienia tekst JSON na obiekt Pythona, dumps() wykonuje odwrotną operację.
                # Shapely shape() tworzy geometrię z mapowania GeoJSON, mapping() odwrotnie, make_valid() naprawia niepoprawną geometrię.
                return [(text, shape(json.loads(geometry))) for text, geometry in rows]

            def finished(found):
                nonlocal found_layer
                # Metody winfo_* odczytują informacje o kontrolkach: istnienie, dzieci, wymiary lub klasę.
                if not window.winfo_exists() or revision != generation:
                    return
                found_layer = layer
                matches[:] = found
                results.delete(*results.get_children())
                # enumerate() zwraca pary (indeks, element); start ustala pierwszy indeks.
                for index, (text, _) in enumerate(found):
                    # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
                    results.insert("", "end", iid=str(index), values=(f"{index + 1}. {text}",))
                results.heading("value", text=f"Wyniki ({len(found)})")

            self.run_background(work, finished)

        def show():
            chosen = results.selection()
            if chosen and found_layer in self.layers:
                text, geometry = matches[int(chosen[0])]
                self.focus_object(found_layer, geometry, text)
                window.destroy()

        def current():
            selected = self.object_selection or self.selected_hexagon
            if selected and selected["geometry"] is not None:
                self.fit_bounds([selected["geometry"].bounds])
                window.destroy()

        layer_choice.bind("<<ComboboxSelected>>", choose_field)
        results.bind("<Double-1>", lambda _: show())
        value.bind("<Return>", lambda _: search())
        if layers:
            selected = self.selected_layer()
            # iter() tworzy iterator; next() pobiera następny element lub podaną wartość domyślną.
            # items() udostępnia pary klucz–wartość, keys() klucze, values() wartości słownika.
            layer_choice.set(next((name for name, layer in layers.items() if layer is selected), next(iter(layers))))
            choose_field()
        ttk.Button(frame, text="Szukaj", command=search).pack(fill="x", pady=5)
        ttk.Button(frame, text="Zaznacz i przybliż", command=show).pack(fill="x")
        if zoom:
            ttk.Button(frame, text="Przybliż bieżące zaznaczenie", command=current).pack(fill="x")
        scrollbar.pack(side="right", fill="y")
        results.pack(side="left", fill="both", expand=True)

    # Dopasowanie widoku do obiektu, przeliczenie pikseli i współrzędnych mapy.
    def focus_object(self, layer, geometry, label):
        if geometry.is_empty:
            return
        if layer["is_grid"] and not layer["visible"].get():
            self.choose_resolution(layer["table"])
        layer["visible"].set(True)
        self.object_selection = dict(layer_key=layer["key"], geometry=geometry)
        self.selected_hexagon = None
        self.cell_info.set(f"{layer['table']} · {label}")
        self.refresh_layer_tree(layer["key"])
        self.fit_bounds([geometry.bounds])

    def screen_point(self, x, y):
        resolution = WORLD / (TILE_SIZE * 2**self.zoom_level)
        # Metody winfo_* odczytują informacje o kontrolkach: istnienie, dzieci, wymiary lub klasę.
        return (self.center[0] * WORLD - HALF_WORLD + (x - self.map.winfo_width()/2) * resolution,
                HALF_WORLD - self.center[1] * WORLD - (y - self.map.winfo_height()/2) * resolution)

    def map_pixel(self, x, y):
        resolution = WORLD / (TILE_SIZE * 2**self.zoom_level)
        return ((x + HALF_WORLD - self.center[0] * WORLD) / resolution + self.map.winfo_width()/2,
                (HALF_WORLD - y - self.center[1] * WORLD) / resolution + self.map.winfo_height()/2)

    def cursor_moved(self, event):
        x, y = self.screen_point(event.x, event.y)
        self.cursor_position.set(f"EPSG:3857 [m]\nX {x:,.1f}  Y {y:,.1f}")

    # Tryb pomiaru odległości po wskazaniu dwóch punktów na mapie.
    def measure_dialog(self):
        window, frame = self.modal("Zmierz odległość")
        ttk.Label(frame, text="Kliknij dwa punkty na mapie. Esc anuluje pomiar.").pack()

        def start():
            self.measurement.clear()
            self.map_mode = "measure"
            self.map.configure(cursor="crosshair")
            self.draw_overlays()
            window.destroy()

        ttk.Button(frame, text="Rozpocznij nowy pomiar", command=start).pack(fill="x", pady=8)
        ttk.Button(frame, text="Wyczyść pomiar",
                   command=lambda: (self.cancel_map_mode(), window.destroy())).pack(fill="x")

    def cancel_map_mode(self, _=None):
        self.map_mode = None
        self.measurement.clear()
        self.map.configure(cursor="")
        self.draw_overlays()

    # Tworzenie i zapis lokalnej warstwy punktowej do zestawu plików SHP.
    def points_dialog(self):
        window, frame = self.modal("Warstwa punktowa")
        name = ttk.Entry(frame)
        # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
        name.insert(0, "Punkty")
        name.pack(fill="x")
        ttk.Label(frame, text="Klikaj na mapie, aby dodawać punkty. Esc kończy dodawanie.").pack(pady=6)

        def start(new):
            if new:
                # strip() usuwa białe znaki z obu końców napisu; nie usuwa znaków ze środka.
                layer = make_vector(name.get().strip() or "Punkty", [], ["id"], editable=True)
                self.add_layer(layer)
            else:
                layer = self.selected_layer()
                # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
                if not layer or not layer.get("editable"):
                    return
            self.point_layer = layer
            self.refresh_layer_tree(layer["key"])
            self.map_mode = "point"
            self.map.configure(cursor="crosshair")
            window.destroy()

        def save():
            layer = self.selected_layer()
            if not layer or not layer.get("editable") or not layer["features"]:
                messagebox.showinfo("Punkty", "Wybierz warstwę punktową zawierającą punkty.", parent=window)
                return
            path = filedialog.asksaveasfilename(parent=window, defaultextension=".shp",
                                                filetypes=[("Shapefile", "*.shp")])
            if path:
                # try/except obsługuje wyjątki; pozwala przechwycić błąd zamiast niekontrolowanie zakończyć program.
                try:
                    output = write_points(path, layer["features"])
                    check = read_shp(output)
                    if check["features"] != layer["features"]:
                        # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
                        raise ValueError("Ponowny odczyt zwrócił inne punkty.")
                    messagebox.showinfo("Punkty", f"Zapisano i odczytano {len(check['features'])} punktów.", parent=window)
                except Exception as error:
                    messagebox.showerror("SHP", str(error), parent=window)

        ttk.Button(frame, text="Utwórz i dodawaj", command=lambda: start(True)).pack(fill="x")
        ttk.Button(frame, text="Dodawaj do wybranej warstwy", command=lambda: start(False)).pack(fill="x")
        ttk.Button(frame, text="Zapisz wybraną warstwę SHP…", command=save).pack(fill="x")

    # Obsługa kliknięcia zależna od wybranego narzędzia.
    def tool_click(self, x, y):
        point = self.screen_point(x, y)
        if self.map_mode == "measure":
            self.measurement.append(point)
            if len(self.measurement) == 2:
                self.map_mode = None
                self.map.configure(cursor="")
            self.draw_overlays()
            return True
        if self.map_mode == "point":
            layer = self.point_layer
            features = layer["features"] + [(Point(*point), {"id": len(layer["features"]) + 1})]
            layer.update(make_vector(layer["table"], features, ["id"], editable=True))
            self.style_revision += 1
            self.cache.clear()
            self.error_keys.clear()
            self.schedule_draw()
            return True
        self.object_selection = None
        return False

    # Nakładki mapowe: zaznaczenia, pomiar, podziałka i informacja o podkładzie.
    def draw_overlays(self):
        self.map.delete("overlay")
        selected = self.object_selection
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        if selected and any(layer["key"] == selected["layer_key"] and layer["visible"].get()
                            for layer in self.layers):
            self.draw_object(selected["geometry"])
        pixels = [self.map_pixel(*point) for point in self.measurement]
        for x, y in pixels:
            self.map.create_oval(x-4, y-4, x+4, y+4, fill="#f59e0b", outline="black", tags="overlay")
        if len(pixels) == 2:
            self.map.create_line(*pixels[0], *pixels[1], fill="#f59e0b", width=3, tags="overlay")
            self.hud_text(*pixels[1], f"{distance(*self.measurement):,.2f} m", anchor="sw")
        length, label = scale_bar(self.center, self.zoom_level)
        y = self.map.winfo_height() - 16
        if length:
            for color, width in (("white", 5), ("black", 2)):
                self.map.create_line(14, y-5, 14, y, 14+length, y, 14+length, y-5,
                                     fill=color, width=width, tags="overlay")
            self.hud_text(14, y-6, label, anchor="sw")
        if self.ortho:
            label = "Ortofotomapa chwilowo niedostępna" if self.ortho_error else ORTO_SOURCE
            self.hud_text(self.map.winfo_width()-10, y, label, anchor="se")

    def hud_text(self, x, y, text, anchor):
        item = self.map.create_text(x, y, text=text, anchor=anchor, fill="#111827", tags="overlay")
        background = self.map.create_rectangle(*self.map.bbox(item), fill="white", outline="", tags="overlay")
        self.map.tag_lower(background, item)

    def draw_object(self, geometry):
        # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
        if hasattr(geometry, "geoms"):
            for part in geometry.geoms:
                self.draw_object(part)
        elif geometry.geom_type == "Point":
            x, y = self.map_pixel(geometry.x, geometry.y)
            self.map.create_oval(x-8, y-8, x+8, y+8, outline="#f59e0b", width=3, tags="overlay")
        elif geometry.geom_type in ("Polygon", "LineString"):
            coords = geometry.exterior.coords if geometry.geom_type == "Polygon" else geometry.coords
            points = [v for x, y, *_ in coords for v in self.map_pixel(x, y)]
            self.map.create_line(*points, fill="#f59e0b", width=3, tags="overlay")

    # Włączanie ortofotomapy WMS i konfiguracja wyglądu interfejsu.
    def ortho_dialog(self):
        window, frame = self.modal("Ortofotomapa")
        enabled = tk.BooleanVar(value=self.ortho)
        ttk.Checkbutton(frame, text=ORTO_SOURCE, variable=enabled).pack(anchor="w")

        def apply():
            self.ortho = enabled.get()
            self.error_keys = {key for key in self.error_keys if key[0] != "ortho"}
            self.ortho_error = ""
            self.schedule_draw()
            window.destroy()

        ttk.Button(frame, text="Zastosuj", command=apply).pack(fill="x", pady=(8, 0))

    def theme_dialog(self):
        window, frame = self.modal("Motyw")
        light = tk.BooleanVar(value=self.light_theme)
        ttk.Radiobutton(frame, text="Jasny", variable=light, value=True).pack(anchor="w")
        ttk.Radiobutton(frame, text="Ciemny", variable=light, value=False).pack(anchor="w")

        def apply():
            self.set_theme(light.get())
            window.destroy()

        ttk.Button(frame, text="Zastosuj", command=apply).pack(fill="x", pady=(8, 0))

    # Okno konfiguracji wag analizy i odświeżanie lokalnego podglądu wyników.
    def analysis_dialog(self):
        window, frame = self.modal("Analiza i wagi")
        # json.loads() zamienia tekst JSON na obiekt Pythona, dumps() wykonuje odwrotną operację.
        # read_text()/write_text() odczytują/zapisują tekst pliku, read_bytes() odczytuje surowe bajty.
        config = json.loads((IOP_ROOT / "iop_config.json").read_text(encoding="utf-8"))
        defaults = config["weights"]
        variables = [tk.DoubleVar(value=weight) for weight in (self.weights or defaults)]
        ttk.Label(frame, text="Model waży cztery kryteria. Klasy BDOT w obrębie kryterium mają stałe reguły.\n"
                             "Pokrycie ADJA normalizuje wejścia. Zapis w bazie pozostaje bez zmian.").pack(anchor="w")
        # zip() łączy odpowiadające sobie elementy kolekcji w krotki, kończąc na najkrótszej.
        for name, var in zip(CRITERIA, variables):
            ttk.Label(frame, text=name).pack(anchor="w", pady=(8, 0))
            label = ttk.Label(frame, text=f"{var.get():.2f}")
            label.pack(anchor="e")
            ttk.Scale(frame, from_=0.01, to=4, variable=var).pack(fill="x")
            # trace_add reaguje na zmianę wartości suwaka; argumenty domyślne lambda zapamiętują kontrolkę i zmienną z bieżącej iteracji.
            var.trace_add("write", lambda *_args, var=var, label=label: label.configure(text=f"{var.get():.2f}"))

        def reset():
            # zip() łączy odpowiadające sobie elementy kolekcji w krotki, kończąc na najkrótszej.
            for var, default in zip(variables, defaults):
                var.set(default)

        def apply():
            layers = [layer for layer in self.layers if layer["is_grid"]]
            if not layers:
                messagebox.showinfo("IOP", "Zaloguj się do PostGIS i wczytaj siatki H3.", parent=window)
                return
            values = [var.get() for var in variables]
            # sum() sumuje wartości, min()/max() wybierają skrajne, abs() zwraca wartość bezwzględną.
            config["weights"] = [value * 4 / sum(values) for value in values]
            validate_config(config)

            def work():
                datasets = {}
                # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
                # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
                with psycopg.connect(**layers[0]["settings"]) as conn:
                    # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
                    conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                    for layer in layers:
                        # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
                        # ST_Area() oblicza pole w jednostkach układu geometrii, ST_SRID() zwraca identyfikator układu.
                        # to_jsonb()/jsonb_build_object() tworzą JSONB; string_agg() skleja wartości, md5() liczy skrót kontrolny.
                        query = sql.SQL("SELECT (to_jsonb(h)-'geom') || jsonb_build_object("
                                        "'hex_area', ST_Area(geom)) FROM {} h").format(
                                            sql.Identifier(layer["schema"], layer["table"]))
                        records = [calculate(row, config) for row, in conn.execute(query)]
                        datasets[layer["table"]] = {row["h3_id"]: row for row in records}
                return datasets

            def finished(datasets):
                self.weights = values
                self.preview_data = datasets
                self.low_threshold = config["low_coverage"]
                # join() skleja napisy z kolekcji, wstawiając między nie separator.
                self.source_info.set("Źródło IOP: DRY-RUN (wagi sesji)\n" +
                                     " / ".join(f"{w:.2f}" for w in config["weights"]))
                self.change_display()

            window.destroy()
            self.run_background(work, finished)

        ttk.Button(frame, text="Przywróć domyślne", command=reset).pack(side="left", pady=(12, 0))
        ttk.Button(frame, text="Przelicz podgląd", command=apply).pack(side="right", pady=(12, 0))

    # Wybór pliku docelowego i uruchomienie eksportu bieżącej mapy do PDF.
    def pdf_dialog(self):
        window, frame = self.modal("Eksportuj PDF")
        path = tk.StringVar()
        ttk.Entry(frame, textvariable=path, width=55).pack(fill="x")

        def browse():
            name = filedialog.asksaveasfilename(parent=window, defaultextension=".pdf",
                                                filetypes=[("PDF", "*.pdf")])
            if name:
                path.set(name)

        def export():
            # strip() usuwa białe znaki z obu końców napisu; nie usuwa znaków ze środka.
            # Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
            filename = Path(path.get().strip())
            if not path.get().strip() or filename.suffix.lower() != ".pdf":
                messagebox.showerror("PDF", "Wybierz nazwę pliku z rozszerzeniem .pdf.", parent=window)
                return
            if filename.exists() and not messagebox.askyesno(
                    "Eksportuj PDF", f"Zastąpić plik {filename.name}?", parent=window):
                return
            window.destroy()
            self.export_view(filename)

        ttk.Button(frame, text="Wybierz plik…", command=browse).pack(side="left", pady=(8, 0))
        ttk.Button(frame, text="Eksportuj", command=export).pack(side="right", pady=(8, 0))
