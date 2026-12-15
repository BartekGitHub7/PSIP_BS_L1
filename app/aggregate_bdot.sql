-- Agregacja przestrzenna BDOT10k do siatek H3. Blok PL/pgSQL wykonuje obliczenia dla R6, R7 i R8.
DO $$
DECLARE
    grid_name text;
    layer_record record;
    column_name text;
    measure_sql text;
    layer_count integer := 0;
BEGIN
    -- FOREACH przechodzi po wartościach tablicy, tutaj po trzech nazwach tabel H3.
    FOREACH grid_name IN ARRAY ARRAY['h3_r6', 'h3_r7', 'h3_r8']
    LOOP
        -- Przycinamy obszar obliczen do granicy powiatu.
        DROP TABLE IF EXISTS pg_temp.clipped_cells;

        -- EXECUTE format() buduje i wykonuje dynamiczne SQL; %I cytuje identyfikator (nazwę tabeli/kolumny), %L literał, %s wstawia tekst.
        EXECUTE format(
            'CREATE TEMP TABLE clipped_cells AS
             SELECT g.h3_id,
                    ST_CollectionExtract(
                        ST_Intersection(g.geom, p.geom), 3
                    ) AS geom
             FROM grid.%I g
             CROSS JOIN (
                 SELECT ST_UnaryUnion(
                     ST_Collect(ST_MakeValid(geom))
                 ) AS geom
                 FROM public.powiat
             ) p',
            grid_name
        );

        -- ST_Intersection zwraca część wspólną, ST_CollectionExtract(...,3) zachowuje poligony (2 oznacza linie). ST_MakeValid naprawia geometrię, ST_Collect grupuje, ST_UnaryUnion scala nakładające się części.
        -- Indeksy tabeli tymczasowej przyspieszają wyszukiwanie przestrzenne i odwołania do ID komórki.
        CREATE INDEX ON clipped_cells USING gist (geom);
        CREATE INDEX ON clipped_cells (h3_id);
        -- ANALYZE aktualizuje statystyki planera zapytań po zbudowaniu indeksów.
        ANALYZE clipped_cells;

        -- Odczyt warstw BDOT z metadanych PostGIS; typ obiektu rozpoznawany jest z sufiksu nazwy.
        FOR layer_record IN
            SELECT f_table_name AS table_name
            FROM public.geometry_columns
            WHERE f_table_schema = 'bdot'
              AND f_geometry_column = 'geom'
              AND f_table_name ~ '^ot_[a-z0-9]+_[alp]$'
            ORDER BY f_table_name
        LOOP
            -- Wybór rodzaju agregacji: powierzchnia dla poligonów, długość dla linii, liczba dla punktów.
            -- right(nazwa, 2) zwraca dwa ostatnie znaki, czyli sufiks typu geometrii.
            IF right(layer_record.table_name, 2) = '_a' THEN
                column_name := layer_record.table_name || '_area_m2';
                -- W tych warstwach poligony moga nakladac sie na siebie.
                -- Ich zwykla suma przekracza powierzchnie pojedynczej komorki.
                -- ST_Area oblicza pole geometrii; SUM dodaje pola, natomiast unia usuwa podwójne pokrycie.
                IF layer_record.table_name IN ('ot_adja_a', 'ot_adms_a') THEN
                    measure_sql :=
                        'ST_Area(ST_UnaryUnion(ST_Collect(
                            ST_CollectionExtract(
                                ST_Intersection(c.geom, b.geom), 3
                            )
                        )))';
                ELSE
                    measure_sql :=
                        'SUM(ST_Area(ST_CollectionExtract(
                            ST_Intersection(c.geom, b.geom), 3)))';
                END IF;

            ELSIF right(layer_record.table_name, 2) = '_l' THEN
                column_name := layer_record.table_name || '_length_m';
                -- Intersect moze zwrocic EMPTY takze dla calej linii
                -- wewnatrz komorki. Wtedy bierzemy dlugosc oryginalu.
                -- ST_Covers sprawdza, czy cała geometria leży w komórce (wraz z granicą); ST_Length mierzy długość.
                measure_sql :=
                    'SUM(CASE
                        WHEN ST_Covers(c.geom, b.geom)
                            THEN ST_Length(b.geom)
                        ELSE ST_Length(ST_CollectionExtract(
                            ST_Intersection(c.geom, b.geom), 2
                        ))
                    END)';

            ELSE
                column_name := layer_record.table_name || '_count';
            END IF;

            -- Utworzenie kolumny docelowej przed zapisaniem zagregowanych wartości.
            EXECUTE format(
                'ALTER TABLE grid.%I
                 ADD COLUMN IF NOT EXISTS %I double precision',
                grid_name, column_name
            );

            RAISE NOTICE 'Obliczam grid.%: %',
                grid_name, column_name;

            IF right(layer_record.table_name, 2) = '_p' THEN
                -- Obiekt na granicy komorek liczymy tylko raz:
                -- przypisujemy go do najmniejszego h3_id.
                -- DISTINCT ON pozostawia jeden wiersz dla każdego ogc_fid według ORDER BY; COUNT(*) liczy przypisane rekordy, COALESCE zastępuje NULL zerem.
                EXECUTE format(
                    'WITH assigned AS (
                         SELECT DISTINCT ON (b.ogc_fid)
                                b.ogc_fid, c.h3_id
                         FROM bdot.%I b
                         JOIN clipped_cells c
                           ON ST_Intersects(c.geom, b.geom)
                         ORDER BY b.ogc_fid, c.h3_id
                     ),
                     totals AS (
                         SELECT h3_id, count(*) AS value
                         FROM assigned
                         GROUP BY h3_id
                     )
                     UPDATE grid.%I g
                     SET %I = COALESCE(
                         (SELECT t.value FROM totals t
                          WHERE t.h3_id = g.h3_id), 0
                     )',
                    layer_record.table_name,
                    grid_name,
                    column_name
                );
            ELSE
                -- ST_Intersects zwraca prawdę, gdy geometrie mają wspólny punkt; COALESCE(...,0) daje zero, gdy agregat nie ma wyniku.
                EXECUTE format(
                    'UPDATE grid.%I g
                     SET %I = COALESCE((
                         SELECT %s
                         FROM clipped_cells c
                         JOIN bdot.%I b
                           ON ST_Intersects(c.geom, b.geom)
                         WHERE c.h3_id = g.h3_id
                     ), 0)',
                    grid_name,
                    column_name,
                    measure_sql,
                    layer_record.table_name
                );
            END IF;

            layer_count := layer_count + 1;
        END LOOP;
    END LOOP;

    RAISE NOTICE 'Gotowe: obliczono % kolumn lacznie.', layer_count;
END
$$;