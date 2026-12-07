# Lekki obraz Debian do uruchamiania skryptów importu i generowania siatek.
FROM debian:bookworm-slim

# Instalacja Pythona, GDAL/OGR i certyfikatów; usunięcie zbędnego cache apt.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        python3 \
        python3-venv \
        gdal-bin \
        python3-gdal \
    && rm -rf /var/lib/apt/lists/*

# Oddzielne środowisko Python z przypiętą wersją biblioteki H3.
RUN python3 -m venv --system-site-packages /opt/venv \
    && /opt/venv/bin/python -m pip install --no-cache-dir "h3==4.5.0"

# Wirtualne środowisko jest domyślnie dostępne, a katalog roboczy to /app.
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /app