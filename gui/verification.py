"""Kontrola aplikacji źródłowej i EXE: prawdziwy PostGIS, Tkinter i pliki wynikowe."""
import json
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import psycopg
from psycopg import sql
from shapely.geometry import Point
from tkinter import ttk

from map_layers import WORLD, HALF_WORLD, distance, read_shp, write_points


# Pomocnicze operacje na kontrolkach wewnątrz testowanego procesu, bez sterowania systemem Windows.
def descendants(parent):
    # Metody winfo_* odczytują informacje o kontrolkach: istnienie, dzieci, wymiary lub klasę.
    # winfo_children() zwraca bezpośrednie dzieci kontrolki; rekurencja umożliwia przejście po całym drzewie widżetów.
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def button(parent, text):
    # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
    # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
    found = [w for w in descendants(parent) if isinstance(w, ttk.Button) and w.cget('text') == text]
    assert len(found) == 1, f'Nie znaleziono jednoznacznego przycisku {text}'
    found[0].invoke()


def modal(app):
    # Metody winfo_* odczytują informacje o kontrolkach: istnienie, dzieci, wymiary lub klasę.
    windows = [w for w in app.winfo_children() if w.winfo_class() == 'Toplevel']
    assert len(windows) == 1, 'Oczekiwano jednego okna narzędzia'
    return windows[0]


def database_snapshot(settings):
    result = {}
    # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
    # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
    with psycopg.connect(**settings) as conn:
        # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
        # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
        assert conn.execute("SHOW transaction_read_only").fetchone()[0] == 'on'
        result['postgis'] = conn.execute('SELECT postgis_lib_version()').fetchone()[0]
        result['bdot_tables'] = conn.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='bdot' AND table_type='BASE TABLE'").fetchone()[0]
        for r in (6, 7, 8):
            # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
            # to_jsonb()/jsonb_build_object() tworzą JSONB; string_agg() skleja wartości, md5() liczy skrót kontrolny.
            query = sql.SQL("SELECT count(*),count(przejezdnosc),md5(string_agg(to_jsonb(h)::text,'' ORDER BY h3_id)) FROM {} h").format(sql.Identifier('grid', f'h3_r{r}'))
            result[f'r{r}'] = list(conn.execute(query).fetchone())
    return result


