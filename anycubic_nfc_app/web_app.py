import json
import socket
from typing import Any, Optional

from flask import Flask, render_template, request
from flask_socketio import SocketIO
from smartcard.System import readers

from .nfc_manager import SpoolReader, NFCReader
from .nfc_manager.nfc_reader import RESULT_OK
from .paths import user_data_dir
from . import library, settings, ha_sync, printer, updates

# App settings
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 1 * 1024 * 1024  # Max upload size of 1MB
# "threading" instead of eventlet: works together with the desktop window and needs no monkey patching
socketio = SocketIO(app, async_mode="threading", max_http_buffer_size=10 * 1024 * 1024)


# Fix error handling
@socketio.on_error_default  # catches all unhandled errors
def default_error_handler(e):
    print("SocketIO error occurred:")
    import traceback
    traceback.print_exc()


filament_presets: dict[str, dict[str, Any]] = {
    "PLA": {
        "type": "PLA",
        "range_a": {
            "nozzle_min": 190,
            "nozzle_max": 230
        },
        "bed_min": 50,
        "bed_max": 60,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "PLA+": {
        "type": "PLA+",
        "range_a": {
            "nozzle_min": 190,
            "nozzle_max": 230
        },
        "bed_min": 50,
        "bed_max": 60,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "PLA High Speed": {
        "type": "PLA High Speed",
        "range_a": {
            "speed_min": 50,
            "speed_max": 150,
            "nozzle_min": 190,
            "nozzle_max": 210
        },
        "range_b": {
            "speed_min": 150,
            "speed_max": 300,
            "nozzle_min": 210,
            "nozzle_max": 230
        },
        "range_c": {
            "speed_min": 300,
            "speed_max": 600,
            "nozzle_min": 230,
            "nozzle_max": 260
        },
        "bed_min": 50,
        "bed_max": 60,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "PLA Matte": {
        "type": "PLA Matte",
        "range_a": {
            "nozzle_min": 210,
            "nozzle_max": 230
        },
        "bed_min": 50,
        "bed_max": 60,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "PLA Silk": {
        "type": "PLA Silk",
        "range_a": {
            "nozzle_min": 215,
            "nozzle_max": 230
        },
        "bed_min": 50,
        "bed_max": 60,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "PETG": {
        "type": "PETG",
        "range_a": {
            "nozzle_min": 220,
            "nozzle_max": 260
        },
        "bed_min": 70,
        "bed_max": 90,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "ASA": {
        "type": "ASA",
        "range_a": {
            "nozzle_min": 240,
            "nozzle_max": 280
        },
        "bed_min": 90,
        "bed_max": 110,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "ABS": {
        "type": "ABS",
        "range_a": {
            "nozzle_min": 240,
            "nozzle_max": 280
        },
        "bed_min": 80,
        "bed_max": 100,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "TPU": {
        "type": "TPU",
        "range_a": {
            "nozzle_min": 210,
            "nozzle_max": 250
        },
        "bed_min": 30,
        "bed_max": 60,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
    "PLA Luminous": {
        "type": "PLA Luminous",
        "range_a": {
            "nozzle_min": 190,
            "nozzle_max": 230
        },
        "bed_min": 35,
        "bed_max": 45,
        "diameter": 1.75,
        "length": 330,
        "weight": 1000
    },
}

# ---------------------------------------------------------------- custom presets

USER_PRESETS_FILE = user_data_dir() / "presets.json"
ALLOWED_WEIGHTS = (250, 500, 750, 1000, 2000, 3000)


def load_user_presets() -> dict[str, dict[str, Any]]:
    """
    Load the presets the user saved
    """
    try:
        data = json.loads(USER_PRESETS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_user_presets(presets: dict[str, dict[str, Any]]) -> None:
    """
    Save the user presets
    """
    tmp = USER_PRESETS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(presets, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(USER_PRESETS_FILE)


spool_reader: SpoolReader = SpoolReader()

def printer_payload() -> dict[str, Any]:
    """
    Printer data for the page: ACE slots with matched library entries, remaining weights, drying
    """
    data = ha.printer if "ha" in globals() else None
    if not data:
        return {"available": False}
    m = printer.match(data, library.list_all())
    loaded_types = [s["type"] for s in data.get("slots", []) if s.get("loaded")]
    return {
        "available": True,
        "slots": m["slots"],
        "loaded_slot": data.get("loaded_slot"),
        "humidity": data.get("humidity"),
        "drying": data.get("drying"),
        "can_dry": "dry_start" in data.get("entities", {}),
        "remaining": {str(k): v for k, v in m["remaining"].items()},
        "suggestion": printer.drying_suggestion(loaded_types),
    }


# Home Assistant sync (to-do lists + printer data; runs in the background, does nothing while switched off)
ha = ha_sync.HASync(
    on_status=lambda status: socketio.emit("ha_status", status),
    on_library_changed=lambda: socketio.emit("library", library.list_all()),
    on_printer=lambda data: socketio.emit("printer", printer_payload()),
)
ha.trigger()  # Sync once on start

# Update check (GitHub releases of the repository the app was built from)
latest_update: dict[str, Any] = {}


def _on_update(info: dict[str, Any]) -> None:
    latest_update.clear()
    latest_update.update(info)
    socketio.emit("update_available", info)


updates.start_checker(_on_update)


@app.route("/", methods=["GET"])
def root():
    """
    Root page
    """
    return render_template("root.html", filament_presets=filament_presets,
                           user_presets=load_user_presets(),
                           library=library.list_all(),
                           manufacturers=library.manufacturers(),
                           settings=settings.public(),
                           ha_status=ha.status,
                           printer=printer_payload(),
                           version=updates.current(),
                           update=latest_update or None,
                           filament_types=SpoolReader.get_available_filament_types())


@socketio.on("ping")
def handle_ping():
    """
    Handle a ping from the client
    """
    socketio.emit("nfc_state", {
        "reader_connected": spool_reader.get_connection_state()
    }, to=request.sid)


@socketio.on("save_preset")
def save_preset(payload: dict[str, Any]):
    """
    Save a custom preset
    """
    name = str(payload.get("name", "")).strip()[:40]
    data = payload.get("data")
    if not name or not isinstance(data, dict):
        return
    presets = load_user_presets()
    presets[name] = data
    save_user_presets(presets)
    socketio.emit("user_presets", presets, to=request.sid)


@socketio.on("delete_preset")
def delete_preset(payload: dict[str, Any]):
    """
    Delete a custom preset
    """
    presets = load_user_presets()
    presets.pop(str(payload.get("name", "")), None)
    save_user_presets(presets)
    socketio.emit("user_presets", presets, to=request.sid)


# ---------------------------------------------------------------- filament library

def _send_library(socket_id) -> None:
    socketio.emit("library", library.list_all(), to=socket_id)
    ha.trigger()


@socketio.on("library_stock")
def library_stock(payload: dict[str, Any]):
    """
    Change the number of spools in stock: {"id": ..., "delta": +1/-1} or {"id": ..., "value": n}
    """
    try:
        entry_id = int(payload.get("id"))
        if "value" in payload:
            library.change_stock(entry_id, value=int(payload["value"]))
        else:
            library.change_stock(entry_id, delta=max(-1, min(1, int(payload.get("delta", 0)))))
    except (TypeError, ValueError):
        pass
    _send_library(request.sid)


# ---------------------------------------------------------------- settings / Home Assistant

@socketio.on("settings_save")
def settings_save(payload: dict[str, Any]):
    settings.update(payload or {})
    socketio.emit("settings", settings.public(), to=request.sid)
    ha.trigger()


@socketio.on("ha_test")
def ha_test(payload: dict[str, Any]):
    """
    Test address, token and to-do list without saving. An empty token means: use the stored one.
    """
    socketio.start_background_task(_ha_test_async, dict(payload or {}), request.sid)


def _ha_test_async(payload: dict[str, Any], socket_id):
    url = str(payload.get("ha_url") or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = "http://" + url
    entity = str(payload.get("ha_entity") or "todo.filamente").strip().lower()
    if not entity.startswith("todo."):
        entity = "todo." + entity
    token = str(payload.get("ha_token") or "").strip() or settings.get_token() or ""
    if not url or not token:
        socketio.emit("ha_test_result", {"ok": False, "message": "Bitte Adresse und Token eintragen."}, to=socket_id)
        return
    try:
        name = ha_sync.test_connection(url, token, entity)
        socketio.emit("ha_test_result", {"ok": True, "message": f"Verbindung klappt, Liste „{name}“ gefunden."},
                      to=socket_id)
    except ha_sync.HAError as e:
        socketio.emit("ha_test_result", {"ok": False, "message": str(e)}, to=socket_id)


@socketio.on("ha_sync_now")
def ha_sync_now():
    ha.trigger()


# ---------------------------------------------------------------- ACE drying

@socketio.on("dry_start")
def dry_start(payload: dict[str, Any]):
    socketio.start_background_task(_dry_async, "start", dict(payload or {}), request.sid)


@socketio.on("dry_stop")
def dry_stop():
    socketio.start_background_task(_dry_async, "stop", {}, request.sid)


def _dry_async(action: str, payload: dict[str, Any], socket_id):
    try:
        if action == "start":
            temp = max(35, min(70, int(payload.get("temp", 45))))
            minutes = max(30, min(720, int(payload.get("minutes", 360))))
            ha_sync.start_drying(temp, minutes)
            # Remember for the filaments that are in the ACE right now
            ids = [s["entry_id"] for s in printer_payload().get("slots", []) if s.get("entry_id")]
            library.mark_dried(ids)
            message = f"Trocknung gestartet: {temp} °C für {minutes // 60} h {minutes % 60:02d} min."
        else:
            ha_sync.stop_drying()
            message = "Trocknung gestoppt."
        socketio.emit("dry_result", {"ok": True, "message": message}, to=socket_id)
        socketio.emit("library", library.list_all(), to=socket_id)
    except (ha_sync.HAError, ValueError, TypeError) as e:
        socketio.emit("dry_result", {"ok": False, "message": str(e)}, to=socket_id)
    ha.trigger()


# ---------------------------------------------------------------- backup

@socketio.on("backup_export")
def backup_export():
    cfg = settings.get_all()
    data = {
        "format": "anycubic-nfc-backup",
        "format_version": 1,
        "created": __import__("time").time(),
        "app_version": updates.current()["version"],
        "library": library.export_rows(),
        "presets": load_user_presets(),
        "settings": {k: v for k, v in cfg.items() if not k.startswith("ha_token")},
    }
    socketio.emit("backup", {"filename": f"anycubic-nfc-sicherung-{__import__('time').strftime('%Y-%m-%d')}.json",
                             "data": json.dumps(data, indent=1, ensure_ascii=False)}, to=request.sid)


@socketio.on("backup_import")
def backup_import(payload: dict[str, Any]):
    try:
        data = json.loads((payload or {}).get("data", ""))
        if not isinstance(data, dict) or data.get("format") != "anycubic-nfc-backup":
            raise ValueError("Die Datei ist keine Sicherung dieser App.")
        count = library.import_rows(data.get("library") or [])
        if isinstance(data.get("presets"), dict):
            save_user_presets(data["presets"])
        if isinstance(data.get("settings"), dict):
            settings.update(data["settings"])
        socketio.emit("backup_imported", {"ok": True, "message": f"{count} Filamente wiederhergestellt."},
                      to=request.sid)
        ha.trigger()
    except (ValueError, json.JSONDecodeError) as e:
        socketio.emit("backup_imported", {"ok": False, "message": str(e)}, to=request.sid)
    except Exception as e:
        print(f"[Error] Import: {e}")
        socketio.emit("backup_imported", {"ok": False, "message": "Wiederherstellen fehlgeschlagen."},
                      to=request.sid)


@socketio.on("library_update")
def library_update(payload: dict[str, Any]):
    """
    Rename an entry or change its note
    """
    try:
        extra = {k: payload[k] for k in ("location", "shop_url", "price", "min_stock", "dried_at") if k in payload}
        library.update(int(payload.get("id")), payload.get("name"), payload.get("note"), payload.get("manufacturer"),
                       **extra)
    except (TypeError, ValueError):
        pass
    _send_library(request.sid)


@socketio.on("library_delete")
def library_delete(payload: dict[str, Any]):
    """
    Delete an entry
    """
    try:
        library.delete(int(payload.get("id")))
    except (TypeError, ValueError):
        pass
    _send_library(request.sid)


@socketio.on("cancel_nfc")
def cancel_nfc():
    """
    Cancel the current nfc action
    """
    spool_reader.cancel_wait_for_tag()
    socketio.emit("canceled", to=request.sid)


@socketio.on("read_tag")
def read_tag():
    """
    Read from a tag
    """
    socketio.start_background_task(_read_tag_async, request.sid)


def _read_tag_async(socket_id):
    """
    Read from a tag (async)
    :param socket_id: Id of the socket to respond to
    """
    code, spool_data = spool_reader.read_spool()
    result: dict[str, Any] = {
        "success": code == RESULT_OK,
        "result": code
    }
    if spool_data:
        result["data"] = spool_data
        # What is on the tag ("AC" for Anycubic tags and for tags written without manufacturer)
        tag_manufacturer = spool_data.get("manufacturer", "")
        spool_data["manufacturer_on_tag"] = tag_manufacturer.upper() != library.ANYCUBIC_CODE
        try:
            entry_id = library.record(spool_data, spool_data.get("uid"), "scanned")
            result["library_id"] = entry_id
            entry = library.get(entry_id)
            # The library knows the manufacturer even if it isn't on the tag
            spool_data["manufacturer"] = entry["manufacturer"] if entry else \
                library.tag_manufacturer_to_name(tag_manufacturer)
        except Exception as e:
            print(f"[Error] Library: {e}")
            spool_data["manufacturer"] = library.tag_manufacturer_to_name(tag_manufacturer)
    socketio.emit("read_done", result, to=socket_id)
    if spool_data:
        _send_library(socket_id)


def _prepare_tag_data(tag_data: dict[str, Any]) -> dict[str, Any]:
    """
    Fill in the fixed spool values. Weight can be chosen, the length is scaled accordingly
    (330 m for 1 kg of 1.75 mm filament).
    """
    try:
        weight = int(tag_data.get("weight", 1000))
    except (TypeError, ValueError):
        weight = 1000
    if weight not in ALLOWED_WEIGHTS:
        weight = 1000
    tag_data["weight"] = weight
    # Manufacturer: always kept in the library; on the tag only if wanted, otherwise "AC" like original tags
    manufacturer = library.clean_manufacturer(tag_data.get("manufacturer"))
    on_tag = bool(tag_data.pop("manufacturer_on_tag", False))
    tag_data["library_manufacturer"] = manufacturer
    tag_data["manufacturer"] = manufacturer if (on_tag and manufacturer and manufacturer.lower() != "anycubic") \
        else library.ANYCUBIC_CODE
    tag_data["diameter"] = 1.75
    tag_data["length"] = round(330 * weight / 1000)
    return tag_data


@socketio.on("write_tag")
def write_tag(payload: dict[str, Any]):
    """
    Write to a tag
    :param payload: {"data": tag data, "exclude_uid": optional uid to skip (batch mode)}
    """
    # Backwards compatible: payload may be the tag data itself
    tag_data = payload.get("data", payload)
    exclude_uid: Optional[str] = payload.get("exclude_uid") if "data" in payload else None
    socketio.start_background_task(_write_tag_async, _prepare_tag_data(tag_data), exclude_uid, request.sid)


def _write_tag_async(tag_data: dict[str, Any], exclude_uid: Optional[str], socket_id):
    """
    Write to a tag (async)
    :param tag_data: Date to write to the tag
    :param exclude_uid: Skip this tag
    :param socket_id: Id of the socket to respond to
    """
    try:
        code, uid = spool_reader.write_spool(spool_specs=tag_data, exclude_uid=exclude_uid)
    except Exception as e:
        print(f"[Error] {e}")
        code, uid = "write_failed", None
    library_id = None
    if code == RESULT_OK:
        try:
            library_id = library.record(tag_data, uid, "written", manufacturer=tag_data.get("library_manufacturer", ""),
                                        tags_per_spool=settings.get("tags_per_spool"))
        except Exception as e:
            print(f"[Error] Library: {e}")
    socketio.emit("write_done", {
        "success": code == RESULT_OK,
        "result": code,
        "uid": uid,
        "library_id": library_id
    }, to=socket_id)
    if code == RESULT_OK:
        _send_library(socket_id)


@socketio.on("create_dump")
def create_dump():
    """
    Create a dump of a tag
    """
    socketio.start_background_task(_create_dump_async, request.sid)


def _create_dump_async(socket_id):
    """
    Read from a tag (async)
    :param socket_id: Id of the socket to respond to
    """
    code, uid, dump_data = spool_reader.read_spool_raw()
    result: dict[str, Any] = {
        "success": code == RESULT_OK,
        "result": code
    }
    if dump_data:
        result["filename"] = f"spool_dump_{uid}.txt"
        result["data"] = dump_data
    socketio.emit("dump_done", result, to=socket_id)


# ---------------------------------------------------------------- startup helpers

def get_connected_readers() -> list[str]:
    """
    Get the connected readers
    :return: List of connected readers
    """
    try:
        return [r.name.lower() for r in readers()]
    except Exception:
        return []


def set_preferred_reader(reader_filter: str) -> None:
    """
    Set the preferred reader
    :param reader_filter: String that the reader needs to contain
    """
    if reader_filter:
        NFCReader.preferred_reader = reader_filter


def find_free_port(preferred: int = 8080, host: str = "127.0.0.1") -> int:
    """
    Use the preferred port if it is free, else any free port
    """
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port found")


def run_server(port: int, host: str = "127.0.0.1") -> None:
    """
    Run the web server (blocking). Only reachable from this computer by default.
    """
    socketio.run(app, port=port, host=host, allow_unsafe_werkzeug=True, use_reloader=False, log_output=False)


def start_web_app(port: int = 8080):
    """
    Init point of the browser version (kept for compatibility, see desktop.py for the app window)
    :param port: The preferred server port
    """
    from .desktop import main
    main(["--browser", "--port", str(port)])
