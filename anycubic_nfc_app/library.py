"""
Filament library: every filament that is written to or scanned from a tag is stored here (SQLite).
Identical filaments (same type, color, temperatures, weight, ...) end up in one entry; the tag UIDs are collected.
"""
import hashlib
import json
import sqlite3
import threading
import time
from typing import Any, Optional

from .paths import user_data_dir

DB_FILE = user_data_dir() / "filaments.db"
_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def _init() -> None:
    with _lock, _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS filaments (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT UNIQUE NOT NULL,
                name        TEXT NOT NULL,
                note        TEXT NOT NULL DEFAULT '',
                data        TEXT NOT NULL,
                source      TEXT NOT NULL,
                uids        TEXT NOT NULL DEFAULT '[]',
                created     REAL NOT NULL,
                updated     REAL NOT NULL
            )""")


def _range(r: Optional[dict[str, Any]]) -> Optional[dict[str, int]]:
    if not isinstance(r, dict):
        return None
    clean = {k: int(r.get(k, 0) or 0) for k in ("speed_min", "speed_max", "nozzle_min", "nozzle_max")}
    return clean if any(clean.values()) else None


def _tag_text(value: Any, default: str = "") -> str:
    """
    Text exactly as it ends up on the tag (printable ASCII, max 20 characters), so that written and
    scanned versions of the same filament are recognized as identical
    """
    text = "".join(c if 32 <= ord(c) < 127 else "?" for c in str(value or default))[:20]
    return text or default


def normalize(spec: dict[str, Any]) -> dict[str, Any]:
    """
    Reduce spool data to what describes the filament (no uid, no raw research data)
    """
    data: dict[str, Any] = {
        "type": _tag_text(spec.get("type")),
        "manufacturer": _tag_text(spec.get("manufacturer"), "AC"),
        "color": str(spec.get("color", "") or "").lower(),
        "bed_min": int(spec.get("bed_min", 0) or 0),
        "bed_max": int(spec.get("bed_max", 0) or 0),
        "weight": int(spec.get("weight", 1000) or 1000),
        "range_a": _range(spec.get("range_a")) or {"speed_min": 0, "speed_max": 0, "nozzle_min": 0, "nozzle_max": 0},
    }
    for key in ("range_b", "range_c"):
        r = _range(spec.get(key))
        if r:
            data[key] = r
    return data


def _fingerprint(data: dict[str, Any]) -> str:
    return hashlib.sha1(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    uids = json.loads(row["uids"])
    return {
        "id": row["id"],
        "name": row["name"],
        "note": row["note"],
        "data": json.loads(row["data"]),
        "source": row["source"],
        "uids": uids,
        "tag_count": len(uids),
        "created": row["created"],
        "updated": row["updated"],
    }


def record(spec: dict[str, Any], uid: Optional[str], source: str) -> Optional[int]:
    """
    Store a written ("written") or scanned ("scanned") filament. Returns the entry id.
    Empty or unusable tags are ignored.
    """
    data = normalize(spec)
    if not data["type"] or data["range_a"]["nozzle_max"] <= 0:
        return None
    fp = _fingerprint(data)
    now = time.time()
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM filaments WHERE fingerprint = ?", (fp,)).fetchone()
        if row:
            uids = json.loads(row["uids"])
            if uid and uid not in uids:
                uids.append(uid)
            conn.execute("UPDATE filaments SET uids = ?, updated = ? WHERE id = ?",
                         (json.dumps(uids), now, row["id"]))
            return row["id"]
        name = data["type"] if data["manufacturer"] in ("", "AC") else f"{data['manufacturer']} {data['type']}"
        cur = conn.execute(
            "INSERT INTO filaments (fingerprint, name, data, source, uids, created, updated) VALUES (?,?,?,?,?,?,?)",
            (fp, name, json.dumps(data), source, json.dumps([uid] if uid else []), now, now))
        return cur.lastrowid


def find_by_uid(uid: Optional[str]) -> Optional[int]:
    if not uid:
        return None
    for entry in list_all():
        if uid in entry["uids"]:
            return entry["id"]
    return None


def list_all() -> list[dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute("SELECT * FROM filaments ORDER BY updated DESC").fetchall()
    return [_row_to_dict(r) for r in rows]


def update(entry_id: int, name: Optional[str] = None, note: Optional[str] = None) -> None:
    with _lock, _connect() as conn:
        if name is not None and name.strip():
            conn.execute("UPDATE filaments SET name = ? WHERE id = ?", (name.strip()[:60], entry_id))
        if note is not None:
            conn.execute("UPDATE filaments SET note = ? WHERE id = ?", (note.strip()[:200], entry_id))


def delete(entry_id: int) -> None:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM filaments WHERE id = ?", (entry_id,))


_init()
