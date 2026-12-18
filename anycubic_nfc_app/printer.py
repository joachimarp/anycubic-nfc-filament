"""
Printer data from Home Assistant (Anycubic Cloud & LAN integration):
- ACE Pro slots (type + colour per slot, loaded slot, drying)
- the spool list of the Anycubic cloud with the remaining weight per spool
and matching of both to the filament library.

The entities are found automatically by their attributes, so nothing needs to be configured.
"""
from typing import Any, Optional

# Recommended drying temperature (°C) per filament type, rough values for the ACE Pro
DRYING_TEMPS = {
    "PLA": 45, "PLA+": 45, "PLA High Speed": 45, "PLA Matte": 45, "PLA Silk": 45, "PLA Luminous": 45,
    "PETG": 55, "TPU": 50, "ABS": 60, "ASA": 60,
}
DEFAULT_DRYING_MINUTES = 360


def _rgb(hex_color: str) -> Optional[tuple[int, int, int]]:
    try:
        h = str(hex_color).lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return None


def same_color(a: str, b: str, tolerance: int = 24) -> bool:
    ra, rb = _rgb(a), _rgb(b)
    if not ra or not rb:
        return False
    return all(abs(x - y) <= tolerance for x, y in zip(ra, rb))


def same_type(a: Optional[str], b: Optional[str]) -> bool:
    return bool(a) and bool(b) and a.strip().lower() == b.strip().lower()


def discover(states: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Find the relevant entities in the list of all states (GET /api/states)
    """
    found: dict[str, Any] = {}
    for st in states:
        attrs = st.get("attributes") or {}
        eid = st.get("entity_id", "")
        if eid.startswith("sensor.") and isinstance(attrs.get("spool_info"), list) and "ace_temp" not in eid:
            found.setdefault("ace", eid)
        if eid.startswith("sensor.") and isinstance(attrs.get("spools"), list) and \
                any(isinstance(s, dict) and "remaining_g" in s for s in attrs["spools"]):
            found.setdefault("inventory", eid)
    # Drying controls belong to the same device as the ACE sensor (same entity id prefix)
    if "ace" in found:
        prefix = found["ace"].split(".", 1)[1]
        prefix = prefix[:prefix.rfind("_ace_")] if "_ace_" in prefix else prefix
        for st in states:
            eid = st.get("entity_id", "")
            obj = eid.split(".", 1)[1] if "." in eid else ""
            if not obj.startswith(prefix):
                continue
            if eid.startswith("button.") and ("trocknung_starten" in obj or "start_drying" in obj):
                found["dry_start"] = eid
            elif eid.startswith("button.") and ("trocknen_stoppen" in obj or "stop_drying" in obj):
                found["dry_stop"] = eid
            elif eid.startswith("number.") and ("trocknungstemperatur" in obj or "drying_temp" in obj):
                found["dry_temp"] = eid
            elif eid.startswith("number.") and ("trocknungsdauer" in obj or "drying_duration" in obj):
                found["dry_minutes"] = eid
            elif eid.startswith("binary_sensor.") and ("trocknen_aktiv" in obj or "drying_active" in obj):
                found["dry_active"] = eid
            elif eid.startswith("sensor.") and ("trocknung_restzeit" in obj or "drying_remaining" in obj):
                found["dry_remaining"] = eid
    return found


def read(states: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """
    Extract the printer data. None if no Anycubic ACE / spool data is in Home Assistant.
    """
    found = discover(states)
    if "ace" not in found and "inventory" not in found:
        return None
    by_id = {s["entity_id"]: s for s in states}
    result: dict[str, Any] = {"entities": found, "slots": [], "loaded_slot": None, "spools": [], "drying": None}
    if "ace" in found:
        attrs = by_id[found["ace"]].get("attributes") or {}
        for slot in attrs.get("spool_info") or []:
            if not isinstance(slot, dict):
                continue
            result["slots"].append({
                "slot": slot.get("slot"),
                "type": slot.get("material_type") or "",
                "color": (slot.get("color_hex") or "").lower(),
                "loaded": bool(slot.get("spool_loaded")),
            })
        box = attrs.get("box_info") or {}
        result["loaded_slot"] = box.get("loaded_slot")
        result["humidity"] = box.get("humidity")
        result["temperature"] = box.get("temperature")
    if "inventory" in found:
        for spool in (by_id[found["inventory"]].get("attributes") or {}).get("spools") or []:
            if isinstance(spool, dict) and spool.get("remaining_g") is not None:
                result["spools"].append({
                    "type": spool.get("material") or "",
                    "color": (spool.get("color_hex") or "").lower(),
                    "remaining_g": round(float(spool["remaining_g"])),
                    "remaining_percent": spool.get("remaining_percent"),
                })
    if "dry_start" in found:
        def state(key):
            return (by_id.get(found.get(key, "")) or {}).get("state")
        result["drying"] = {
            "active": state("dry_active") == "on",
            "remaining_min": state("dry_remaining"),
            "temp": state("dry_temp"),
            "minutes": state("dry_minutes"),
        }
    return result


def match(printer: Optional[dict[str, Any]], entries: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Assign cloud spools and ACE slots to library entries (same type and nearly the same colour).
    :return: {"remaining": {entry_id: [g, ...]}, "slots": [{..., "entry_id": id}]}
    """
    out: dict[str, Any] = {"remaining": {}, "slots": []}
    if not printer:
        return out

    def find(type_: str, color: str) -> Optional[int]:
        # Exact colour first, then similar colour
        candidates = [e for e in entries if same_type(e["data"]["type"], type_)]
        for tolerance in (0, 24):
            for e in candidates:
                if same_color(e["data"].get("color", ""), color, tolerance):
                    return e["id"]
        return None

    for spool in printer.get("spools", []):
        entry_id = find(spool["type"], spool["color"])
        if entry_id is not None and spool["remaining_g"] > 0:
            out["remaining"].setdefault(entry_id, []).append(spool["remaining_g"])
    for grams in out["remaining"].values():
        grams.sort()
    for slot in printer.get("slots", []):
        out["slots"].append(dict(slot, entry_id=find(slot["type"], slot["color"]) if slot["loaded"] else None))
    return out


def drying_suggestion(types: list[str]) -> dict[str, int]:
    """
    Suggested drying settings for the filaments in the ACE: the lowest recommended temperature wins,
    so no filament in the box gets too hot.
    """
    temps = [DRYING_TEMPS.get(t, 45) for t in types if t]
    return {"temp": min(temps) if temps else 45, "minutes": DEFAULT_DRYING_MINUTES}
