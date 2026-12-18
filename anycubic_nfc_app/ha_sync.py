"""
Keeps a Home Assistant to-do list in sync with the filament library.

- Every library entry becomes one item, e.g. "2× Sunlu PETG · Schwarz · 1 kg".
- Entries with 0 spools are shown as completed.
- Ticking an item off in Home Assistant = one spool used up (the app lowers the stock and
  re-opens the item while spools are left). Un-ticking a completed item = one spool there again.
- Items are recognized by the marker "#nfc-<id>" at the end of their description; items without
  marker (added by hand) are never touched.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from . import library, settings
from .paths import user_data_dir

STATE_FILE = user_data_dir() / "ha_state.json"  # Status last sent per entry, to notice changes made in HA
MARKER_RE = re.compile(r"#nfc-(\d+)\s*$")

NEEDS_ACTION = "needs_action"
COMPLETED = "completed"

# Rough German colour names for the item text
_COLORS = [
    ("Schwarz", (25, 25, 25)), ("Weiß", (245, 245, 245)), ("Grau", (128, 128, 128)), ("Hellgrau", (190, 190, 190)),
    ("Silber", (170, 170, 175)), ("Rot", (210, 30, 30)), ("Dunkelrot", (130, 20, 30)), ("Orange", (245, 130, 20)),
    ("Gelb", (245, 215, 30)), ("Gold", (200, 160, 60)), ("Beige", (215, 190, 150)), ("Braun", (120, 75, 40)),
    ("Grün", (40, 160, 60)), ("Dunkelgrün", (20, 80, 40)), ("Hellgrün", (140, 215, 90)), ("Türkis", (30, 190, 180)),
    ("Hellblau", (120, 180, 235)), ("Blau", (40, 80, 190)), ("Dunkelblau", (20, 35, 100)), ("Lila", (120, 60, 170)),
    ("Violett", (160, 100, 210)), ("Pink", (240, 90, 160)), ("Rosa", (245, 180, 200)), ("Magenta", (200, 30, 140)),
]


def color_name(hex_color: str) -> str:
    try:
        h = hex_color.lstrip("#")
        rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return ""
    # Weighted distance, roughly matching how the eye sees differences
    def dist(c):
        return 2 * (rgb[0] - c[0]) ** 2 + 4 * (rgb[1] - c[1]) ** 2 + 3 * (rgb[2] - c[2]) ** 2
    return min(_COLORS, key=lambda item: dist(item[1]))[0]


def _weight_text(weight: int) -> str:
    return f"{weight / 1000:g} kg".replace(".", ",") if weight >= 1000 else f"{weight} g"


def item_for(entry: dict[str, Any]) -> dict[str, str]:
    """
    How an entry looks in the to-do list
    """
    d = entry["data"]
    parts = [entry["name"]]
    cname = color_name(d.get("color", ""))
    if cname:
        parts.append(cname)
    parts.append(_weight_text(d.get("weight", 1000)))
    summary = " · ".join(parts)
    if entry["stock"] > 0:
        summary = f"{entry['stock']}× {summary}"

    r = d["range_a"]
    lines = []
    if entry["manufacturer"]:
        lines.append(f"Hersteller: {entry['manufacturer']}")
    lines.append(f"Typ: {d['type']}")
    lines.append(f"Farbe: {cname} ({d.get('color', '')})" if cname else f"Farbe: {d.get('color', '')}")
    lines.append(f"Düse: {r['nozzle_min']}–{r['nozzle_max']} °C · Bett: {d['bed_min']}–{d['bed_max']} °C")
    lines.append(f"Spulen: {entry['stock']} · Tags: {entry['tag_count']}")
    if entry["note"]:
        lines.append(f"Notiz: {entry['note']}")
    lines.append("")
    lines.append("Abhaken = eine Spule verbraucht (wird von der Anycubic-NFC-App gepflegt)")
    lines.append(f"#nfc-{entry['id']}")
    return {
        "summary": summary,
        "description": "\n".join(lines),
        "status": NEEDS_ACTION if entry["stock"] > 0 else COMPLETED,
    }


class HAError(Exception):
    pass


class HAClient:
    def __init__(self, url: str, token: str, timeout: float = 10):
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(self, method: str, path: str, body: Optional[dict] = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                text = resp.read().decode("utf-8")
                return json.loads(text) if text else None
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise HAError("Token ungültig (401). Bitte einen neuen langlebigen Token eintragen.")
            if e.code == 404:
                raise HAError("Nicht gefunden (404). Stimmt die Adresse bzw. die To-do-Liste?")
            if e.code == 400:
                raise HAError(f"Home Assistant hat die Anfrage abgelehnt (400): {e.read().decode('utf-8')[:200]}")
            raise HAError(f"Home Assistant meldet Fehler {e.code}")
        except urllib.error.URLError as e:
            raise HAError(f"Home Assistant nicht erreichbar ({e.reason}). Stimmt die Adresse?")
        except (TimeoutError, OSError) as e:
            raise HAError(f"Home Assistant nicht erreichbar ({e})")

    def check(self, entity: str) -> str:
        self._request("GET", "/api/")
        state = self._request("GET", f"/api/states/{entity}")
        return state.get("attributes", {}).get("friendly_name", entity)

    def get_items(self, entity: str) -> list[dict[str, Any]]:
        result = self._request("POST", "/api/services/todo/get_items?return_response", {"entity_id": entity, "status": [NEEDS_ACTION, COMPLETED]})
        response = (result or {}).get("service_response", {})
        return response.get(entity, {}).get("items", [])

    def add_item(self, entity: str, summary: str, description: str) -> None:
        self._request("POST", "/api/services/todo/add_item",
                      {"entity_id": entity, "item": summary, "description": description})

    def update_item(self, entity: str, uid: str, summary: str, description: str, status: str) -> None:
        self._request("POST", "/api/services/todo/update_item",
                      {"entity_id": entity, "item": uid, "rename": summary, "description": description,
                       "status": status})

    def remove_items(self, entity: str, uids: list[str]) -> None:
        if uids:
            self._request("POST", "/api/services/todo/remove_item", {"entity_id": entity, "item": uids})


def _load_state() -> dict[str, str]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(state: dict[str, str]) -> None:
    STATE_FILE.write_text(json.dumps(state), encoding="utf-8")


def sync_once(client: HAClient, entity: str) -> dict[str, int]:
    """
    One full synchronisation. Returns counters for the status message.
    """
    stats = {"added": 0, "updated": 0, "removed": 0, "used_in_ha": 0}
    sent = _load_state()
    items = client.get_items(entity)
    mine: dict[int, dict[str, Any]] = {}
    duplicates: list[str] = []
    for item in items:
        m = MARKER_RE.search(item.get("description") or "")
        if not m:
            continue  # Added by hand, not ours
        entry_id = int(m.group(1))
        if entry_id in mine:
            duplicates.append(item["uid"])
        else:
            mine[entry_id] = item

    # 1) Changes made in Home Assistant (ticked / un-ticked since our last sync)
    for entry_id, item in mine.items():
        last = sent.get(str(entry_id))
        if last and item.get("status") != last:
            entry = library.get(entry_id)
            if entry is None:
                continue
            if item.get("status") == COMPLETED and entry["stock"] > 0:
                library.change_stock(entry_id, -1)
                stats["used_in_ha"] += 1
            elif item.get("status") == NEEDS_ACTION and entry["stock"] == 0:
                library.change_stock(entry_id, value=1)

    # 2) Bring the list up to date
    entries = {e["id"]: e for e in library.list_all()}
    new_sent: dict[str, str] = {}
    for entry_id, entry in entries.items():
        want = item_for(entry)
        item = mine.get(entry_id)
        if item is None:
            client.add_item(entity, want["summary"], want["description"])
            stats["added"] += 1
            if want["status"] == COMPLETED:
                # New items start open; look the uid up after adding to complete it
                for it in client.get_items(entity):
                    if (it.get("description") or "").rstrip().endswith(f"#nfc-{entry_id}"):
                        client.update_item(entity, it["uid"], want["summary"], want["description"], COMPLETED)
                        break
        elif (item.get("summary"), (item.get("description") or "").strip(), item.get("status")) != \
                (want["summary"], want["description"].strip(), want["status"]):
            client.update_item(entity, item["uid"], want["summary"], want["description"], want["status"])
            stats["updated"] += 1
        new_sent[str(entry_id)] = want["status"]

    # 3) Entries deleted in the app
    gone = [item["uid"] for entry_id, item in mine.items() if entry_id not in entries] + duplicates
    client.remove_items(entity, gone)
    stats["removed"] = len(gone)
    _save_state(new_sent)
    return stats


class HASync:
    """
    Runs the synchronisation in the background. trigger() after every change; several triggers in quick
    succession are combined into one run.
    """

    def __init__(self, on_status: Callable[[dict[str, Any]], None], on_library_changed: Callable[[], None]):
        self.on_status = on_status
        self.on_library_changed = on_library_changed
        self.status: dict[str, Any] = {"state": "off", "message": "Home Assistant: aus"}
        self._event = threading.Event()
        self._run_lock = threading.Lock()
        thread = threading.Thread(target=self._loop, name="ha-sync", daemon=True)
        thread.start()

    def trigger(self) -> None:
        self._event.set()

    def _set_status(self, state: str, message: str) -> None:
        self.status = {"state": state, "message": message, "time": time.time()}
        self.on_status(self.status)

    def _loop(self) -> None:
        last_run = 0.0
        while True:
            # Also sync every 5 minutes, so ticks made in HA arrive without doing anything in the app
            self._event.wait(timeout=300)
            self._event.clear()
            time.sleep(1.0)  # Collect changes made in quick succession
            self._event.clear()
            if time.time() - last_run < 2:
                time.sleep(2)
            self.run()
            last_run = time.time()

    def run(self) -> None:
        cfg = settings.get_all()
        if not cfg["ha_enabled"]:
            self._set_status("off", "Home Assistant: aus")
            return
        token = settings.get_token()
        if not cfg["ha_url"] or not token:
            self._set_status("error", "Home Assistant: Adresse oder Token fehlt")
            return
        with self._run_lock:
            try:
                stats = sync_once(HAClient(cfg["ha_url"], token), cfg["ha_entity"])
            except HAError as e:
                self._set_status("error", str(e))
                return
            except Exception as e:
                print(f"[Error] HA sync: {e}")
                self._set_status("error", f"Synchronisation fehlgeschlagen: {e}")
                return
        if stats["used_in_ha"]:
            self.on_library_changed()
        msg = "Mit Home Assistant abgeglichen"
        if stats["used_in_ha"]:
            msg += f" · {stats['used_in_ha']}× in HA als verbraucht abgehakt"
        self._set_status("ok", msg)


def test_connection(url: str, token: str, entity: str) -> str:
    """
    Check address, token and to-do list. Returns the list name, raises HAError.
    """
    return HAClient(url, token).check(entity)
