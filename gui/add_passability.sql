-- Przejezdnosc -1..1; NULL oznacza brak obliczonego wyniku.
-- Bez aktualizowania wynikow; migracja starego CHECK 0..1 na -1..1.
\set ON_ERROR_STOP on
-- Migracja schematu jest wykonywana w jednej transakcji, bez przeliczania wyników.
BEGIN;
DO $$
DECLARE t text;
BEGIN
    -- Dodanie kolumny i właściwego ograniczenia zakresu we wszystkich trzech tabelach.
    FOREACH t IN ARRAY ARRAY['h3_r6','h3_r7','h3_r8'] LOOP
        -- to_regclass() zwraca identyfikator tabeli lub NULL; format(%I) cytuje nazwę.
        IF to_regclass(format('grid.%I',t)) IS NULL THEN
            RAISE EXCEPTION 'Brak tabeli grid.%',t;
        END IF;
        -- EXECUTE format() wykonuje SQL z nazwą tabeli określaną w pętli.
        EXECUTE format(
            'ALTER TABLE grid.%I ADD COLUMN IF NOT EXISTS przejezdnosc double precision',t
        );

        -- Stare ograniczenie blokuje wszystkie wartosci ujemne.
        EXECUTE format(
            'ALTER TABLE grid.%I DROP CONSTRAINT IF EXISTS przejezdnosc_range_0_1',t
        );

        -- NOT EXISTS sprawdza brak pasującego rekordu w katalogu ograniczeń pg_constraint.
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conrelid=to_regclass(format('grid.%I',t))
              AND conname='przejezdnosc_range_minus1_1'
        ) THEN
            EXECUTE format(
                'ALTER TABLE grid.%I ADD CONSTRAINT przejezdnosc_range_minus1_1 '
                'CHECK (przejezdnosc IS NULL OR '
                '(przejezdnosc BETWEEN -1 AND 1 '
                'AND przejezdnosc::text NOT IN (''NaN'',''Infinity'',''-Infinity'')))',
                t
            );
        END IF;

        EXECUTE format('COMMENT ON COLUMN grid.%I.przejezdnosc IS %L',
            t,'Wskaznik od -1 do 1. NULL = brak obliczonego wyniku.');
    END LOOP;
END $$;
COMMIT;

-- Kontrola liczby komórek i liczby zapisanych wyników po migracji.
-- COUNT(*) liczy wszystkie wiersze, COUNT(przejezdnosc) pomija wartości NULL.
SELECT 'h3_r6' AS siatka,count(*) AS komorki,count(przejezdnosc) AS z_wynikiem FROM grid.h3_r6
UNION ALL SELECT 'h3_r7',count(*),count(przejezdnosc) FROM grid.h3_r7
UNION ALL SELECT 'h3_r8',count(*),count(przejezdnosc) FROM grid.h3_r8;
