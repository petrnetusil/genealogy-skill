"""Shared data layer for genealogy-skill tools.

Loads primary data from `data/` (including an AST-safe parser for `data/people.py`
without `exec()`/`eval()`), provides unified helper functions (`jload`, `slugify`,
`strip_diacritics`, `norm`, `load_people`, `load_volumes`, `load_records`,
`load_transcripts`, `load_highlights`, `load_documents`, `load_places`,
`load_houses`, `load_signatures`, `load_research_log`, `load_all`) and atomic
writes under a reentrant file lock (`file_lock`, `atomic_write_bytes`,
`atomic_write_text`, `atomic_write_json`).

Ported from `rodokmen/tools/data_io.py` (MIT).
No import-time side effects: opens no files and does not modify `sys.stdout` or `sys.path`.
"""
import ast
import contextlib
import hashlib
import json
import os
import re
import stat
import tempfile
import threading
import unicodedata

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX (Windows)
    fcntl = None

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATA = os.path.join(ROOT, "data")
WORK = os.path.join(ROOT, "work")
CROPS = os.path.join(ROOT, "crops")
SOURCES = os.path.join(ROOT, "sources")
DOCUMENTS = os.path.join(ROOT, "documents")
WEB = os.path.join(ROOT, "web")

_DIACRITICS_TRANS = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O"})
_LOG_ROW_RE = re.compile(r"^\|\s*(\d+)\s*\|")
_PEOPLE_DEFAULTS = {
    "P": {},
    "SIDE": [],
    "LINES": {},
    "ISSUES": [],
    "HYPOTHESES": [],
    "SAME": {},
}

_LOCK_META = threading.Lock()
_PATH_LOCKS = {}  # realpath -> [threading.RLock, fd_or_None, count]


class PeopleParseError(ValueError):
    """Error during AST parsing of `data/people.py` with line, column, and original message."""

    def __init__(self, message, lineno=0, col_offset=None, orig_message=None):
        super().__init__(message)
        self.lineno = lineno or 0
        self.col_offset = col_offset
        self.orig_message = orig_message or message


def _lock_file_path(realpath):
    digest = hashlib.sha256(realpath.encode("utf-8")).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), f"genealogy_{digest}.lock")


@contextlib.contextmanager
def file_lock(path):
    """Reentrant inter-process and inter-thread lock for a given path.

    Stores the lock file in `tempfile.gettempdir()` as `genealogy_<sha256(realpath)[:16]>.lock`
    (never creates `.lock` files inside the project) and avoids `fcntl.flock` deadlocks on
    nested calls in the same thread. Falls back gracefully to an in-process `RLock` when
    `fcntl` is unavailable (Windows).
    """
    realpath = os.path.realpath(os.path.abspath(os.fspath(path)))
    with _LOCK_META:
        entry = _PATH_LOCKS.get(realpath)
        if entry is None:
            entry = [threading.RLock(), None, 0]
            _PATH_LOCKS[realpath] = entry
    rlock = entry[0]
    rlock.acquire()
    try:
        if entry[2] == 0 and fcntl is not None:
            lock_path = _lock_file_path(realpath)
            fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
            except BaseException:
                os.close(fd)
                raise
            entry[1] = fd
        entry[2] += 1
        try:
            yield
        finally:
            entry[2] -= 1
            if entry[2] == 0 and entry[1] is not None:
                fd = entry[1]
                entry[1] = None
                try:
                    if fcntl is not None:
                        fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)
    finally:
        rlock.release()


def atomic_write_bytes(path, data, lock=True, mode=None):
    """Atomically write bytes to `path` via a temp file in the same directory and `os.replace`."""
    target = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(target))
    os.makedirs(parent, exist_ok=True)
    ctx = file_lock(target) if lock else contextlib.nullcontext()
    with ctx:
        existing_mode = None
        if mode is None:
            try:
                existing_mode = stat.S_IMODE(os.stat(target).st_mode)
            except OSError:
                existing_mode = None
        fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".tmp_")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            if mode is not None:
                os.chmod(tmp_path, mode)
            elif existing_mode is not None:
                os.chmod(tmp_path, existing_mode)
            else:
                os.chmod(tmp_path, 0o644)
            os.replace(tmp_path, target)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise


def atomic_write_text(path, text, encoding="utf-8", newline="\n", lock=True, mode=None):
    """Atomically write text to `path` (default UTF-8 and LF)."""
    if newline is None:
        text_out = text.replace("\n", os.linesep)
    elif newline in ("", "\n"):
        text_out = text
    else:
        text_out = text.replace("\n", newline)
    atomic_write_bytes(path, text_out.encode(encoding), lock=lock, mode=mode)


