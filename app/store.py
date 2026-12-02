"""Capa de almacenamiento de OptiMezclas.

Local (sin DATABASE_URL): SQLite en OPTIMEZCLAS_DATA (o data/ por defecto),
exactamente como antes. Sin dependencias nuevas.

Web (Vercel): con DATABASE_URL presente se usa Postgres (Vercel Postgres /
Neon) mediante psycopg. El resto del código no cambia: la interfaz es la
misma (connect() con execute() y filas dict, y with que confirma o revierte).

Por qué no SQLite en Vercel: el sistema de archivos de las funciones es de
solo lectura salvo /tmp, y /tmp no sobrevive entre invocaciones. La base se
perdería en cada llamada. Postgres es el almacén persistente.
"""
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).parent
DATA = Path(os.environ.get('OPTIMEZCLAS_DATA', ROOT.parent / 'data'))
SQLITE_DB = DATA / 'optimezclas.sqlite3'
DATABASE_URL = os.environ.get('DATABASE_URL', '')


def backend():
    return 'postgres' if DATABASE_URL else 'sqlite'


class Cursor:
    """Cursor con filas dict, igual para SQLite y Postgres."""

    def __init__(self, raw):
        self._raw = raw

    def fetchone(self):
        row = self._raw.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(r) for r in self._raw.fetchall()]

    def __iter__(self):
        for row in self._raw:
            yield dict(row)


class Connection:
    """Conexión con execute() y with que confirma/revierte y cierra.

    Ojo: connect() devuelve este objeto directamente (no es un
    @contextmanager): el `with` llama a __enter__/__exit__ de aquí.
    """

    def __init__(self, raw, is_pg):
        self._raw = raw
        self._pg = is_pg

    def execute(self, sql, params=()):
        if self._pg:
            # El código usa ? como en SQLite; Postgres usa %s.
            sql = sql.replace('?', '%s')
        return Cursor(self._raw.execute(sql, params))

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self._raw.commit()
            else:
                self._raw.rollback()
        finally:
            self._raw.close()
        return False


def connect():
    """Devuelve una Connection (úsala con `with`)."""
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row
        con = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        return Connection(con, True)
    con = sqlite3.connect(SQLITE_DB, timeout=20)
    con.row_factory = sqlite3.Row
    return Connection(con, False)


def init_db(default_scenario):
    """Crea las tablas si faltan y marca como interrumpidas las ejecuciones
    que quedaron a medias (reinicio o función que se cortó). Siembra el caso
    base cuando no hay ningún escenario."""
    from datetime import datetime, timezone

    def now():
        return datetime.now(timezone.utc).isoformat()

    if backend() == 'sqlite':
        DATA.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        if backend() == 'sqlite':
            db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE IF NOT EXISTS scenarios '
                   '(id TEXT PRIMARY KEY, name TEXT, updated TEXT, data TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS runs '
                   '(id TEXT PRIMARY KEY, name TEXT, created TEXT, status TEXT, '
                   'progress INTEGER, total INTEGER, scenario TEXT, result TEXT, '
                   'error TEXT)')
        db.execute("UPDATE runs SET status='interrupted',"
                   "error='La aplicación se reinició durante la ejecución.' "
                   "WHERE status='running'")
        if not db.execute('SELECT id FROM scenarios LIMIT 1').fetchone():
            import json
            s = default_scenario()
            db.execute('INSERT INTO scenarios VALUES (?,?,?,?)',
                       ('base', s['name'], now(), json.dumps(s)))
