import os
import sys
from pathlib import Path


def user_data_dir() -> Path:
    """
    Folder for user data (custom presets, log file)
    Windows: %LOCALAPPDATA%\\AnycubicNFC, other systems: ~/.anycubic_nfc
    """
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        path = Path(os.environ["LOCALAPPDATA"]) / "AnycubicNFC"
    else:
        path = Path.home() / ".anycubic_nfc"
    path.mkdir(parents=True, exist_ok=True)
    return path