def atomic_write_json(path, obj, ensure_ascii=False, indent=2, trailing_newline=True, lock=True, mode=None):
    """Atomically write a JSON object to `path`."""
    text = json.dumps(obj, ensure_ascii=ensure_ascii, indent=indent)
    if trailing_newline:
        text += "\n"
    atomic_write_text(path, text, encoding="utf-8", newline="\n", lock=lock, mode=mode)


def jload(name, default=None, data_dir=None):
    """Load a JSON file from `data_dir` (default `data/`). Returns `default` if missing."""
    base = data_dir if data_dir is not None else DATA
    path = name if os.path.isabs(name) else os.path.join(base, name)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def strip_diacritics(text):
    """Remove diacritics and return an ASCII string preserving letter case."""
    if not text:
        return ""
    translated = str(text).translate(_DIACRITICS_TRANS)
    return unicodedata.normalize("NFKD", translated).encode("ascii", "ignore").decode("ascii")


def slugify(text):
    """Convert text to a URL slug (matching `tools/export_web.py`)."""
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def norm(text, keep_spaces=False):
    """Normalise text for comparison: lowercase ASCII without diacritics (only `a-z0-9`, optionally with spaces)."""
    t = strip_diacritics(text).lower()
    if keep_spaces:
        return re.sub(r"[^a-z0-9]+", " ", t).strip()
    return re.sub(r"[^a-z0-9]", "", t)


