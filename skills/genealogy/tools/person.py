#!/usr/bin/env python3
"""Edit or add one person in data/people.py (changes only that person's line; the rest stays verbatim).

Usage (from the project root):
  python3 -I tools/person.py <number> [st=doc] [occ=farmer] [r+=key] [r-=key]
      [f+=text] [f-=text] [fr=old=>new] [note=text] [note+=text] [y=...] [n=...]
      [summary=text] [ss+=source] [ss-=source] [sex=F] [--new] [--data <path>]

Operations:
  r+=key        add a record key to `r` (if not present)
  r-=key        remove a record key from `r`
  f+=text       add a fact to `f` (if not present)
  f-=text       remove a fact from `f`
  fr=old=>new   replace a fact in `f`
  ss+=source    add a source to `summary_sources` (if not present)
  ss-=source    remove a source from `summary_sources`
  note+=text    append to `note`
  <field>=val   set a field (n, y, st, occ, note, summary, sex, no_record, ged, uid ...)

Flags:
  --new            create a new person (requires n=Name; inserted into P in Kekulé order)
  --data <path>    path to data/people.py (or directory containing people.py)
  -h, --help       show this help

Preserves both single-line ` <number>: dict(...),` and ` <number>: {...},` styles,
uses AST parsing via tools/data_io.py (no eval/exec), and writes atomically under a file lock.
"""
import ast
import keyword
import os
import pathlib
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import data_io  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent

FIELD_ORDER = ["n", "y", "st", "occ", "f", "r", "note", "summary", "summary_sources", "sex"]
OMIT_IF_EMPTY = {"note", "summary", "summary_sources", "sex", "occ", "no_record"}


def _parse_line_dict(line):
    """Safely parse the RHS of a single-line person entry (`dict(...)` or `{...}`) via AST."""
    rhs = line.split(":", 1)[1].strip()
    rhs = re.sub(r",\s*$", "", rhs)
    tree = ast.parse(rhs, mode="eval")
    val = data_io._eval_ast_node(tree.body)
    if not isinstance(val, dict):
        raise ValueError("person entry must be a dictionary (`dict(...)` or `{...}`)")
    return val


def _choose_path(data_arg=None):
    if data_arg:
        p = pathlib.Path(data_arg)
        return p / "people.py" if p.is_dir() else p
    local = pathlib.Path("data/people.py")
    return local if local.exists() else (ROOT / "data" / "people.py")


def _format_entry(indent, num, d, style):
    order = [k for k in FIELD_ORDER if k in d] + [k for k in d if k not in FIELD_ORDER]
    keys = [k for k in order if k not in OMIT_IF_EMPTY or d[k]]
    if style == "dict(":
        parts = [f"{k}={d[k]!r}" for k in keys]
        return f"{indent}{num}: dict({', '.join(parts)}),"
    parts = [f"{k!r}: {d[k]!r}" for k in keys]
    return f"{indent}{num}: {{{', '.join(parts)}}},"


def _find_p_block(lines):
    """Locate `P = { ... }` in `lines`; returns (start_idx, end_idx, one_line)."""
    for idx, line in enumerate(lines):
        if re.match(r"^P\s*=\s*\{\s*\}\s*$", line):
            return idx, idx, True
        if re.match(r"^P\s*=\s*\{\s*(?:#.*)?$", line):
            for j in range(idx + 1, len(lines)):
                if re.match(r"^\}\s*(?:#.*)?$", lines[j]):
                    return idx, j, False
            raise ValueError("unclosed `P = {` block in people.py")
    raise ValueError("`P = {` block not found in people.py")


