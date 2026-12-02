"""Reads the APP_CONFIGURATION table as the Liquibase repository builds it, environment by environment:
its changesets are replayed in memory, in include order. Read only: fetch, ls-tree and cat-file.
Unsupported SQL is skipped and counted, never guessed.

Port of Annota.AppConfig.ps1. PowerShell compares strings ignoring case: so do the checks here.
"""
import json
import os
import re
from pathlib import Path

from . import gitio
from .fluxcd import _fetch_if_old
from .util import CIDict, as_list, like, read_json, write_log, write_text

I = re.IGNORECASE
SQL_TOKEN = re.compile(r"N?'(?:[^']|'')*'|\[[^\]]*\]|[A-Za-z_][\w.\-]*|-?\d+(?:\.\d+)?|<>|!=|[(),=;*<>]")
_STATEMENT = re.compile(r"^(?:INSERT|UPDATE|DELETE)$", I)
_TABLE = re.compile(r"APP_CONFIGURATION\]?$", I)
STAGE_ENV = {"dev": "dev", "preprod": "preprod", "release": "prod"}


def _eq(a, b):
    """PowerShell -eq / -ieq on strings: case ignored; a missing token is never equal."""
    return a is not None and a.lower() == b.lower()


def sql_value(t):
    m = re.match(r"^N?'(.*)'$", t, I)
    if m:
        return m.group(1).replace("''", "'")
    if t.lower() == "null":
        return None
    return t


def is_literal(t):
    t = t or ""
    return bool(re.match(r"^N?'", t, I) or re.match(r"^-?\d", t) or t.lower() == "null")


def sql_name(t):
    return t.strip("[]").lower()


def read_where(tok, i):
    """Parses "a = 'x' AND b = 'y'" from i; returns (conditions, end) or None if unsupported."""
    conds = {}
    n = len(tok)
    while i < n and tok[i] != ";" and not re.match(r"^(?:INSERT|UPDATE|DELETE|GO)$", tok[i], I):
        if _eq(tok[i], "AND"):
            i += 1
            continue
        if i + 2 >= n or tok[i + 1] != "=" or not is_literal(tok[i + 2]):
            return None
        conds[sql_name(tok[i])] = sql_value(tok[i + 2])
        i += 3
    return conds, i


def row_matches(row, conds):
    return all(str(row.get(c) or "").lower() == str(v or "").lower() for c, v in conds.items())


def skip_statement(tok, i):
    i += 1
    while i < len(tok) and tok[i] != ";" and not _STATEMENT.match(tok[i]):
        i += 1
    return i


def apply_sql(sql, rows, stats):
    """Applies the APP_CONFIGURATION statements of one SQL block to rows (a list of dicts)."""
    sql = re.sub(r"--[^\r\n]*$", "", sql, flags=re.M)
    # The table may carry the database name: [sqldb-datacommon-dev] DATA_COMMON.APP_CONFIGURATION.
    sql = re.sub(r"\[[^\]]*\]\s*\.?\s*(?=DATA_COMMON\.APP_CONFIGURATION)", "", sql, flags=I)
    tok = SQL_TOKEN.findall(sql)
    n = len(tok)

    def at(k):
        return tok[k] if 0 <= k < n else None

    i = 0
    while i < n:
        w = tok[i].upper()
        if w == "INSERT" and _eq(at(i + 1), "INTO") and _TABLE.search(at(i + 2) or ""):
            i += 3
            cols = []
            if at(i) == "(":
                i += 1
                while i < n and tok[i] != ")":
                    if tok[i] != ",":
                        cols.append(sql_name(tok[i]))
                    i += 1
                i += 1
            if not _eq(at(i), "VALUES") or not cols:
                stats["skipped"] += 1
                i = skip_statement(tok, i)
                continue
            i += 1
            while at(i) == "(":
                i += 1
                vals, ok = [], True
                while i < n and tok[i] != ")":
                    if tok[i] != ",":
                        if is_literal(tok[i]):
                            vals.append(sql_value(tok[i]))
                        else:
                            ok = False
                    i += 1
                i += 1
                if ok and len(vals) == len(cols):
                    rows.append(dict(zip(cols, vals)))
                    stats["applied"] += 1
                else:
                    stats["skipped"] += 1
                if at(i) == ",":
                    i += 1
        elif w == "UPDATE" and _TABLE.search(at(i + 1) or "") and _eq(at(i + 2), "SET"):
            start = i
            i += 3
            sets, ok = {}, True
            while i < n and not _eq(tok[i], "WHERE") and tok[i] != ";" and not _STATEMENT.match(tok[i]):
                if tok[i] == ",":
                    i += 1
                    continue
                if at(i + 1) != "=" or not is_literal(at(i + 2)):
                    ok = False
                    break
                sets[sql_name(tok[i])] = sql_value(tok[i + 2])
                i += 3
            where = ({}, i)
            if ok and _eq(at(i), "WHERE"):
                where = read_where(tok, i + 1)
            if not ok or where is None or not sets:
                stats["skipped"] += 1
                i = skip_statement(tok, start)
                continue
            for row in rows:
                if row_matches(row, where[0]):
                    row.update(sets)
            stats["applied"] += 1
            i = where[1]
        elif w == "DELETE" and _eq(at(i + 1), "FROM") and _TABLE.search(at(i + 2) or ""):
            start = i
            i += 3
            where = read_where(tok, i + 1) if _eq(at(i), "WHERE") else None
            # A DELETE without WHERE would empty the table: treat it as unsupported.
            if where is None or not where[0]:
                stats["skipped"] += 1
                i = skip_statement(tok, start)
                continue
            rows[:] = [r for r in rows if not row_matches(r, where[0])]
            stats["applied"] += 1
            i = where[1]
        elif _STATEMENT.match(w) and re.search("APP_CONFIGURATION", " ".join(tok[i + 1:i + 4]), I):
            stats["skipped"] += 1
            i = skip_statement(tok, i)
        else:
            i += 1


