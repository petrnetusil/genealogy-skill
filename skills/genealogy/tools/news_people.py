#!/usr/bin/env python3
"""List of people each website version concerns (expandable list on the "What's new" page).

For each version in web/src/news.json it remembers the state of the data (data/news_state.json: record keys and a
fingerprint of every person). From the second version onward it stores incremental deltas against the previous version;
on read, both full snapshots and delta snapshots are supported transparently. Comparing with the previous version
populates the "people" field in web/src/news.json:
  [{"k": person number, "new": true/false, "records": [keys of new records the person cites]}]

Usage (from the project root):
  python3 -I tools/news_people.py             the newest version without a snapshot gets one now; recomputes all versions
  python3 -I tools/news_people.py --compact   convert data/news_state.json to the compact incremental delta format
Runs automatically in tools/deploy_all.sh before the website data is prepared.
"""
import hashlib
import json
import os
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

_TOOLS = os.path.dirname(os.path.abspath(__file__))
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import data_io  # noqa: E402

_DEFAULT_ROOT = os.path.dirname(_TOOLS)
ROOT = _DEFAULT_ROOT
_DEFAULT_STATE = os.path.join(_DEFAULT_ROOT, "data", "news_state.json")
_DEFAULT_NEWS = os.path.join(_DEFAULT_ROOT, "web", "src", "news.json")
STATE = _DEFAULT_STATE
NEWS = _DEFAULT_NEWS


def _paths():
    state = STATE if STATE != _DEFAULT_STATE else os.path.join(ROOT, "data", "news_state.json")
    news = NEWS if NEWS != _DEFAULT_NEWS else os.path.join(ROOT, "web", "src", "news.json")
    return state, news


def load_people(text):
    """Parse `P` and `SAME` safely from `data/people.py` text via AST."""
    ns = data_io.parse_people_text(text)
    return ns["P"], ns.get("SAME", {})


def fingerprint(p):
    """Short deterministic SHA-1 fingerprint of a person dictionary."""
    return hashlib.sha1(json.dumps(p, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def current():
    """Return `(P, SAME, record_keys)` from the current project data."""
    with open(os.path.join(ROOT, "data", "people.py"), encoding="utf-8-sig") as f:
        P, SAME = load_people(f.read())
    with open(os.path.join(ROOT, "data", "records.json"), encoding="utf-8-sig") as f:
        recs = [z["key"] for z in json.load(f)]
    return P, SAME, recs


def unpack_state(raw):
    """Expand full and incremental delta snapshots into `{version_str: {records, people, synthetic}}`."""
    if not raw:
        return {}
    full = {}
    for v in sorted(raw, key=int):
        e = raw[v]
        if "delta" not in e:
            full[v] = {
                "records": list(e.get("records", [])),
                "people": dict(e.get("people", {})),
                "synthetic": bool(e.get("synthetic", False)),
            }
        else:
            base = full.get(str(e["delta"]))
            if base is None:
                raise ValueError(f"Missing base version {e['delta']} for delta snapshot version {v}")
            minus = set(e.get("records_minus", []))
            recs = [r for r in base["records"] if r not in minus] + list(e.get("records_plus", []))
            people = dict(base["people"])
            for ks in e.get("people_removed", []):
                people.pop(ks, None)
            people.update(e.get("people_changed", {}))
            full[v] = {
                "records": recs,
                "people": people,
                "synthetic": bool(e.get("synthetic", False)),
            }
    return full


def pack_state(state):
    """Convert version state to the compact incremental delta format (first version full, subsequent delta)."""
    full = unpack_state(state)
    out = {}
    prev_v = None
    prev_r, prev_r_set, prev_p = [], set(), {}
    for v in sorted(full, key=int):
        s = full[v]
        cur_r = list(s["records"])
        cur_r_set = set(cur_r)
        cur_p = dict(s["people"])
        if prev_v is None:
            out[v] = {"records": cur_r, "people": cur_p, "synthetic": bool(s.get("synthetic", False))}
        else:
            entry = {"delta": prev_v}
            rp = [r for r in cur_r if r not in prev_r_set]
            rm = [r for r in prev_r if r not in cur_r_set]
            pc = {ks: h for ks, h in cur_p.items() if prev_p.get(ks) != h}
            pr = [ks for ks in prev_p if ks not in cur_p]
            if rp:
                entry["records_plus"] = rp
            if rm:
                entry["records_minus"] = rm
            if pc:
                entry["people_changed"] = pc
            if pr:
                entry["people_removed"] = pr
            if s.get("synthetic"):
                entry["synthetic"] = True
            out[v] = entry
        prev_v, prev_r, prev_r_set, prev_p = v, cur_r, cur_r_set, cur_p
    return out


def save_state(path, state):
    """Pack `state` into compact delta format and write atomically under file lock."""
    data_io.atomic_write_json(path, pack_state(state), ensure_ascii=False, indent=1, trailing_newline=True, lock=True)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    state_path, news_path = _paths()

    if argv == ["--compact"]:
        with data_io.file_lock(state_path):
            if os.path.exists(state_path):
                with open(state_path, encoding="utf-8-sig") as f:
                    raw = json.load(f)
            else:
                raw = {}
            state = unpack_state(raw)
            save_state(state_path, state)
        print(f"compact delta format saved ({len(state)} versions)")
        return 0

    P, SAME, recs = current()
    if not os.path.exists(news_path):
        sys.exit("web/src/news.json does not exist — add the first news entry first.")
    with data_io.file_lock(state_path), data_io.file_lock(news_path):
        if os.path.exists(state_path):
            with open(state_path, encoding="utf-8-sig") as f:
                raw = json.load(f)
        else:
            raw = {}
        state = unpack_state(raw)
        with open(news_path, encoding="utf-8-sig") as f:
            news = json.load(f)
        if not news:
            print("web/src/news.json is empty — nothing to do.")
            return 0
        latest = max(n["version"] for n in news)
        if str(latest) not in state:
            state[str(latest)] = {
                "records": recs,
                "people": {str(k): fingerprint(p) for k, p in P.items() if k not in SAME},
                "synthetic": False,
            }
            save_state(state_path, state)
            print(f"snapshot of version {latest} saved")
        for n in news:
            v = n["version"]
            s1, s0 = state.get(str(v)), state.get(str(v - 1))
            if not s1 or not s0:
                n.pop("people", None)
                continue
            new_recs = set(s1["records"]) - set(s0["records"])
            hash_ok = not s1.get("synthetic") and not s0.get("synthetic")
            people = []
            for ks in s1["people"]:
                k = int(ks)
                if k not in P:
                    continue
                is_new = ks not in s0["people"]
                recs_k = [r for r in P[k].get("r", []) if r in new_recs]
                changed = hash_ok and not is_new and s0["people"][ks] != s1["people"][ks]
                if is_new or recs_k or changed:
                    people.append({"k": k, "new": is_new, "records": recs_k})
            n["people"] = sorted(people, key=lambda o: o["k"])
        data_io.atomic_write_json(news_path, news, ensure_ascii=False, indent=1, trailing_newline=True, lock=True)
    print("people per version:", {n["version"]: len(n.get("people", [])) for n in news})
    return 0


if __name__ == "__main__":
    sys.exit(main())
