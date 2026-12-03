"""Helpers shared by the modules: files, log and the PowerShell semantics the payload depends on.

The PowerShell version compares keys and strings ignoring case and sorts with the current culture:
CIDict, like() and culture_sorted() reproduce that, so both versions build the same payload.
"""
import ctypes
import hashlib
import functools
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class CIDict(dict):
    """Ordered dict whose keys ignore case, like PowerShell hashtables and objects.

    The first spelling of a key is kept, as in PowerShell.
    """

    def __init__(self, *args, **kwargs):
        super().__init__()
        self._keys = {}
        for k, v in dict(*args, **kwargs).items():
            self[k] = v

    @staticmethod
    def _fold(key):
        return key.lower() if isinstance(key, str) else key

    def __setitem__(self, key, value):
        real = self._keys.get(self._fold(key), key)
        self._keys[self._fold(key)] = real
        super().__setitem__(real, value)

    def __getitem__(self, key):
        return super().__getitem__(self._keys.get(self._fold(key), key))

    def __delitem__(self, key):
        real = self._keys.pop(self._fold(key), key)
        super().__delitem__(real)

    def __contains__(self, key):
        return self._fold(key) in self._keys

    def get(self, key, default=None):
        return self[key] if key in self else default

    def pop(self, key, *default):
        if key in self:
            value = self[key]
            del self[key]
            return value
        if default:
            return default[0]
        raise KeyError(key)

    def setdefault(self, key, default=None):
        if key not in self:
            self[key] = default
        return self[key]

    def update(self, *args, **kwargs):
        for k, v in dict(*args, **kwargs).items():
            self[k] = v

    def copy(self):
        return CIDict(self)


def read_json(path):
    """JSON with case-insensitive keys, like ConvertFrom-Json. A BOM is accepted."""
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=CIDict)


def write_text(path, text):
    """UTF-8 without BOM and without newline translation, never half written."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def write_log(message, base=BASE):
    """Appends to logs\\annota-<yyyy-MM>.log, like Write-Log, and prints the line."""
    now = datetime.now()
    logs = Path(base) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    line = f"{now:%Y-%m-%d %H:%M:%S} [{os.getpid()}] {message}"
    for _ in range(5):
        try:
            with open(logs / f"annota-{now:%Y-%m}.log", "a", encoding="utf-8", newline="") as f:
                f.write(line + "\r\n")
            break
        except OSError:
            time.sleep(0.1)
    # Under pythonw.exe stdout is None or an invalid handle: the line is already in the file.
    try:
        if sys.stdout is not None:
            print(line, flush=True)
    except (OSError, ValueError):
        sys.stdout = None  # not even at exit, or the run would end with code 120


def as_list(value):
    """PowerShell @(...): a single value is a one-item list, nothing is an empty one."""
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def like(text, pattern):
    """PowerShell -like: * and ? wildcards, case ignored."""
    rx = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern)
    return re.fullmatch(rx, text or "", re.IGNORECASE | re.DOTALL) is not None


def contains_ci(items, value):
    """PowerShell -contains on strings: case ignored."""
    v = (value or "").lower()
    return any((i or "").lower() == v for i in items)


def dotnet_escape(text):
    """[regex]::Escape: unlike re.escape it leaves '-', ']' and '}' alone, which matters in git grep -E."""
    special = {"\\": "\\\\", "*": "\\*", "+": "\\+", "?": "\\?", "|": "\\|", "{": "\\{", "[": "\\[",
               "(": "\\(", ")": "\\)", "^": "\\^", "$": "\\$", ".": "\\.", "#": "\\#",
               " ": "\\ ", "\t": "\\t", "\n": "\\n", "\r": "\\r", "\f": "\\f"}
    return "".join(special.get(c, c) for c in text)


_NORM_IGNORECASE = 0x00000001


def _culture_compare(a, b):
    """Sort-Object order for strings: current user culture, case ignored (CompareStringEx)."""
    r = ctypes.windll.kernel32.CompareStringEx(None, _NORM_IGNORECASE, a, len(a), b, len(b), None, None, 0)
    if r == 0:
        raise ctypes.WinError()
    return r - 2


def culture_sorted(items, key=None, reverse=False):
    """Sorted like Sort-Object on strings."""
    k = functools.cmp_to_key(_culture_compare)
    return sorted(items, key=(lambda x: k(key(x))) if key else k, reverse=reverse)


# Characters .NET String.Trim() removes (char.IsWhiteSpace).
_DOTNET_SPACE = "\t\n\v\f\r \x85\xa0                　"


def dotnet_strip(text, end_only=False):
    """String.Trim() / TrimEnd() of .NET."""
    return (text or "").rstrip(_DOTNET_SPACE) if end_only else (text or "").strip(_DOTNET_SPACE)


def len16(text):
    """Length in UTF-16 code units, like .NET String.Length."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def cut16(text, start, end=None):
    """Substring by UTF-16 code units. A split surrogate pair becomes U+FFFD, as the UTF-8 writer of .NET does."""
    b = text.encode("utf-16-le", "surrogatepass")
    part = b[start * 2:] if end is None else b[start * 2:end * 2]
    return re.sub("[\ud800-\udfff]", "�", part.decode("utf-16-le", "surrogatepass"))


def limit_text(text, limit, keep_end=False):
    """Limit-Text: at most limit characters (UTF-16), marking the cut."""
    n = len16(text)
    if n <= limit:
        return text
    if keep_end:
        return "[...truncated...]\n" + cut16(text, n - limit)
    return cut16(text, 0, limit) + "\n[...truncated...]"


def md5_hex(text):
    """Get-Hash: MD5 of the UTF-8 text, uppercase hex."""
    return hashlib.md5(text.encode("utf-8", "surrogatepass")).hexdigest().upper()


def ps_string(value):
    """[string]$value: arrays joined by spaces, $null as empty."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (list, tuple)):
        return " ".join(ps_string(v) for v in value)
    return str(value)