def _eval_ast_node(node):
    """Safely evaluate a restricted AST node from `data/people.py` (literals and `dict(...)` only)."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        lineno = getattr(node, "lineno", 0)
        col_offset = getattr(node, "col_offset", None)
        orig = f"NameError: name '{node.id}' is not defined"
        col_txt = f", column {col_offset + 1}" if col_offset is not None else ""
        raise PeopleParseError(
            f"line {lineno}{col_txt}: {orig}",
            lineno=lineno,
            col_offset=col_offset,
            orig_message=orig,
        )
    if isinstance(node, ast.List):
        return [_eval_ast_node(elt) for elt in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(_eval_ast_node(elt) for elt in node.elts)
    if isinstance(node, ast.Set):
        return {_eval_ast_node(elt) for elt in node.elts}
    if isinstance(node, ast.Dict):
        out = {}
        for k_node, v_node in zip(node.keys, node.values):
            val = _eval_ast_node(v_node)
            if k_node is None:
                if not isinstance(val, dict):
                    raise PeopleParseError(
                        "Unpacking `**` requires a dictionary",
                        lineno=getattr(v_node, "lineno", 0),
                        col_offset=getattr(v_node, "col_offset", None),
                    )
                out.update(val)
            else:
                out[_eval_ast_node(k_node)] = val
        return out
    if isinstance(node, ast.UnaryOp):
        operand = _eval_ast_node(node.operand)
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return +operand
        raise PeopleParseError(
            f"Disallowed unary operator in people.py: {type(node.op).__name__}",
            lineno=getattr(node, "lineno", 0),
            col_offset=getattr(node, "col_offset", None),
        )
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id != "dict":
            raise PeopleParseError(
                f"Disallowed function call in people.py: {ast.dump(node.func)}",
                lineno=getattr(node, "lineno", 0),
                col_offset=getattr(node, "col_offset", None),
            )
        if len(node.args) > 1:
            raise PeopleParseError(
                "dict() call has too many positional arguments",
                lineno=getattr(node, "lineno", 0),
                col_offset=getattr(node, "col_offset", None),
            )
        out = {}
        if node.args:
            base = _eval_ast_node(node.args[0])
            out.update(base)
        for kw in node.keywords:
            if kw.arg is None:
                extra = _eval_ast_node(kw.value)
                if not isinstance(extra, dict):
                    raise PeopleParseError(
                        "Unpacking `**` in dict() requires a dictionary",
                        lineno=getattr(kw.value, "lineno", 0),
                        col_offset=getattr(kw.value, "col_offset", None),
                    )
                out.update(extra)
            else:
                out[kw.arg] = _eval_ast_node(kw.value)
        return out
    raise PeopleParseError(
        f"Disallowed AST node in people.py: {type(node).__name__}",
        lineno=getattr(node, "lineno", 0),
        col_offset=getattr(node, "col_offset", None),
    )


def parse_people_text(text):
    """Safely parse the contents of `data/people.py` via `ast.parse` without executing code."""
    tree = ast.parse(text or "", filename="people.py")
    ns = {
        "P": {},
        "SIDE": [],
        "LINES": {},
        "ISSUES": [],
        "HYPOTHESES": [],
        "SAME": {},
    }
    for stmt in tree.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                raise PeopleParseError(
                    f"Disallowed assignment in people.py on line {stmt.lineno}",
                    lineno=getattr(stmt, "lineno", 0),
                    col_offset=getattr(stmt, "col_offset", None),
                )
            name = stmt.targets[0].id
            ns[name] = _eval_ast_node(stmt.value)
        else:
            raise PeopleParseError(
                f"Disallowed statement in people.py on line {stmt.lineno}: {type(stmt).__name__}",
                lineno=getattr(stmt, "lineno", 0),
                col_offset=getattr(stmt, "col_offset", None),
            )
    for key, default in _PEOPLE_DEFAULTS.items():
        if key not in ns:
            ns[key] = default.copy() if hasattr(default, "copy") else default
    return ns


def load_people(data_dir=None, path=None):
    """Safely load `P, SIDE, LINES, ISSUES, HYPOTHESES, SAME` from `data/people.py`."""
    target = path if path is not None else os.path.join(data_dir if data_dir is not None else DATA, "people.py")
    if not os.path.exists(target):
        return {k: (v.copy() if hasattr(v, "copy") else v) for k, v in _PEOPLE_DEFAULTS.items()}
    with open(target, encoding="utf-8-sig") as f:
        return parse_people_text(f.read())


def load_volumes(data_dir=None):
    """Load `data/volumes.json` (dictionary of volumes by key)."""
    return jload("volumes.json", {}, data_dir=data_dir)


def load_records(data_dir=None):
    """Load `data/records.json` (list of archival records)."""
    return jload("records.json", [], data_dir=data_dir)


def load_transcripts(data_dir=None):
    """Load `data/transcripts.json` (dictionary of transcripts by record key)."""
    return jload("transcripts.json", {}, data_dir=data_dir)


def load_highlights(data_dir=None):
    """Load `data/highlights.json` (frame coordinates by record key)."""
    return jload("highlights.json", {}, data_dir=data_dir)


def load_documents(data_dir=None):
    """Load `data/documents.json` (list of documents and photographs)."""
    return jload("documents.json", [], data_dir=data_dir)


def load_places(data_dir=None):
    """Load `data/places.json` (dictionary of places with coordinates)."""
    return jload("places.json", {}, data_dir=data_dir)


def load_houses(data_dir=None):
    """Load `data/houses.json` (list of ancestral houses)."""
    return jload("houses.json", [], data_dir=data_dir)


def load_signatures(data_dir=None):
    """Load `data/signatures.json` (list of ancestor signatures and marks)."""
    return jload("signatures.json", [], data_dir=data_dir)


def _parse_log_row(num, cells, raw):
    """Convert `research_log.md` row cells into a uniform dict regardless of column format age."""
    n = len(cells)
    date = cells[1] if n > 1 else ""
    source = cells[2] if n > 2 else ""
    if n >= 7:
        span, searched, result, citation = cells[3], cells[4], cells[5], cells[6]
    elif n == 6:
        span, searched, result, citation = cells[3], "", cells[4], cells[5]
    elif n == 5:
        span, searched, result, citation = "", cells[3], cells[4], ""
    elif n == 4:
        span, searched, result, citation = "", "", cells[3], ""
    else:
        span = searched = result = citation = ""
    return {
        "num": num,
        "date": date,
        "source": source,
        "range": span,
        "searched": searched,
        "result": result,
        "citation": citation,
        "cells": cells,
        "raw": raw,
    }


def load_research_log(data_dir=None, path=None):
    """Load data rows from `data/research_log.md` as a list of dicts."""
    target = path if path is not None else os.path.join(data_dir if data_dir is not None else DATA, "research_log.md")
    if not os.path.exists(target):
        return []
    rows = []
    with open(target, encoding="utf-8-sig") as f:
        for line in f:
            m = _LOG_ROW_RE.match(line)
            if not m:
                continue
            raw = line.rstrip("\r\n")
            cells = [c.strip() for c in raw.strip().strip("|").split(" | ")]
            rows.append(_parse_log_row(int(m.group(1)), cells, raw))
    return rows


def load_all(data_dir=None):
    """Load all main project data files at once."""
    return {
        "people": load_people(data_dir=data_dir),
        "volumes": load_volumes(data_dir=data_dir),
        "records": load_records(data_dir=data_dir),
        "transcripts": load_transcripts(data_dir=data_dir),
        "highlights": load_highlights(data_dir=data_dir),
        "documents": load_documents(data_dir=data_dir),
        "places": load_places(data_dir=data_dir),
        "houses": load_houses(data_dir=data_dir),
        "signatures": load_signatures(data_dir=data_dir),
        "research_log": load_research_log(data_dir=data_dir),
    }
