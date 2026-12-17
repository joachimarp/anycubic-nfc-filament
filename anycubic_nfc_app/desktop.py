"""
Start the Anycubic NFC App as a desktop application.

Default: the interface opens in its own window (pywebview). Closing the window ends the app.
With --browser the old behaviour is used: server + interface in the normal web browser.
"""
import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from typing import Optional

from .paths import user_data_dir

APP_TITLE = "Anycubic NFC"
INSTANCE_LOCK_PORT = 48219  # Held while the app runs, prevents two servers fighting over the reader


def _setup_logging() -> None:
    """
    In the windowed .exe there is no console, so write output into a log file instead
    """
    if sys.stdout is None or sys.stderr is None:
        log = open(user_data_dir() / "log.txt", "w", encoding="utf-8", buffering=1)
        sys.stdout = log
        sys.stderr = log


def _wait_for_server(port: int, timeout: float = 20) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def _acquire_instance_lock() -> Optional[socket.socket]:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", INSTANCE_LOCK_PORT))
        s.listen(1)
        return s
    except OSError:
        s.close()
        return None


def _port_file():
    return user_data_dir() / "port.txt"


def _open_window(url: str) -> bool:
    """
    Open the interface in an app window. Returns False if no window could be created.
    """
    try:
        import webview
    except Exception as e:
        print(f"[Info] App window not available ({e}), using the web browser instead")
        return False
    try:
        try:
            webview.settings["ALLOW_DOWNLOADS"] = True  # For spool dumps
            webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        except Exception:
            pass
        webview.create_window(APP_TITLE, url, width=1150, height=900, min_size=(700, 600))
        webview.start()
        return True
    except Exception as e:
        print(f"[Info] App window failed ({e}), using the web browser instead")
        return False


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Anycubic NFC App")
    parser.add_argument("--browser", action="store_true",
                        help="Open the interface in the web browser instead of an app window")
    parser.add_argument("--port", type=int, default=8080, help="Preferred server port (default 8080)")
    parser.add_argument("--lan", action="store_true",
                        help="Make the server reachable from other devices in the network")
    parser.add_argument("--print_readers", action="store_true",
                        help="Add this flag to print connected readers on startup")
    parser.add_argument("--preferred_reader", type=str, default=None,
                        help="Default reader to select (the reader name must contain that)")
    args = parser.parse_args(argv)

    _setup_logging()

    # Already running? Then just open another window for the running server.
    lock = _acquire_instance_lock()
    if lock is None:
        try:
            port = int(_port_file().read_text().strip())
            url = f"http://127.0.0.1:{port}/"
            if args.browser or not _open_window(url):
                webbrowser.open(url)
        except Exception:
            pass
        return

    from .web_app import find_free_port, get_connected_readers, run_server, set_preferred_reader

    if args.print_readers:
        print(f"Connected readers: {get_connected_readers()}\n")
    if args.preferred_reader:
        print(f"Set '{args.preferred_reader}' as preferred reader (the reader name must contain that)\n")
        set_preferred_reader(args.preferred_reader)

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    port = find_free_port(args.port, host)
    _port_file().write_text(str(port))
    url = f"http://127.0.0.1:{port}/"

    server = threading.Thread(target=run_server, args=(port, host), daemon=True, name="web-server")
    server.start()
    if not _wait_for_server(port):
        print("[Error] Server did not start")

    print(f"Anycubic NFC App started. Access it under {url}")

    if not args.browser and _open_window(url):
        # Window closed -> exit app
        os._exit(0)

    # Browser mode (or no window possible)
    webbrowser.open(url)
    print("Press Ctrl+C or just close this window to exit")
    try:
        while server.is_alive():
            server.join(1)
    except KeyboardInterrupt:
        pass
    os._exit(0)


if __name__ == "__main__":
    main()