def context_applies(attrs, env):
    """Liquibase context and ignore, simple forms only: "dev", "dev, preprod", "!prod"."""
    env = env or ""
    if re.search(r'\bignore\s*=\s*"true"', attrs, I):
        return False
    m = re.search(r'\bcontext\s*=\s*"([^"]*)"', attrs, I)
    if not m:
        return True
    ctx = m.group(1).strip()
    if not ctx:
        return True
    for c in re.split(r"\s*(?:,|\bor\b)\s*", ctx, flags=I):
        neg = re.match(r"^!(\S+)$", c)
        if neg:
            if neg.group(1).lower() != env.lower():
                return True
        elif c.lower() == env.lower():
            return True
    return False


def _unescape(sql):
    sql = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", sql, flags=re.S | I)
    return sql.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'").replace("&amp;", "&")


def rows_for(env, blobs, stats):
    """Rows of APP_CONFIGURATION for one environment, after replaying its changelogs."""
    rows = []
    base = "src/main/resources"
    visited = set()
    master = f"{base}/database/changelog/changelog-master.xml"
    if master not in blobs:
        raise RuntimeError(f"integration common data: {master} not found")

    # Depth first, in include order: changesets run in the order Liquibase would run them.
    def add(file):
        if file in visited:
            return
        visited.add(file)
        if file not in blobs:
            return
        xml = re.sub(r"<!--.*?-->", "", blobs[file], flags=re.S)
        for m in re.finditer(r"<include\b([^>]*)/?>|<changeSet\b([^>]*)>(.*?)</changeSet>", xml, re.S):
            if m.group(1) is not None:
                a = m.group(1)
                f = re.search(r'\bfile\s*=\s*"([^"]+)"', a, I)
                if not f or not context_applies(a, env):
                    continue
                inc = f.group(1).lstrip("/")
                if re.search(r'\brelativeToChangelogFile\s*=\s*"true"', a, I):
                    path = (file.rsplit("/", 1)[0] if "/" in file else "") + "/" + inc
                else:
                    path = f"{base}/{inc}"
                add(path)
            elif context_applies(m.group(2), env):
                for s in re.finditer(r"<sql\b[^>]*>(.*?)</sql>", m.group(3), re.S):
                    apply_sql(_unescape(s.group(1)), rows, stats)

    add(master)
    return rows


def _empty(cfg):
    return CIDict((s, CIDict()) for s in (cfg.get("sharedBranches") or {}))


def read(cfg, module, base):
    """For one module: stage -> {key: value}; values of several consumers joined as "consumer: value".

    Cached in state\\appconfig.json by commit, so the SQL is replayed only when the repository changes.
    None when not configured or unreadable.
    """
    path = cfg.get("appConfigPath")
    if not path or not os.path.exists(os.path.join(path, ".git")):
        return None
    ref = cfg.get("appConfigRef") or "origin/main"
    _fetch_if_old(path, "integration common data", module, base)
    sha = gitio.text(path, ["rev-parse", "-q", "--verify", f"{ref}^{{commit}}"], soft=True).strip()
    if not sha:
        write_log(f"{module}: integration common data has no {ref}", base)
        return None
    cache_file = Path(base) / "state" / "appconfig.json"
    cache = None
    if cache_file.exists():
        try:
            cache = read_json(cache_file)
        except (OSError, ValueError):
            cache = None
    if cache and str(cache.get("sha") or "").lower() == sha.lower():
        cached = cache.get("modules") or CIDict()
        return cached[module] if module in cached else _empty(cfg)

    files = [f for f in gitio.lines(path, ["ls-tree", "-r", "--name-only", sha, "--", "src/main/resources/database"]) if like(f, "*.xml")]
    blobs = gitio.read_blobs(path, sha, files)
    # One replay serves every module: all of them are cached for this commit.
    every = CIDict()
    overlays = cfg.get("fluxOverlays") or {}
    for stage in cfg.get("sharedBranches") or {}:
        env = as_list(overlays.get(stage))[0] if overlays.get(stage) else STAGE_ENV.get(stage.lower())
        stats = {"applied": 0, "skipped": 0}
        for row in rows_for(env, blobs, stats):
            m = str(row.get("module") or "").lower()
            if not m or not row.get("key"):
                continue
            k, v, consumer = str(row["key"]), str(row.get("value") or ""), str(row.get("consumer-source") or "")
            item = f"{consumer}: {v}" if consumer and consumer.lower() != "default" else v
            values = every.setdefault(m, CIDict()).setdefault(stage, CIDict())
            values[k] = f"{values[k]}; {item}" if k in values else item
        if stats["skipped"]:
            write_log(f"integration common data {env or ''}: {stats['skipped']} statements not understood", base)
    modules = CIDict()
    for m, by_stage in every.items():
        modules[m] = CIDict((s, by_stage.get(s, CIDict())) for s in cfg.get("sharedBranches") or {})
    write_text(cache_file, json.dumps({"sha": sha, "modules": modules}, indent=2, ensure_ascii=False))
    return modules[module] if module in modules else _empty(cfg)
