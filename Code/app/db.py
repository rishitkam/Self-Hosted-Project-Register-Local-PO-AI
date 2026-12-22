"""SQLite connection, transactions and first-run setup."""
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .extraction.prompt import DEFAULT_SYSTEM, DEFAULT_USER

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")

DEFAULT_AREAS = [
    ("01", "Strategy & Organisation"),
    ("02", "IT & Digitalisation"),
    ("03", "Energy & Sustainability"),
    ("04", "Public Sector & Funding"),
    ("05", "Training & Coaching"),
]
DEFAULT_SETTINGS = {
    "company_name": "Musterberg Beratung GmbH",
    "language": "en",  # for new sessions; everyone can switch
    "engine": "ollama",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "qwen3:4b",
    "openai_url": "http://127.0.0.1:1234",
    "openai_model": "",
    "timeout_s": "180",
    "fallback_rules": "1",
}


# How a later release changes existing databases: change schema.sql and append a step here, for example
# ["ALTER TABLE projects ADD COLUMN region TEXT"]. The database remembers which steps it already had.
FIRST_VERSION = 2  # trial databases from before the first release had 0 or 1
MIGRATIONS = []


def fold(value) -> str:
    """Text for comparing: 'WÄRME', 'Wärme' and a decomposed 'ä' become the same."""
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def like_pattern(value) -> str:
    """For LIKE ... ESCAPE '\\' on a folded column: finds the text anywhere, and % and _ stand for themselves."""
    return "%" + fold(value).replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"


def now() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def connect(path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=15, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA recursive_triggers = ON")  # so INSERT OR REPLACE cannot rewrite the change log
    conn.create_function("fold", 1, fold, deterministic=True)
    return conn


@contextmanager
def tx(conn):
    """Run a block as one write transaction: everything is saved, or nothing is.

    BEGIN IMMEDIATE takes the write lock first. A second writer waits here, so two
    people creating a project at the same moment cannot read the same counter value.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def init_db(path) -> None:
    conn = connect(path)
    try:
        is_new = not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'projects'").fetchone()
        conn.executescript(SCHEMA)
        with tx(conn):
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if is_new:
                version = FIRST_VERSION + len(MIGRATIONS)
            elif version < FIRST_VERSION:
                raise RuntimeError(f"{path} comes from a trial version. Please use an empty data folder.")
            for step in MIGRATIONS[version - FIRST_VERSION:]:
                for statement in step:
                    conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {FIRST_VERSION + len(MIGRATIONS)}")
            if not conn.execute("SELECT 1 FROM practice_areas").fetchone():
                conn.executemany("INSERT INTO practice_areas (code, name) VALUES (?, ?)", DEFAULT_AREAS)
            for item in DEFAULT_SETTINGS.items():
                conn.execute("INSERT OR IGNORE INTO settings VALUES (?, ?)", item)
            if not conn.execute("SELECT 1 FROM prompts").fetchone():
                conn.execute(
                    "INSERT INTO prompts (version, system_text, user_text, note, active, created_by, created_at)"
                    " VALUES (1, ?, ?, 'Standard prompt', 1, 'system', ?)",
                    (DEFAULT_SYSTEM, DEFAULT_USER, now()),
                )
    finally:
        conn.close()


def get_settings(conn) -> dict:
    return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings")}
