"""Promote audited aggregate inputs to QA, preserving geometry and existing fields.
Default validates and rolls back. Full database backup must precede --write.
"""
import argparse
import subprocess
from pathlib import Path
import psycopg
from psycopg import sql

# Parametry uruchomienia i zabezpieczenie gałęzi przy zapisie do QA.
# argparse definiuje opcje wiersza poleceń; parse_args() zamienia podane argumenty na obiekt z wartościami.
p=argparse.ArgumentParser(description=__doc__)
# argparse definiuje opcje wiersza poleceń; parse_args() zamienia podane argumenty na obiekt z wartościami.
p.add_argument('--write',action='store_true')
p.add_argument('--database',choices=['psip','iop_rehearsal_20261103'],default='psip')
a=p.parse_args()
# Path tworzy obiekt ścieżki; operator / łączy jej części niezależnie od systemu.
# resolve() ustala ścieżkę bezwzględną; with_name()/with_suffix() zmieniają nazwę/rozszerzenie ścieżki.
root=Path(__file__).resolve().parents[1]
# strip() usuwa białe znaki z obu końców napisu; nie usuwa znaków ze środka.
# subprocess uruchamia zewnętrzny proces; check_output zwraca wyjście, a check=True w run zgłasza błąd procesu.
branch=subprocess.check_output(['git','branch','--show-current'],cwd=root,text=True).strip()
if a.write and a.database=='psip' and branch!='env-qa':
    # raise jawnie zgłasza wyjątek, gdy warunek poprawności nie został spełniony.
    raise ValueError('Production QA data promotion requires env-qa branch')
# Odczyt konfiguracji połączenia z kontenera i otwarcie sesji PostgreSQL.
def connect(env,port,database):
    # strip() usuwa białe znaki z obu końców napisu; nie usuwa znaków ze środka.
    # subprocess uruchamia zewnętrzny proces; check_output zwraca wyjście, a check=True w run zgłasza błąd procesu.
    password=subprocess.check_output(['docker','exec',f'remote-db-{env}-postgis-1','printenv','POSTGRES_PASSWORD'],text=True).strip()
    # psycopg.connect() otwiera sesję PostgreSQL z parametrami połączenia; with zarządza kontekstem sesji.
    return psycopg.connect(host='localhost',port=port,dbname=database,user='psip',password=password)
# Porównanie danych wejściowych TEST i QA w transakcjach; domyślnie bez trwałego zapisu.
# with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
with connect('env-test',5444,'psip') as source,connect('env-qa',5445,a.database) as target:
    # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
    source.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    # execute() wykonuje polecenie SQL, executemany() powtarza je dla kolejnych zestawów parametrów.
    target.execute("SET lock_timeout='10s'")
    # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
    for r in (6,7,8):
        table=f'h3_r{r}'
        # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
        relation=sql.Identifier('grid',table)
        # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
        target.execute(sql.SQL('LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE').format(relation))
        # sql.SQL tworzy fragment SQL, sql.Identifier bezpiecznie cytuje nazwę tabeli/kolumny; dane przekazuje się osobno.
        # ST_AsGeoJSON()/ST_AsText()/ST_AsEWKB() serializują geometrię do odpowiedniego formatu.
        identity=sql.SQL('SELECT h3_id::text,encode(ST_AsEWKB(geom),\'hex\') FROM {} ORDER BY h3_id').format(relation)
        # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
        assert source.execute(identity).fetchall()==target.execute(identity).fetchall(), 'QA geometry/ID differs: '+table
        # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
        columns=source.execute("SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='grid' AND table_name=%s AND left(column_name,3)='ot_' ORDER BY column_name",(table,)).fetchall()
        # any() zwraca True, gdy co najmniej jeden warunek jest prawdziwy; all() wymaga wszystkich.
        # Wyrażenie z for wewnątrz nawiasów tworzy kolekcję lub generator bez rozpisywania osobnej pętli.
        assert len(columns)==68 and all(t=='double precision' for _,t in columns), columns
        names=[n for n,_ in columns]
        existing={n for n, in target.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='grid' AND table_name=%s",(table,))}
        # join() skleja napisy z kolekcji, wstawiając między nie separator.
        fields=sql.SQL(',').join(map(sql.Identifier,names))
        # fetchone() pobiera jeden rekord lub None, fetchall() wszystkie pozostałe rekordy wyniku.
        rows=source.execute(sql.SQL('SELECT h3_id::text,{} FROM {} ORDER BY h3_id').format(fields,relation)).fetchall()
        # Refuse to overwrite populated aggregate data with different source values.
        shared=[n for n in names if n in existing]
        if shared:
            # join() skleja napisy z kolekcji, wstawiając między nie separator.
            subset=sql.SQL(',').join(map(sql.Identifier,shared))
            assert source.execute(sql.SQL('SELECT h3_id::text,{} FROM {} ORDER BY h3_id').format(subset,relation)).fetchall()==target.execute(sql.SQL('SELECT h3_id::text,{} FROM {} ORDER BY h3_id').format(subset,relation)).fetchall(), 'QA existing aggregates differ'
        for name in names:
            if name not in existing:
                target.execute(sql.SQL('ALTER TABLE {} ADD COLUMN {} double precision').format(relation,sql.Identifier(name)))
        # join() skleja napisy z kolekcji, wstawiając między nie separator.
        assignments=sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(n)) for n in names)
        # with otwiera kontekst i automatycznie wykonuje jego procedurę sprzątania (np. zamknięcie pliku).
        with target.cursor() as cur:
            # set() tworzy zbiór bez duplikatów, dict() słownik klucz–wartość, tuple() niezmienną krotkę.
            cur.executemany(sql.SQL('UPDATE {} SET {} WHERE h3_id::text=%s').format(relation,assignments),[tuple(v[1:])+(v[0],) for v in rows])
        print(table,len(rows),'geometry/IDs identical; 68 aggregate columns promoted')
    # read_text()/write_text() odczytują/zapisują tekst pliku, read_bytes() odczytuje surowe bajty.
    migration=(root/'gui/add_passability.sql').read_text(encoding='utf-8')
    # Execute only the migration body within the same atomic transaction.
    body=migration[migration.index('DO $$'):migration.index('COMMIT;')]
    target.execute(body)
    if not a.write:
        target.rollback()
        print('DRY RUN: all QA changes rolled back')
    else:
        print('COMMIT: QA inputs ready for independent IOP calculation')
