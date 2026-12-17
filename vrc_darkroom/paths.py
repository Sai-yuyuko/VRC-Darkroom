"""Windows Known Folder and VRChat photo directory auto-detection."""

from __future__ import annotations

import ctypes
import json
import os
import uuid
from pathlib import Path
from typing import Optional

FOLDERID_Pictures = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"
FOLDERID_LocalAppDataLow = "{A520A1A4-1780-4FF6-BD18-167343C5AF16}"


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_uuid(cls, value: str) -> "_GUID":
        u = uuid.UUID(value)
        return cls(
            u.time_low,
            u.time_mid,
            u.time_hi_version,
            (ctypes.c_ubyte * 8)(*u.bytes[8:]),
        )


def get_known_folder_path(folder_id: str) -> Optional[Path]:
    """Resolve a Windows Known Folder GUID via SHGetKnownFolderPath.

    Properly handles OneDrive-redirected Pictures and non-standard user profiles.
    Returns None on non-Windows platforms or if the API call fails.
    """
    if os.name != "nt":
        return None

    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32

        guid = _GUID.from_uuid(folder_id)
        path_ptr = ctypes.c_wchar_p()

        shell32.SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(_GUID),
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long

        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole32.CoTaskMemFree.restype = None

        hr = shell32.SHGetKnownFolderPath(
            ctypes.byref(guid),
            0,
            None,
            ctypes.byref(path_ptr),
        )
        if hr == 0 and path_ptr.value:
            resolved = Path(path_ptr.value)
            ole32.CoTaskMemFree(path_ptr)
            return resolved
        if path_ptr:
            ole32.CoTaskMemFree(path_ptr)
    except Exception:
        return None
    return None


def get_pictures_dir() -> Path:
    """Return the user's real Pictures directory (OneDrive-aware on Windows)."""
    known = get_known_folder_path(FOLDERID_Pictures)
    if known is not None:
        return known
    return Path.home() / "Pictures"


def get_vrchat_config_path() -> Path:
    """Return the path to VRChat's local config.json."""
    local_low = get_known_folder_path(FOLDERID_LocalAppDataLow)
    if local_low is None:
        local_low = Path.home() / "AppData" / "LocalLow"
    return local_low / "VRChat" / "VRChat" / "config.json"


def detect_vrchat_photo_dir() -> Path:
    """Auto-detect the VRChat photo folder.

    Checks VRChat's config.json ``picture_output_folder`` first, then falls back
    to ``<KnownPictures>/VRChat``.
    """
    cfg_path = get_vrchat_config_path()
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            custom_dir = data.get("picture_output_folder")
            if isinstance(custom_dir, str) and custom_dir.strip():
                return Path(custom_dir.strip()).expanduser()
        except Exception:
            pass
    return get_pictures_dir() / "VRChat"


def default_output_dir(watch_dir: Optional[Path] = None) -> Path:
    """Return the default output directory next to the watch folder or Pictures."""
    if watch_dir is not None:
        return watch_dir.parent / "VRChat_Optimized"
    return get_pictures_dir() / "VRChat_Optimized"


def get_app_config_path() -> Path:
    """Return the path to VRC-Darkroom's own configuration JSON file."""
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home()
    return base / "VRC-Darkroom" / "config.json"
