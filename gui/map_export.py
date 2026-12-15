"""Export the rendered map, graphic scale and its ordered legend to PDF."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from textwrap import wrap

from matplotlib.backends.backend_pdf import FigureCanvasPdf
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from iop_display import NO_DATA_COLOR, legend_value, passability_color


# Eksport aktualnego obrazu mapy, legendy, podziałki i informacji o źródle do PDF.
def export_pdf(filename, image, layers, scale, mode, source, render_lock):
    width, height = image.size
    map_height = 10 * height / width
    rows = 1 + (len(layers) - 1) // 3 if layers else 0
    footer = 0.55 + rows * 0.76
    page_height = map_height + footer + 0.52
    # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
    with render_lock:
        # Matplotlib Figure przechowuje rysunek; CanvasAgg/Pdf renderuje go do obrazu/PDF, kolekcje grupują obiekty graficzne.
        figure = Figure(figsize=(10.4, page_height), facecolor="white", dpi=max(100, width/10))
        axes = figure.add_axes((0.2/10.4, footer/page_height, 10/10.4, map_height/page_height))
        axes.imshow(image)
        axes.set_axis_off()
        figure.text(0.02, 1 - 0.29/page_height, "PSIP · mapa bieżącego widoku", fontsize=14, weight="bold")
        length, label = scale
        if length:
            y = height - 18
            axes.plot([16, 16, 16+length, 16+length], [y-5, y, y, y-5], color="white", lw=5)
            axes.plot([16, 16, 16+length, 16+length], [y-5, y, y, y-5], color="black", lw=1.4)
            # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
            axes.text(16, y-8, label, fontsize=8, bbox=dict(facecolor="white", edgecolor="none", pad=1))
        figure.text(0.02, 0.18/page_height, "EPSG:3857" + ("   |   " + source if source else ""), fontsize=9)
        # Legenda warstw: skala tematyczna dla siatek i pojedyncze symbole dla pozostałych warstw.
        # enumerate() zwraca pary (indeks, element); start ustala pierwszy indeks.
        # sorted() tworzy posortowaną listę; sort() zmienia listę w miejscu; reversed() odwraca kolejność iteracji.
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        for index, layer in enumerate(reversed(layers)):
            x = 0.02 + index % 3 * 0.32
            y = (footer - 0.19 - index//3 * 0.76) / page_height
            # join() skleja napisy z kolekcji, wstawiając między nie separator.
            title = "\n".join(wrap(layer["table"], width=34, max_lines=2, placeholder="…"))
            figure.text(x, y, title, fontsize=8, va="top")
            y -= 0.34 / page_height
            if layer["is_grid"]:
                # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
                for step in range(28):
                    color = passability_color(legend_value(2*step/27-1, mode), mode)
                    figure.add_artist(Rectangle((x+step*0.002, y), 0.0021, 0.10/page_height,
                                                transform=figure.transFigure, color=color, linewidth=0))
                figure.add_artist(Rectangle((x+0.06, y), 0.01, 0.10/page_height,
                                            transform=figure.transFigure, color=NO_DATA_COLOR, linewidth=0))
                figure.add_artist(Rectangle((x+0.074, y), 0.01, 0.10/page_height,
                                            transform=figure.transFigure, fill=False, hatch="///", linewidth=0.3))
                text = "IOP −1…+1" if mode == "reference" else "IOP −0,5…+0,5 (nasycenie)"
                figure.text(x+0.089, y, text, fontsize=7)
                figure.text(x, y-0.14/page_height, "Szary: brak IOP   ///: małe pokrycie", fontsize=7)
            else:
                figure.add_artist(Rectangle((x, y), 0.024, 0.10/page_height,
                                            transform=figure.transFigure, color=layer["color"], linewidth=0))
        # Zapis przez plik tymczasowy; zastąpienie pliku docelowego dopiero po wygenerowaniu PDF.
        # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
        # Tymczasowy katalog/plik izoluje wyniki testu lub eksportu od docelowych danych.
        with NamedTemporaryFile(dir=filename.parent, suffix=".pdf", delete=False) as temporary:
            # Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
            path = Path(temporary.name)
        # try/except obsługuje wyjątki; pozwala przechwycić błąd zamiast niekontrolowanie zakończyć program.
        try:
            # Matplotlib Figure przechowuje rysunek; CanvasAgg/Pdf renderuje go do obrazu/PDF, kolekcje grupują obiekty graficzne.
            FigureCanvasPdf(figure).print_pdf(path)
            # replace() na napisie zwraca nowy napis z podmienionymi fragmentami; na pliku os.replace() zastępuje plik docelowy.
            # os.replace() zastępuje plik docelowy, unlink() usuwa plik; missing_ok=True toleruje jego brak.
            os.replace(path, filename)
        finally:
            # os.replace() zastępuje plik docelowy, unlink() usuwa plik; missing_ok=True toleruje jego brak.
            path.unlink(missing_ok=True)
