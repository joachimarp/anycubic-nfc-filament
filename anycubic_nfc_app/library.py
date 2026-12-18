"""
Filament library: every filament that is written to or scanned from a tag is stored here (SQLite).

An entry is identified by its manufacturer plus the tag data (type, color, temperatures, weight, ...).
The tag UIDs are collected per entry, so a scanned tag is recognized again even if the manufacturer
was only stored here and not on the tag.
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

# Original Anycubic tags carry "AC" as manufacturer
ANYCUBIC_CODE = "AC"
ANYCUBIC_NAME = "Anycubic"


EXTRA_COLUMNS = {
    "location": "TEXT NOT NULL DEFAULT ''",
    "shop_url": "TEXT NOT NULL DEFAULT ''",
    "price": "REAL",
    "min_stock": "INTEGER NOT NULL DEFAULT 0",
    "dried_at": "REAL",
}
COLUMNS = ["id", "fingerprint", "name", "note", "data", "source", "uids", "created", "updated", "manufacturer",
           "stock", "unpaired"] + list(EXTRA_COLUMNS)


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def _tag_text(value: Any, default: str = "") -> str:
    """
    Text exactly as it ends up on the tag (printable ASCII, max 20 characters), so that written and
    scanned versions of the same filament are recognized as identical
    """
    text = "".join(c if 32 <= ord(c) < 127 else "?" for c in str(value or default))[:20]
    return text or default


def clean_manufacturer(value: Any) -> str:
    return " ".join(str(value or "").split())[:40]


def tag_manufacturer_to_name(value: Any) -> str:
    """
    Manufacturer read from a tag -> name for the library ("AC" -> "Anycubic")
    """
    text = clean_manufacturer(value)
    return ANYCUBIC_NAME if text.upper() == ANYCUBIC_CODE else text


def _range(r: Optional[dict[str, Any]]) -> Optional[dict[str, int]]:
    if not isinstance(r, dict):
        return None
    clean = {k: int(r.get(k, 0) or 0) for k in ("speed_min", "speed_max", "nozzle_min", "nozzle_max")}
    return clean if any(clean.values()) else None


def normalize(spec: dict[str, Any]) -> dict[str, Any]:
    """
    Reduce spool data to what describes the filament on the tag (no uid, no raw research data)
    """
    data: dict[str, Any] = {
        "type": _tag_text(spec.get("type")),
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


def _fingerprint(data: dict[str, Any], manufacturer: str) -> str:
    key = dict(data)
    key.pop("manufacturer", None)
    key["_manufacturer"] = manufacturer.lower()
    return hashlib.sha1(json.dumps(key, sort_keys=True).encode()).hexdigest()


def _default_name(manufacturer: str, data: dict[str, Any]) -> str:
    return f"{manufacturer} {data['type']}".strip()


def _init() -> None:
    with _lock, _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS filaments (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint  TEXT UNIQUE NOT NULL,
                name         TEXT NOT NULL,
                note         TEXT NOT NULL DEFAULT '',
                data         TEXT NOT NULL,
                source       TEXT NOT NULL,
                uids         TEXT NOT NULL DEFAULT '[]',
                created      REAL NOT NULL,
                updated      REAL NOT NULL,
                manufacturer TEXT NOT NULL DEFAULT '',
                stock        INTEGER NOT NULL DEFAULT 0,
                unpaired     INTEGER NOT NULL DEFAULT 0,
                location     TEXT NOT NULL DEFAULT '',
                shop_url     TEXT NOT NULL DEFAULT '',
                price        REAL,
                min_stock    INTEGER NOT NULL DEFAULT 0,
                dried_at     REAL
            )""")
        columns = [r["name"] for r in conn.execute("PRAGMA table_info(filaments)")]
        # Columns added in later versions (simple additions without data conversion)
        for column, ddl in EXTRA_COLUMNS.items():
            if column not in columns:
                conn.execute(f"ALTER TABLE filaments ADD COLUMN {column} {ddl}")
        if "stock" not in columns:
            # Upgrade: estimate the number of spools from the tags (2 tags per spool), at least 1
            conn.execute("ALTER TABLE filaments ADD COLUMN stock INTEGER NOT NULL DEFAULT 0")
            conn.execute("ALTER TABLE filaments ADD COLUMN unpaired INTEGER NOT NULL DEFAULT 0")
            for row in conn.execute("SELECT id, uids FROM filaments").fetchall():
                tags = len(json.loads(row["uids"]))
                conn.execute("UPDATE filaments SET stock = ? WHERE id = ?", (max(1, (tags + 1) // 2), row["id"]))
        if "manufacturer" not in columns:
            # Upgrade from the version without manufacturer column
            conn.execute("ALTER TABLE filaments ADD COLUMN manufacturer TEXT NOT NULL DEFAULT ''")
            for row in conn.execute("SELECT * FROM filaments").fetchall():
                data = json.loads(row["data"])
                tag_mfr = data.pop("manufacturer", ANYCUBIC_CODE)
                if tag_mfr.upper() == ANYCUBIC_CODE:
                    manufacturer = ANYCUBIC_NAME if row["source"] == "scanned" else ""
                else:
                    manufacturer = tag_mfr
                conn.execute("UPDATE filaments SET manufacturer = ?, data = ?, fingerprint = ? WHERE id = ?",
                             (manufacturer, json.dumps(data), "migrating-" + str(row["id"]), row["id"]))
            for row in conn.execute("SELECT * FROM filaments ORDER BY updated DESC").fetchall():
                _store_fingerprint(conn, row["id"], json.loads(row["data"]), row["manufacturer"])


def _store_fingerprint(conn: sqlite3.Connection, entry_id: int, data: dict[str, Any], manufacturer: str) -> int:
    """
    Set the fingerprint of an entry. If another entry already has it, both are merged.
    :return: id of the remaining entry
    """
    fp = _fingerprint(data, manufacturer)
    other = conn.execute("SELECT * FROM filaments WHERE fingerprint = ? AND id != ?", (fp, entry_id)).fetchone()
    if other is None:
        conn.execute("UPDATE filaments SET fingerprint = ? WHERE id = ?", (fp, entry_id))
        return entry_id
    me = conn.execute("SELECT * FROM filaments WHERE id = ?", (entry_id,)).fetchone()
    uids = json.loads(other["uids"])
    for uid in json.loads(me["uids"]):
        if uid not in uids:
            uids.append(uid)
    note = other["note"] or me["note"]
    # Columns may not exist yet while an old database is being upgraded
    stock = (other["stock"] if "stock" in other.keys() else 0) + (me["stock"] if "stock" in me.keys() else 0)
    conn.execute("UPDATE filaments SET uids = ?, note = ?, updated = ? WHERE id = ?",
                 (json.dumps(uids), note, max(other["updated"], me["updated"]), other["id"]))
    if "stock" in other.keys():
        conn.execute("UPDATE filaments SET stock = ? WHERE id = ?", (stock, other["id"]))
    conn.execute("DELETE FROM filaments WHERE id = ?", (entry_id,))
    return other["id"]


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    uids = json.loads(row["uids"])
    data = json.loads(row["data"])
    data["manufacturer"] = row["manufacturer"]
    return {
        "stock": row["stock"],
        "location": row["location"],
        "shop_url": row["shop_url"],
        "price": row["price"],
        "min_stock": row["min_stock"],
        "dried_at": row["dried_at"],
        "id": row["id"],
        "name": row["name"],
        "manufacturer": row["manufacturer"],
        "note": row["note"],
        "data": data,
        "source": row["source"],
        "uids": uids,
        "tag_count": len(uids),
        "created": row["created"],
        "updated": row["updated"],
    }


def _remove_uid_elsewhere(conn: sqlite3.Connection, uid: Optional[str], keep_id: int) -> None:
    """
    A tag holds only one filament: when it is rewritten, it no longer belongs to the old entry
    """
    if not uid:
        return
    for row in conn.execute("SELECT id, uids FROM filaments WHERE id != ?", (keep_id,)).fetchall():
        uids = json.loads(row["uids"])
        if uid in uids:
            uids.remove(uid)
            conn.execute("UPDATE filaments SET uids = ? WHERE id = ?", (json.dumps(uids), row["id"]))


def _count_new_tag(conn: sqlite3.Connection, entry_id: int, tags_per_spool: int) -> None:
    """
    A new tag was written for this filament: with 2 tags per spool, every second tag starts a new spool
    (the first tag of a pair counts, the second completes it)
    """
    row = conn.execute("SELECT stock, unpaired FROM filaments WHERE id = ?", (entry_id,)).fetchone()
    stock, unpaired = row["stock"], row["unpaired"]
    if tags_per_spool <= 1:
        stock += 1
    elif unpaired:
        unpaired = 0
    else:
        stock += 1
        unpaired = 1
    conn.execute("UPDATE filaments SET stock = ?, unpaired = ? WHERE id = ?", (stock, unpaired, entry_id))


def record(spec: dict[str, Any], uid: Optional[str], source: str,
           manufacturer: Optional[str] = None, tags_per_spool: int = 2) -> Optional[int]:
    """
    Store a written ("written") or scanned ("scanned") filament. Returns the entry id.
    :param manufacturer: Manufacturer for the library. None: take it from the tag data ("AC" -> Anycubic)
    Empty or unusable tags are ignored.
    """
    data = normalize(spec)
    if not data["type"] or data["range_a"]["nozzle_max"] <= 0:
        return None
    now = time.time()
    with _lock, _connect() as conn:
        # A scanned tag we already know: return its entry (it may carry a manufacturer that isn't on the tag)
        if source == "scanned" and uid:
            for row in conn.execute("SELECT * FROM filaments").fetchall():
                if uid in json.loads(row["uids"]) and normalize(json.loads(row["data"])) == data:
                    conn.execute("UPDATE filaments SET updated = ? WHERE id = ?", (now, row["id"]))
                    return row["id"]
        if manufacturer is None:
            manufacturer = tag_manufacturer_to_name(spec.get("manufacturer"))
        manufacturer = clean_manufacturer(manufacturer)
        fp = _fingerprint(data, manufacturer)
        row = conn.execute("SELECT * FROM filaments WHERE fingerprint = ?", (fp,)).fetchone()
        new_tag = False
        if row:
            uids = json.loads(row["uids"])
            if uid and uid not in uids:
                uids.append(uid)
                new_tag = True
            conn.execute("UPDATE filaments SET uids = ?, updated = ? WHERE id = ?",
                         (json.dumps(uids), now, row["id"]))
            entry_id = row["id"]
        else:
            cur = conn.execute(
                "INSERT INTO filaments (fingerprint, name, manufacturer, data, source, uids, created, updated, stock) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (fp, _default_name(manufacturer, data), manufacturer, json.dumps(data), source,
                 json.dumps([uid] if uid else []), now, now,
                 1 if source == "scanned" else 0))  # A scanned spool is obviously there
            entry_id = cur.lastrowid
            new_tag = bool(uid) or source == "written"
        if source == "written" and new_tag:
            _count_new_tag(conn, entry_id, tags_per_spool)
        _remove_uid_elsewhere(conn, uid, entry_id)
        return entry_id


def get(entry_id: Optional[int]) -> Optional[dict[str, Any]]:
    if entry_id is None:
        return None
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM filaments WHERE id = ?", (entry_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_all() -> list[dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute("SELECT * FROM filaments ORDER BY updated DESC").fetchall()
    return [_row_to_dict(r) for r in rows]


def manufacturers() -> list[str]:
    with _lock, _connect() as conn:
        rows = conn.execute("SELECT DISTINCT manufacturer FROM filaments WHERE manufacturer != ''").fetchall()
    return sorted((r["manufacturer"] for r in rows), key=str.lower)


def _clean_url(value: Any) -> str:
    url = str(value or "").strip()[:500]
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _clean_price(value: Any) -> Optional[float]:
    try:
        price = round(float(str(value).replace(",", ".").replace("€", "").strip()), 2)
        return price if 0 <= price < 100000 else None
    except (TypeError, ValueError):
        return None


def update(entry_id: int, name: Optional[str] = None, note: Optional[str] = None,
           manufacturer: Optional[str] = None, **extra: Any) -> None:
    """
    Change an entry. extra: location, shop_url, price, min_stock, dried_at
    """
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM filaments WHERE id = ?", (entry_id,)).fetchone()
        if row is None:
            return
        if "location" in extra:
            conn.execute("UPDATE filaments SET location = ? WHERE id = ?",
                         (" ".join(str(extra["location"] or "").split())[:60], entry_id))
        if "shop_url" in extra:
            conn.execute("UPDATE filaments SET shop_url = ? WHERE id = ?", (_clean_url(extra["shop_url"]), entry_id))
        if "price" in extra:
            conn.execute("UPDATE filaments SET price = ? WHERE id = ?", (_clean_price(extra["price"]), entry_id))
        if "min_stock" in extra:
            try:
                min_stock = max(0, min(99, int(extra["min_stock"] or 0)))
            except (TypeError, ValueError):
                min_stock = 0
            conn.execute("UPDATE filaments SET min_stock = ? WHERE id = ?", (min_stock, entry_id))
        if "dried_at" in extra:
            try:
                dried_at = float(extra["dried_at"]) if extra["dried_at"] else None
            except (TypeError, ValueError):
                dried_at = None
            conn.execute("UPDATE filaments SET dried_at = ? WHERE id = ?", (dried_at, entry_id))
        if note is not None:
            conn.execute("UPDATE filaments SET note = ? WHERE id = ?", (note.strip()[:200], entry_id))
        if manufacturer is not None:
            manufacturer = clean_manufacturer(manufacturer)
            if manufacturer != row["manufacturer"]:
                conn.execute("UPDATE filaments SET manufacturer = ? WHERE id = ?", (manufacturer, entry_id))
                data = json.loads(row["data"])
                # Keep the automatic name in sync, but never overwrite a name the user chose
                if name is None and row["name"] == _default_name(row["manufacturer"], data):
                    name = _default_name(manufacturer, data)
                entry_id = _store_fingerprint(conn, entry_id, data, manufacturer)
        if name is not None and name.strip():
            conn.execute("UPDATE filaments SET name = ? WHERE id = ?", (name.strip()[:60], entry_id))


def change_stock(entry_id: int, delta: int = 0, value: Optional[int] = None) -> Optional[int]:
    """
    Change the number of spools in stock (never below 0). Returns the new value.
    """
    with _lock, _connect() as conn:
        row = conn.execute("SELECT stock FROM filaments WHERE id = ?", (entry_id,)).fetchone()
        if row is None:
            return None
        stock = max(0, min(999, value if value is not None else row["stock"] + delta))
        conn.execute("UPDATE filaments SET stock = ?, unpaired = 0, updated = ? WHERE id = ?",
                     (stock, time.time(), entry_id))
        return stock


def mark_dried(entry_ids: list[int], when: Optional[float] = None) -> None:
    with _lock, _connect() as conn:
        for entry_id in entry_ids:
            conn.execute("UPDATE filaments SET dried_at = ? WHERE id = ?", (when or time.time(), entry_id))


def export_rows() -> list[dict[str, Any]]:
    """
    All entries exactly as stored (for the backup)
    """
    with _lock, _connect() as conn:
        rows = conn.execute("SELECT * FROM filaments ORDER BY id").fetchall()
    return [{k: row[k] for k in row.keys()} for row in rows]


def import_rows(rows: list[dict[str, Any]]) -> int:
    """
    Replace the whole library with the rows of a backup. A copy of the current database is kept first.
    """
    clean = []
    for r in rows:
        if not isinstance(r, dict) or "data" not in r or "fingerprint" not in r:
            raise ValueError("Die Datei ist keine gültige Sicherung.")
        json.loads(r["data"])
        json.loads(r.get("uids") or "[]")
        clean.append({k: r.get(k) for k in COLUMNS if k in r})
    backup = DB_FILE.with_name(f"filaments-vor-import-{time.strftime('%Y%m%d-%H%M%S')}.db")
    with _lock:
        src = _connect()
        dst = sqlite3.connect(backup)
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
        with _connect() as conn:
            conn.execute("DELETE FROM filaments")
            for r in clean:
                keys = list(r.keys())
                conn.execute(f"INSERT INTO filaments ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                             [r[k] for k in keys])
    return len(clean)


def delete(entry_id: int) -> None:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM filaments WHERE id = ?", (entry_id,))


_init()
