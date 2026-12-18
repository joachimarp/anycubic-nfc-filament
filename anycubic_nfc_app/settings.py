"""
App settings (settings.json in the user data folder). The Home Assistant token is kept in the
Windows credential store (via keyring) and only falls back to the settings file if that is not available.
"""
import json
import threading
from typing import Any, Optional

from .paths import user_data_dir

SETTINGS_FILE = user_data_dir() / "settings.json"
KEYRING_SERVICE = "AnycubicNFC"
KEYRING_USER = "home-assistant-token"

DEFAULTS: dict[str, Any] = {
    "tags_per_spool": 2,
    "ha_enabled": False,
    "ha_url": "http://homeassistant.local:8123",
    "ha_entity": "todo.filamente",
    "ha_buy_entity": "todo.filament_kaufen",
    "label_size": "40x30",
}

_lock = threading.Lock()


def _read() -> dict[str, Any]:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write(data: dict[str, Any]) -> None:
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(SETTINGS_FILE)


def get_all() -> dict[str, Any]:
    with _lock:
        data = dict(DEFAULTS)
        stored = _read()
        data.update({k: v for k, v in stored.items() if k in DEFAULTS})
    return data


def get(key: str) -> Any:
    return get_all()[key]


def public() -> dict[str, Any]:
    """
    Settings for the browser (never the token itself)
    """
    data = get_all()
    data["ha_has_token"] = bool(get_token())
    return data


def update(values: dict[str, Any]) -> None:
    clean: dict[str, Any] = {}
    if "tags_per_spool" in values:
        clean["tags_per_spool"] = 1 if str(values["tags_per_spool"]) == "1" else 2
    if "ha_enabled" in values:
        clean["ha_enabled"] = bool(values["ha_enabled"])
    if "ha_url" in values:
        url = str(values["ha_url"] or "").strip().rstrip("/")
        if url and not url.startswith(("http://", "https://")):
            url = "http://" + url
        clean["ha_url"] = url[:200]
    if "ha_entity" in values:
        entity = str(values["ha_entity"] or "").strip().lower()
        if entity and not entity.startswith("todo."):
            entity = "todo." + entity
        clean["ha_entity"] = entity[:100] or DEFAULTS["ha_entity"]
    if "ha_buy_entity" in values:
        entity = str(values["ha_buy_entity"] or "").strip().lower()
        if entity and not entity.startswith("todo."):
            entity = "todo." + entity
        clean["ha_buy_entity"] = entity[:100]  # Empty = no shopping list
    if "label_size" in values:
        m = __import__("re").fullmatch(r"(\d{2,3})x(\d{2,3})", str(values["label_size"]).strip())
        if m and all(15 <= int(v) <= 150 for v in m.groups()):
            clean["label_size"] = f"{int(m.group(1))}x{int(m.group(2))}"
    with _lock:
        data = _read()
        data.update(clean)
        _write(data)
    token = values.get("ha_token")
    if token:  # Empty = keep the stored token
        set_token(str(token).strip())


# ---------------------------------------------------------------- token

def get_token() -> Optional[str]:
    try:
        import keyring
        token = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if token:
            return token
    except Exception:
        pass
    with _lock:
        return _read().get("ha_token_fallback") or None


def set_token(token: str) -> None:
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, token)
        with _lock:
            data = _read()
            if data.pop("ha_token_fallback", None) is not None:
                _write(data)
        return
    except Exception as e:
        print(f"[Info] Credential store not available ({e}), token is kept in the settings file")
    with _lock:
        data = _read()
        data["ha_token_fallback"] = token
        _write(data)
