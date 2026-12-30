import csv
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEVELS = ["location", "department", "category", "subcategory"]

# The supplied SKU data spells "Perimeter" wrong; without this the sample search finds nothing.
SPELLING_FIXES = {"Permiter": "Perimeter"}


def connect():
    path = os.getenv("DB_PATH", ROOT / "metadata.db")
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def read_csv(name):
    with open(ROOT / "data" / name, newline="") as f:
        return list(csv.DictReader(f))


def init_db():
    """Create the tables and load the CSV files, only when the database is new."""
    conn = connect()
    try:
        with conn:  # one transaction: a failed load leaves nothing half done
            conn.execute("BEGIN")
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'location'").fetchone():
                create_and_load(conn)
    finally:
        conn.close()


def create_and_load(conn):
    parent = None
    for level in LEVELS:
        parent_column = (
            f"parent_id INTEGER NOT NULL REFERENCES {parent}(id) ON DELETE CASCADE,"
            if parent else "parent_id INTEGER NOT NULL DEFAULT 0,"
        )
        conn.execute(f"""
            CREATE TABLE {level} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                {parent_column}
                name TEXT NOT NULL COLLATE NOCASE,
                description TEXT NOT NULL DEFAULT '',
                UNIQUE (parent_id, name)
            )""")
        parent = level

    conn.execute("""
        CREATE TABLE sku (
            sku INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            location TEXT NOT NULL COLLATE NOCASE,
            department TEXT NOT NULL COLLATE NOCASE,
            category TEXT NOT NULL COLLATE NOCASE,
            subcategory TEXT NOT NULL COLLATE NOCASE
        )""")

    for row in read_csv("metadata.csv"):
        parent_id = 0
        for level, column in zip(LEVELS, ["Location", "Department", "Category", "SubCategory"]):
            conn.execute(
                f"INSERT OR IGNORE INTO {level} (parent_id, name) VALUES (?, ?)",
                (parent_id, row[column]),
            )
            parent_id = conn.execute(
                f"SELECT id FROM {level} WHERE parent_id = ? AND name = ?",
                (parent_id, row[column]),
            ).fetchone()["id"]

    for row in read_csv("sku.csv"):
        location = SPELLING_FIXES.get(row["LOCATION"], row["LOCATION"])
        conn.execute(
            "INSERT INTO sku VALUES (?, ?, ?, ?, ?, ?)",
            (row["SKU"], row["NAME"], location, row["DEPARTMENT"],
             row["CATEGORY"], row["SUBCATEGORY"]),
        )