def main(raw_args=None):
    raw_args = list(sys.argv[1:] if raw_args is None else raw_args)
    if not raw_args or "-h" in raw_args or "--help" in raw_args:
        print(__doc__.strip())
        return 0 if ("-h" in raw_args or "--help" in raw_args) else 1

    create_new = False
    data_arg = None
    argv = []
    idx = 0
    while idx < len(raw_args):
        a = raw_args[idx]
        if a == "--new":
            create_new = True
            idx += 1
        elif a == "--data":
            if idx + 1 >= len(raw_args):
                sys.exit("--data requires a path")
            data_arg = raw_args[idx + 1]
            idx += 2
        elif a.startswith("--data="):
            data_arg = a.split("=", 1)[1]
            idx += 1
        else:
            argv.append(a)
            idx += 1

    if not argv:
        sys.exit("missing person number (see --help)")

    n = argv[0]
    p = _choose_path(data_arg)
    if not p.exists():
        sys.exit(f"file not found: {p}")

    entry_re = re.compile(rf"^(\s*){re.escape(n)}\s*:\s*(dict\(|\{{)")
    any_entry_re = re.compile(r"^(\s*)(\d+)\s*:\s*(dict\(|\{)")

    with data_io.file_lock(p):
        lines = p.read_text(encoding="utf-8-sig").split("\n")
        line_idx = None
        indent = " "
        style = "dict("
        for i, line in enumerate(lines):
            m = entry_re.match(line)
            if m:
                line_idx = i
                indent, style = m.group(1), m.group(2)
                break

        if create_new:
            if line_idx is not None:
                sys.exit(f"person {n} already exists – omit --new to edit it")
            if not n.isdigit() or int(n) < 1:
                sys.exit("new person number must be a positive integer")
            try:
                start, end, one_line = _find_p_block(lines)
            except ValueError as e:
                sys.exit(str(e))
            if one_line:
                lines[start:start + 1] = ["P = {", "", "}"]
                line_idx = start + 1
            else:
                # Match existing indentation and style inside P when present
                for j in range(start + 1, end):
                    m = any_entry_re.match(lines[j])
                    if m:
                        indent, style = m.group(1), m.group(3)
                        break
                line_idx = end
                for j in range(start + 1, end):
                    m = any_entry_re.match(lines[j])
                    if m and int(m.group(2)) > int(n):
                        line_idx = j
                        break
                lines.insert(line_idx, "")
            d = {"f": []}
        elif line_idx is None:
            sys.exit(f"person {n} not found (use --new to create it; expected a single-line entry)")
        else:
            try:
                d = _parse_line_dict(lines[line_idx])
            except (SyntaxError, ValueError) as e:
                sys.exit(f"person {n}: line cannot be safely parsed ({e}) – is it split over multiple lines?")

        for a in argv[1:]:
            if a.startswith("r+="):
                d.setdefault("r", [])
                key = a[3:]
                if key not in d["r"]:
                    d["r"].append(key)
            elif a.startswith("r-="):
                key = a[3:]
                if key not in d.get("r", []):
                    sys.exit(f"key {key!r} is not in r of person {n}")
                d["r"] = [x for x in d["r"] if x != key]
            elif a.startswith("f+="):
                d.setdefault("f", [])
                fact = a[3:]
                if fact not in d["f"]:
                    d["f"].append(fact)
            elif a.startswith("f-="):
                fact = a[3:]
                d["f"] = [x for x in d.get("f", []) if x != fact]
            elif a.startswith("fr="):
                if "=>" not in a[3:]:
                    sys.exit(f"fr= requires old=>new, got {a!r}")
                old, new = a[3:].split("=>", 1)
                if old not in d.get("f", []):
                    sys.exit(f"person {n}: fact not found: {old}")
                d["f"][d["f"].index(old)] = new
            elif a.startswith("ss+="):
                d.setdefault("summary_sources", [])
                src = a[4:]
                if src not in d["summary_sources"]:
                    d["summary_sources"].append(src)
            elif a.startswith("ss-="):
                src = a[4:]
                if src not in d.get("summary_sources", []):
                    sys.exit(f"source {src!r} is not in summary_sources of person {n}")
                d["summary_sources"] = [x for x in d["summary_sources"] if x != src]
            elif a.startswith("note+="):
                d["note"] = (d.get("note", "") + " " + a[6:]).strip()
            elif "=" in a:
                k, v = a.split("=", 1)
                if not k.isidentifier() or keyword.iskeyword(k):
                    sys.exit(f"invalid field name {k!r} – must be a valid Python identifier")
                d[k] = v
            else:
                sys.exit(f"unknown argument: {a} (see --help)")

        if create_new:
            if not d.get("n"):
                sys.exit("new person requires n=<Name>")
            d.setdefault("y", "")
            d.setdefault("st", "prob")

        lines[line_idx] = _format_entry(indent, n, d, style)
        new_content = "\n".join(lines)
        try:
            data_io.parse_people_text(new_content)
        except (SyntaxError, ValueError) as e:
            sys.exit(f"edit would break people.py ({e}) – nothing written.")
        data_io.atomic_write_text(p, new_content, encoding="utf-8", newline="\n", lock=True)
        print(lines[line_idx][:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())
