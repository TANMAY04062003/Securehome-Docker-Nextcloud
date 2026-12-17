import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv("DATABASE_PATH", "/app/database/securehome.db"))

def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS incidents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        device_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        title TEXT NOT NULL,
        severity TEXT NOT NULL,
        description TEXT,
        occurred_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'new',
        acknowledged_by TEXT,
        resolution_notes TEXT,
        resolved_at TEXT
    );
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT NOT NULL,
        details TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    INSERT OR IGNORE INTO settings(key, value) VALUES ('armed', '1');
    """)
    db.commit()
    db.close()

def log_audit(action, details):
    from datetime import datetime, timezone
    db = get_db()
    db.execute(
        "INSERT INTO audit_logs(action, details, created_at) VALUES (?, ?, ?)",
        (action, details, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    )
    db.commit()
    db.close()

def create_incident(device_id, event_type, title, severity, description, occurred_at):
    db = get_db()
    cur = db.execute("""
        INSERT INTO incidents(device_id, event_type, title, severity, description, occurred_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (device_id, event_type, title, severity, description, occurred_at))
    db.commit()
    incident_id = cur.lastrowid
    db.close()
    return incident_id
