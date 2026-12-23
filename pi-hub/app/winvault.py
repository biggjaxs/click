"""Plugin keys and sign-ins on Windows: kept in Windows' own Credential Manager (what the Keychain is on a Mac), locked to
your Windows account. Never in files, settings, logs or chat."""
from __future__ import annotations

import ctypes

LIMIT = 2400  # Windows takes 2,560 bytes per entry; longer sign-ins are stored in numbered pieces
MAX_PIECES = 40


def split(value: str) -> list[bytes]:
    raw = value.encode("utf-8")
    parts = [raw[i:i + LIMIT] for i in range(0, len(raw), LIMIT)] or [b""]
    if len(parts) > MAX_PIECES:
        raise RuntimeError("that's too long to keep in Credential Manager")
    parts[0] = b"%d:" % len(parts) + parts[0]
    return parts


def join(read) -> str:
    """read(i) gives piece i, or None. A missing piece means the whole thing is unusable: treated as not there."""
    first = read(0)
    if first is None:
        return ""
    n, sep, rest = first.partition(b":")
    if not sep or not n.isdigit():
        return ""
    parts = [rest] + [read(i) for i in range(1, int(n))]
    return "" if any(p is None for p in parts) else b"".join(parts).decode("utf-8", "replace")


class _Cred(ctypes.Structure):
    _fields_ = [("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32), ("TargetName", ctypes.c_wchar_p),
                ("Comment", ctypes.c_wchar_p), ("Written", ctypes.c_uint32 * 2), ("Size", ctypes.c_uint32),
                ("Blob", ctypes.c_void_p), ("Persist", ctypes.c_uint32), ("AttrCount", ctypes.c_uint32),
                ("Attrs", ctypes.c_void_p), ("Alias", ctypes.c_wchar_p), ("User", ctypes.c_wchar_p)]


def _api():
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.CredWriteW.argtypes = [ctypes.POINTER(_Cred), ctypes.c_uint32]
    a.CredReadW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.POINTER(_Cred))]
    a.CredDeleteW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
    a.CredFree.argtypes = [ctypes.c_void_p]
    return a


def _name(name: str, i: int) -> str:
    return f"Roxxe {name}" + (f" #{i + 1}" if i else "")


def _read(name: str, i: int) -> bytes | None:
    a, p = _api(), ctypes.POINTER(_Cred)()
    if not a.CredReadW(_name(name, i), 1, 0, ctypes.byref(p)):
        return None
    try:
        return ctypes.string_at(p.contents.Blob, p.contents.Size) if p.contents.Size else b""
    finally:
        a.CredFree(p)


def get(name: str) -> str:
    return join(lambda i: _read(name, i))


def put(name: str, value: str) -> None:
    delete(name)
    a = _api()
    for i, part in enumerate(split(value)):
        buf = ctypes.create_string_buffer(part, len(part))
        c = _Cred(Type=1, TargetName=_name(name, i), Size=len(part), Blob=ctypes.cast(buf, ctypes.c_void_p), Persist=2,
                  User="roxxe")  # a generic entry, kept on this computer
        if not a.CredWriteW(ctypes.byref(c), 0):
            err = ctypes.get_last_error()
            delete(name)
            raise RuntimeError(f"Credential Manager didn't save it (error {err})")


def delete(name: str) -> None:
    a, i = _api(), 0
    while a.CredDeleteW(_name(name, i), 1, 0) and i < MAX_PIECES:
        i += 1


# ---- Linux: the desktop's own password keyring (Secret Service: GNOME Keyring, KWallet) ---------------------------------------
class keyring:  # noqa: N801 - used like a module
    @staticmethod
    def _box():
        try:
            import secretstorage

            box = secretstorage.get_default_collection(secretstorage.dbus_init())
            if box.is_locked() and box.unlock():
                raise RuntimeError("The password keyring stayed locked, so Roxxe can't keep that sign-in.")
            return box
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("This Linux has no password keyring running (GNOME Keyring or KWallet), so Roxxe won't keep that "
                               "sign-in: it never saves one in a plain file.") from exc

    @staticmethod
    def _what(name: str) -> dict:
        return {"application": "roxxe", "name": name}

    @classmethod
    def get(cls, name: str) -> str:
        try:
            item = next(iter(cls._box().search_items(cls._what(name))), None)
            return item.get_secret().decode("utf-8", "replace") if item else ""
        except Exception:  # noqa: BLE001
            return ""

    @classmethod
    def put(cls, name: str, value: str) -> None:
        cls._box().create_item(f"Roxxe {name}", cls._what(name), value.encode("utf-8"), replace=True)

    @classmethod
    def delete(cls, name: str) -> None:
        try:
            for item in cls._box().search_items(cls._what(name)):
                item.delete()
        except RuntimeError:
            pass
