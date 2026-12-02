"""The text handed to the annota skill, and the JSON it carries, written exactly as Windows PowerShell 5.1 did.

ConvertTo-Json of PowerShell 5.1 has its own escaping and indentation: the HEADER, the COMMITS lines and the
context hashes kept in the state all depend on it, so to_json reproduces it byte for byte.
"""
import json

from .util import len16

NL = "\r\n"
# JavaScriptSerializer escapes these besides the usual ones.
_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t",
            "<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "'": "\\u0027",
            "\x85": "\\u0085", " ": "\\u2028", " ": "\\u2029"}


def _string(s):
    out = []
    for c in s:
        e = _ESCAPES.get(c)
        if e is None and c < " ":
            e = "\\u%04x" % ord(c)
        out.append(e or c)
    return '"' + "".join(out) + '"'


def _scalar(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return json.dumps(v)
    return _string(str(v))


def to_json(value, compress=False):
    """ConvertTo-Json of Windows PowerShell 5.1, pretty (CRLF, column-aligned) or -Compress."""
    if compress:
        return _compact(value)
    return _pretty(value, 0)


def _compact(v):
    if isinstance(v, dict):
        return "{" + ",".join(_string(str(k)) + ":" + _compact(x) for k, x in v.items()) + "}"
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(_compact(x) for x in v) + "]"
    return _scalar(v)


def _pretty(v, col):
    """v starting at column col: nested lines are indented 4 past the column of their bracket."""
    pad = " " * col
    inner = " " * (col + 4)
    if isinstance(v, dict):
        if not v:
            return "{" + NL + NL + pad + "}"
        parts = []
        for k, x in v.items():
            key = _string(str(k)) + ":  "
            parts.append(inner + key + _pretty(x, col + 4 + len16(key)))
        return "{" + NL + ("," + NL).join(parts) + NL + pad + "}"
    if isinstance(v, (list, tuple)):
        if not v:
            return "[" + NL + NL + pad + "]"
        return "[" + NL + ("," + NL).join(inner + _pretty(x, col + 4) for x in v) + NL + pad + "]"
    return _scalar(v)