# Test korzysta wyłącznie z jawnie przekazanego połączenia tylko do odczytu.
def verify(gui, report_path):
    # resolve() ustala ścieżkę bezwzględną; with_name()/with_suffix() zmieniają nazwę/rozszerzenie ścieżki.
    report_path = report_path.resolve()
    if report_path.exists():
        # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
        raise ValueError('Raport testu musi mieć nową nazwę.')
    # mkdir() tworzy katalog; parents=True tworzy katalogi nadrzędne, exist_ok=True toleruje istniejący katalog.
    report_path.parent.mkdir(parents=True, exist_ok=True)
    files = report_path.parent / (report_path.stem + '_pliki')
    files.mkdir(exist_ok=False)
    # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
    # os.environ.get() odczytuje zmienną środowiskową lub podaną wartość domyślną.
    settings = dict(host=os.environ.get('PSIP_VERIFY_HOST', 'localhost'),
        port=int(os.environ.get('PSIP_VERIFY_PORT', '5446')),
        dbname=os.environ.get('PSIP_VERIFY_DB', 'psip'), user=os.environ.get('PSIP_VERIFY_USER', 'psip'),
        password=os.environ['PSIP_VERIFY_PASSWORD'], connect_timeout=8,
        options='-c default_transaction_read_only=on -c statement_timeout=60000')
    # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
    report = {'frozen': bool(getattr(sys, 'frozen', False)), 'executable': sys.executable,
              'postgis_writes': False, 'checks': [], 'success': False}
    app = None
    errors = []
    # monotonic() mierzy upływ czasu niezależnie od zegara systemowego, sleep() wstrzymuje wątek.
    started = time.monotonic()
    # try/except obsługuje wyjątki; pozwala przechwycić błąd zamiast niekontrolowanie zakończyć program.
    try:
        before = database_snapshot(settings)
        report['database_before'] = before
        assert [before[f'r{r}'][0] for r in (6, 7, 8)] == [63, 362, 2264]
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        assert all(before[f'r{r}'][0] == before[f'r{r}'][1] for r in (6, 7, 8))
        # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
        report['checks'].append('PostGIS: TCP, logowanie, R6/R7/R8 i zapisane IOP')
        app = gui.GISApp()
        app.geometry('1100x740')
        app.update()
        # Żądania narzędzi wykonujemy synchronicznie, ale nadal na rzeczywistej bazie.
        def background(work, finished, failed=None):
            finished(work())
        app.run_background = background
        # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
        # Mock/patch zastępują zależności w teście, SimpleNamespace tworzy prosty obiekt atrybutów, ExitStack zarządza kontekstami.
        with ExitStack() as stack:
            # append() dodaje jeden element listy, extend() wiele, insert() wstawia na określony indeks.
            # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
            stack.enter_context(patch.object(gui.messagebox, 'showerror', side_effect=lambda *a, **k: errors.append(str(a))))
            stack.enter_context(patch.object(gui.messagebox, 'showinfo'))
            app.open_database()
            login = modal(app)
            # isinstance() sprawdza typ; hasattr() istnienie atrybutu; getattr() pobiera atrybut po nazwie.
            # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
            # lambda tworzy krótką funkcję anonimową, np. jako klucz sortowania lub callback przycisku.
            entries = sorted((w for w in descendants(login) if isinstance(w, ttk.Entry)), key=lambda w: int(w.grid_info()['row']))
            assert len(entries) == 5
            # zip() łączy odpowiadające sobie elementy kolekcji w krotki, kończąc na najkrótszej.
            for entry, value in zip(entries, [settings['host'], settings['port'], settings['dbname'], settings['user'], settings['password']]):
                entry.delete(0, 'end'); entry.insert(0, str(value))
            button(login, 'Połącz')
            assert len(app.layers) == 3 and app.active_user.get() == settings['user']
            assert app.auth_button.instate(('!disabled',))
            report['checks'].append('Okno logowania: prawdziwe połączenie i załadowanie trzech siatek')
            app.update()
            # Każda siatka: kafelek MVT, kliknięcie, odczyt i obrys komórki.
            for r in (6, 7, 8):
                app.choose_resolution(f'h3_r{r}')
                # iter() tworzy iterator; next() pobiera następny element lub podaną wartość domyślną.
                layer = next(l for l in app.layers if l['table'] == f'h3_r{r}')
                # Osobny odczyt konkretnej siatki; wspólną widoczność sprawdzamy poniżej.
                for other in app.layers:
                    # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
                    other['visible'].set(other is layer)
                # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
                with psycopg.connect(**settings) as conn:
                    # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
                    # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
                    # ST_PointOnSurface() wyznacza punkt na powierzchni; ST_X()/ST_Y() zwracają jego współrzędne.
                    q = sql.SQL('SELECT h3_id,ST_X(p),ST_Y(p) FROM (SELECT h3_id,ST_Transform(ST_PointOnSurface(geom),3857) p FROM {} ORDER BY h3_id LIMIT 1) q').format(sql.Identifier('grid', layer['table']))
                    h3id, x, y = conn.execute(q).fetchone()
                app.center = ((x + HALF_WORLD) / WORLD, (HALF_WORLD - y) / WORLD)
                app.zoom_level = 10
                app.inspect_cell(app.map.winfo_width()/2, app.map.winfo_height()/2)
                assert h3id in app.cell_info.get() and app.selected_hexagon
                assert app.map.find_withtag('selected_hex')
                z = 10; tx = int((x + HALF_WORLD)/WORLD*2**z); ty = int((HALF_WORLD-y)/WORLD*2**z)
                image, _, count = gui.fetch_tile(layer, z, tx, ty)
                assert count > 0 and image.getbbox()
                image.save(files / f'R{r}.png')
                report['checks'].append(f'R{r}: MVT, identyfikacja komórki i obrys')
            # Trzy siatki naraz, niezależne przełączanie i identyfikacja zgodna z hierarchią.
            for r in (6,7,8):
                app.choose_resolution(f'h3_r{r}')
            # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
            assert all(l['visible'].get() for l in app.layers)
            # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
            with psycopg.connect(**settings) as conn:
                # ST_Transform() przelicza współrzędne geometrii do docelowego układu SRID.
                # ST_PointOnSurface() wyznacza punkt na powierzchni; ST_X()/ST_Y() zwracają jego współrzędne.
                x,y=conn.execute('SELECT ST_X(p),ST_Y(p) FROM (SELECT ST_Transform(ST_PointOnSurface(geom),3857) p FROM public.powiat LIMIT 1) q').fetchone()
            app.center=((x+HALF_WORLD)/WORLD,(HALF_WORLD-y)/WORLD)
            app.inspect_cell(app.map.winfo_width()/2,app.map.winfo_height()/2)
            assert 'Siatka: H3_R8' in app.cell_info.get()
            app.move_layer(-1)
            app.inspect_cell(app.map.winfo_width()/2,app.map.winfo_height()/2)
            assert 'Siatka: H3_R7' in app.cell_info.get()
            app.toggle_layer()
            assert not app.selected_layer()['visible'].get()
            # sum() sumuje wartości, min()/max() wybierają skrajne, abs() zwraca wartość bezwzględną.
            assert sum(l['visible'].get() for l in app.layers)==2
            app.toggle_layer(); app.move_layer(1)
            # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
            assert all(l['visible'].get() for l in app.layers)
            report['checks'].append('R6/R7/R8 jednocześnie, niezależna widoczność, kolejność i identyfikacja najwyższej siatki')
            # Rzeczywista tabela atrybutów i interakcja ze zmianą zasięgu mapy.
            app.show_attributes()
            table_window = modal(app)
            trees = [w for w in descendants(table_window) if isinstance(w, ttk.Treeview)]
            assert len(trees) == 1 and len(trees[0].get_children()) > 0
            table_window.destroy()
            prior_center = app.center
            app.pan_start(SimpleNamespace(x=200,y=200)); app.pan_move(SimpleNamespace(x=230,y=215)); app.pan_end(SimpleNamespace(x=230,y=215))
            assert app.center != prior_center
            prior_zoom = app.zoom_level; app.change_zoom(1)
            assert app.zoom_level == prior_zoom+1
            report['checks'].append('Tabela atrybutów, przesuwanie i powiększanie mapy')
            # Suwaki zmieniają wyłącznie podgląd w pamięci, z kontrolą odcisków bazy po teście.
            app.analysis_dialog(); dialog = modal(app)
            scales = [w for w in descendants(dialog) if isinstance(w, ttk.Scale)]
            assert len(scales) == 4
            # zip() łączy odpowiadające sobie elementy kolekcji w krotki, kończąc na najkrótszej.
            for widget, value in zip(scales, [2.4,0.5,0.8,0.3]): widget.set(value)
            button(dialog, 'Przelicz podgląd')
            # items() udostępnia pary klucz–wartość, keys() klucze, values() wartości słownika.
            assert app.preview_data and sum(map(len,app.preview_data.values())) == 2689
            assert app.weights == [2.4,0.5,0.8,0.3]
            app.scale_mode.set('contrast'); app.change_display()
            assert all(l['scale_mode'] == 'contrast' for l in app.layers)
            app.scale_mode.set('reference'); app.change_display()
            app.set_theme(True); assert app.light_theme
            app.set_theme(False); assert not app.light_theme
            # get() na słowniku pobiera wartość dla klucza lub domyślną, zamiast zgłaszać KeyError.
            app.use_database_scores(); assert all(l.get('preview') is None for l in app.layers)
            report['checks'].append('Zmiana wag, podgląd 2689 IOP, oba style, motyw i powrót do bazy')
            # Import lokalnego SHP oraz wyszukiwanie i wskazanie znalezionego obiektu.
            sample = write_points(files/'punkty-wejsciowe.shp', [(Point(x,y),{'id':1}),(Point(x+100,y),{'id':2})])
            stack.enter_context(patch.object(gui.filedialog, 'askopenfilename', return_value=str(sample)))
            app.import_dialog(); dialog=modal(app)
            button(dialog,'Wybierz plik…'); button(dialog,'Wczytaj')
            layer = app.selected_layer(); assert len(layer['features']) == 2
            app.search_dialog(); dialog=modal(app)
            button(dialog,'Szukaj')
            # iter() tworzy iterator; next() pobiera następny element lub podaną wartość domyślną.
            tree=next(w for w in descendants(dialog) if isinstance(w,ttk.Treeview))
            assert len(tree.get_children()) == 2
            tree.selection_set(tree.get_children()[0]); button(dialog,'Zaznacz i przybliż')
            assert app.object_selection
            report['checks'].append('Import SHP, wyszukiwanie atrybutów i przybliżenie znalezionego obiektu')
            # Faktyczne narzędzia pomiarowe i utworzenie nowej warstwy punktowej.
            app.measure_dialog(); button(modal(app),'Rozpocznij nowy pomiar')
            app.tool_click(200,200); app.tool_click(300,200)
            assert len(app.measurement)==2 and distance(*app.measurement)>0
            app.points_dialog(); button(modal(app),'Utwórz i dodawaj')
            app.tool_click(250,220); app.tool_click(280,230); app.cancel_map_mode()
            layer=app.point_layer; app.refresh_layer_tree(layer['key'])
            output=files/'punkty-wyjsciowe.shp'
            stack.enter_context(patch.object(gui.filedialog,'asksaveasfilename',return_value=str(output)))
            app.points_dialog(); dialog=modal(app); button(dialog,'Zapisz wybraną warstwę SHP…'); dialog.destroy()
            assert len(read_shp(output)['features'])==2
            report['checks'].append('Pomiar odległości, dodawanie punktów, eksport SHP i ponowny odczyt')
            # Usługa WMS pozostaje rzeczywistym połączeniem sieciowym, bez atrapy obrazu.
            app.ortho_dialog(); dialog=modal(app)
            next(w for w in descendants(dialog) if isinstance(w,ttk.Checkbutton)).invoke()
            button(dialog,'Zastosuj'); assert app.ortho
            ortho, _, _=gui.ortho_tile(z,tx,ty)
            assert ortho.size==(256,256); ortho.save(files/'ortofotomapa.png')
            report['checks'].append('Ortofotomapa: kontrolka i rzeczywisty kafelek WMS GUGiK')
            # Eksport bieżącego obrazu przez normalną ścieżkę programu.
            app.ortho=False
            app.choose_resolution('h3_r8'); app.update_idletasks()
            pdf=files/'mapa.pdf'; app.export_view(pdf)
            # startswith()/endswith() sprawdzają początek/koniec napisu i zwracają bool.
            # read_text()/write_text() odczytują/zapisują tekst pliku, read_bytes() odczytuje surowe bajty.
            assert pdf.read_bytes().startswith(b'%PDF') and pdf.stat().st_size>10000
            report['checks'].append('Eksport rzeczywistego widoku mapy do PDF')
            # Wylogowanie usuwa ustawienia połączenia, ale nie warstwy lokalne ani dane bazy.
            # monotonic() mierzy upływ czasu niezależnie od zegara systemowego, sleep() wstrzymuje wątek.
            until=time.monotonic()+30
            while app.pending_db_tiles() and time.monotonic()<until:
                app.update(); time.sleep(.05)
            app.logout_dialog(); button(modal(app),'Wyloguj')
            assert app.active_user.get()=='Bez logowania' and not any('settings' in l for l in app.layers)
            modal(app).destroy()
            report['checks'].append('Wylogowanie i usunięcie danych sesji z interfejsu')
            assert not errors, errors
        after=database_snapshot(settings)
        report['database_after']=after
        assert before==after, 'Zmieniono dane podczas testu'
        report['checks'].append('Identyczne odciski wszystkich siatek i wyników przed i po próbie')
        report['success']=True
    except Exception as error:
        # replace() na napisie zwraca nowy napis z podmienionymi fragmentami; na pliku os.replace() zastępuje plik docelowy.
        report['error']=str(error).replace(settings['password'],'[ukryte]')
        import traceback
        report['traceback']=traceback.format_exc().replace(settings['password'],'[ukryte]')
    finally:
        if app is not None:
            app.close_app()
        report['seconds']=round(time.monotonic()-started,2)
        # json.loads() zamienia tekst JSON na obiekt Pythona, dumps() wykonuje odwrotną operację.
        # read_text()/write_text() odczytują/zapisują tekst pliku, read_bytes() odczytuje surowe bajty.
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['success'] else 1
