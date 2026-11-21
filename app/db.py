"""Storage for the e-farming marketplace.

Uses Postgres when DATABASE_URL is set (production, e.g. Render) and a local SQLite
file otherwise (development). SQL is written once with `?` placeholders; the Postgres
connection wrapper translates the few dialect differences.
"""
import hashlib
import os
import re
import secrets
import sqlite3
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):  # some hosts still hand out the old scheme
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
USE_PG = DATABASE_URL.startswith("postgresql://")
DB_PATH = Path(os.environ.get("EFARM_DB", Path(__file__).resolve().parent.parent / "efarm.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    pw_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',   -- landowner | farmer | buyer | member
    state TEXT DEFAULT '',
    district TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS land (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    village TEXT DEFAULT '',
    acres REAL NOT NULL,
    soil TEXT DEFAULT '',
    water TEXT DEFAULT '',
    price_per_acre_year INTEGER NOT NULL,
    min_years INTEGER DEFAULT 1,
    description TEXT DEFAULT '',
    status TEXT DEFAULT 'available',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS plots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    size_sqft INTEGER NOT NULL,
    monthly_fee INTEGER NOT NULL,
    crops TEXT DEFAULT '',
    includes TEXT DEFAULT '',
    description TEXT DEFAULT '',
    slots INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT 'kg',
    price INTEGER NOT NULL,
    quantity REAL NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    organic INTEGER DEFAULT 0,
    description TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS enquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,                     -- land | plot
    item_id INTEGER NOT NULL,
    from_user INTEGER NOT NULL REFERENCES users(id),
    to_user INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL,
    status TEXT DEFAULT 'pending',          -- pending | accepted | declined
    lease_draft TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    buyer_id INTEGER NOT NULL REFERENCES users(id),
    farmer_id INTEGER NOT NULL REFERENCES users(id),
    qty REAL NOT NULL,
    total INTEGER NOT NULL,
    address TEXT NOT NULL,
    status TEXT DEFAULT 'placed',           -- placed | confirmed | delivered | cancelled
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def _pg_schema(sql: str) -> str:
    sql = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
    sql = sql.replace(" REAL ", " DOUBLE PRECISION ")
    return sql.replace("DEFAULT CURRENT_TIMESTAMP", "DEFAULT (to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))")


class _PgResult:
    def __init__(self, cur, lastrowid=None):
        self._cur, self.lastrowid = cur, lastrowid

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _PgConnection:
    """Gives a psycopg connection the small slice of the sqlite3 API this app uses."""

    _INSERT_WITH_ID = re.compile(r"^\s*INSERT\s+INTO\s+(users|land|plots|products|enquiries|orders)\b", re.I)

    def __init__(self):
        import psycopg
        from psycopg.rows import dict_row
        self._conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)

    def execute(self, sql: str, args=()):
        sql = sql.replace("?", "%s").replace(" LIKE ", " ILIKE ")
        if self._INSERT_WITH_ID.match(sql):
            cur = self._conn.execute(sql + " RETURNING id", args)
            return _PgResult(cur, cur.fetchone()["id"])
        return _PgResult(self._conn.execute(sql, args))

    def executescript(self, script: str):
        self._conn.execute(script)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type:
            self._conn.rollback()
        else:
            self._conn.commit()
        self._conn.close()


class _SqliteConnection(sqlite3.Connection):
    """sqlite3 connection that also closes (not just commits) at the end of a `with` block."""

    def __exit__(self, *exc):
        result = super().__exit__(*exc)
        self.close()
        return result


def connect():
    if USE_PG:
        return _PgConnection()
    conn = sqlite3.connect(DB_PATH, factory=_SqliteConnection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(_pg_schema(SCHEMA) if USE_PG else SCHEMA)


def rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return digest.hex(), salt


def verify_password(password: str, pw_hash: str, salt: str) -> bool:
    return secrets.compare_digest(hash_password(password, salt)[0], pw_hash)


def new_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
    return token


# ---------- search helpers (shared by the REST API and the AI agent's tools) ----------

def search_land(conn, state=None, district=None, q=None, max_price=None, min_acres=None,
                water=None, limit=50):
    sql = ("SELECT l.*, u.name AS owner_name FROM land l JOIN users u ON u.id = l.owner_id "
           "WHERE l.status = 'available'")
    args: list = []
    if state:
        sql += " AND l.state LIKE ?"; args.append(f"%{state}%")
    if district:
        sql += " AND l.district LIKE ?"; args.append(f"%{district}%")
    if q:
        sql += " AND (l.title LIKE ? OR l.description LIKE ? OR l.soil LIKE ? OR l.village LIKE ?)"
        args += [f"%{q}%"] * 4
    if max_price:
        sql += " AND l.price_per_acre_year <= ?"; args.append(max_price)
    if min_acres:
        sql += " AND l.acres >= ?"; args.append(min_acres)
    if water:
        sql += " AND l.water LIKE ?"; args.append(f"%{water}%")
    sql += " ORDER BY l.created_at DESC, l.id DESC LIMIT ?"; args.append(limit)
    return rows(conn.execute(sql, args))


def search_plots(conn, state=None, district=None, q=None, max_fee=None, limit=50):
    sql = ("SELECT p.*, u.name AS farmer_name FROM plots p JOIN users u ON u.id = p.farmer_id "
           "WHERE p.slots > 0")
    args: list = []
    if state:
        sql += " AND p.state LIKE ?"; args.append(f"%{state}%")
    if district:
        sql += " AND p.district LIKE ?"; args.append(f"%{district}%")
    if q:
        sql += " AND (p.title LIKE ? OR p.crops LIKE ? OR p.description LIKE ?)"
        args += [f"%{q}%"] * 3
    if max_fee:
        sql += " AND p.monthly_fee <= ?"; args.append(max_fee)
    sql += " ORDER BY p.created_at DESC, p.id DESC LIMIT ?"; args.append(limit)
    return rows(conn.execute(sql, args))


def search_products(conn, q=None, category=None, state=None, organic=None, max_price=None, limit=50):
    sql = ("SELECT p.*, u.name AS farmer_name FROM products p JOIN users u ON u.id = p.farmer_id "
           "WHERE p.quantity > 0")
    args: list = []
    if q:
        sql += " AND (p.name LIKE ? OR p.description LIKE ?)"; args += [f"%{q}%"] * 2
    if category:
        sql += " AND p.category = ?"; args.append(category)
    if state:
        sql += " AND p.state LIKE ?"; args.append(f"%{state}%")
    if organic:
        sql += " AND p.organic = 1"
    if max_price:
        sql += " AND p.price <= ?"; args.append(max_price)
    sql += " ORDER BY p.created_at DESC, p.id DESC LIMIT ?"; args.append(limit)
    return rows(conn.execute(sql, args))
