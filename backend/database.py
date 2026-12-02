import json
import os
import shutil
import sqlite3
import sys

APP_DATA_NAME = "CentralDeMidia"


def get_app_root() -> str:
    """Retorna a pasta raiz do aplicativo (funciona em Python normal, embarcado ou compilado)."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_user_data_dir() -> str:
    """Retorna o diretório gravável do usuário (%LOCALAPPDATA%\\CentralDeMidia no Windows)."""
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(local_app_data, APP_DATA_NAME)
    return os.path.join(os.path.expanduser("~"), f".{APP_DATA_NAME.lower()}")


BASE_DIR = get_app_root()
DATA_DIR = get_user_data_dir()
TEMP_DIR = os.path.join(DATA_DIR, "temp")
DB_PATH = os.path.join(DATA_DIR, "app.db")

DEFAULT_THEME = {
    "--bg-main": "#12131a",
    "--bg-surface": "#1c1e2a",
    "--bg-elevated": "#262938",
    "--accent": "#4f8cff",
    "--accent-hover": "#3a75e6",
    "--text-primary": "#f1f3f9",
    "--text-secondary": "#a0a6bd",
    "--border-color": "#32364a",
}


def _migrate_legacy_db():
    """Copia uma única vez o banco antigo (projeto/data/app.db) para %LOCALAPPDATA%."""
    if os.path.exists(DB_PATH):
        return
    legacy_db = os.path.join(BASE_DIR, "data", "app.db")
    if os.path.isfile(legacy_db):
        os.makedirs(DATA_DIR, exist_ok=True)
        try:
            shutil.copy2(legacy_db, DB_PATH)
        except Exception:
            pass


def get_connection():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(TEMP_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    _migrate_legacy_db()
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tool TEXT NOT NULL,
            action TEXT NOT NULL,
            source_name TEXT NOT NULL,
            output_name TEXT NOT NULL,
            output_path TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("SELECT value FROM settings WHERE key = 'theme'")
    if cursor.fetchone() is None:
        cursor.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)",
            ("theme", json.dumps(DEFAULT_THEME)),
        )

    conn.commit()
    conn.close()