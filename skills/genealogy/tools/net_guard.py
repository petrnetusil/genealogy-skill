#!/usr/bin/env python3
"""Network command guard (optional PreToolUse hook in .claude/settings.json and Antigravity hooks.json).

Switched on by `new_project.py <project> --guard`, off by `--no-guard`.
Before the agent runs a command in Bash, PowerShell, Monitor, or Antigravity `run_command`, the guard checks
whether it goes to an archive website outside the brake (`tools/polite.py`): curl/wget with a URL, a Python
script or inline snippet (`-c`, `-m`, heredoc, `importlib`) with a network import, a Node inline snippet with
`fetch`/`http`, a shell script with curl/wget, or PowerShell `Invoke-WebRequest` and similar. It denies such a
command and explains how to run it through the brake.
It also denies `WebFetch` and Antigravity `read_url_content` to archive websites (other websites, e.g. Wikipedia,
are allowed) – the brake does not cover them.
It downloads nothing and sends nothing anywhere. It is a text heuristic, not bullet-proof protection.
On any error of its own it lets the command through – a broken guard must not block the work.

Ported from `rodokmen/tools/hlidac_site.py` & `rodokmen/tools/hlidac_agy.py` (MIT).
"""
import ast, json, os, re, shlex, sys
from urllib.parse import urlsplit

CMD = r"(?:^|[;&|(\n`]|\$\(|\b(?:then|do|else|exec|env|time|nohup|xargs|sudo)\s|\b(?:bash|sh|zsh)\s+-c\s+[\"']|\beval\s+[\"']?)\s*"
CURL = re.compile(CMD + r"(?:[^\s\"'`]+/)?(curl|wget)(?:\.exe)?(?=\s|$)", re.I)
PYTHON = re.compile(CMD + r"(?:\S*/)?(?:python(?:3(?:\.\d+)?)?|py)(?:\.exe)?(?:\s+-3)?(?=\s|$)", re.I)   # also python3.11
NODE = re.compile(CMD + r"(?:[^\s\"'`]+/)?node(?:\.exe)?(?=\s|$)", re.I)
SHELL = re.compile(CMD + r"(?:(?:bash|sh|zsh|source|\.)\s+|\./)(\S+\.sh)\b")
NET_MOD = r"(?:requests|httpx|aiohttp|urllib3|pycurl|socket|urllib\.request|http\.client|ftplib|smtplib|xmlrpc)\b"
START = r"(?:^|[;\"'])\s*"   # start of a line, of a command after a semicolon or of code in python -c "…"
BRAKE = "polite.py"          # the wrapper; tools that `import polite` brake themselves


def _net_py(start):
    return re.compile(start + r"from\s+" + NET_MOD +
                      "|" + start + r"import\s+(?:[\w.]+(?:\s+as\s+\w+)?\s*,\s*)*" + NET_MOD +   # also "import json, urllib.request"
                      "|" + start + r"from\s+urllib\s+import\s+.*\brequest\b|urllib\.request\.|urlopen\(", re.M)


NET_PY = _net_py(START)
NET_PY_LINE = _net_py(r"(?:^|;)\s*")   # code in a heredoc: import only at a line start, not "import http.client" in a string
NET_IMPORTLIB = re.compile(
    r"\b(?:importlib\s*\.\s*import_module|import_module|__import__)\s*\([^)]*"
    r"(?:urllib|http\.client|http\.server|requests|httpx|aiohttp|urllib3|pycurl|socket|ftplib|smtplib|xmlrpc|webbrowser)",
    re.I,
)
NET_MODULES_M = (
    "http.client", "http.server", "urllib", "urllib.request",
    "webbrowser", "pip", "ftplib", "smtplib", "socket", "xmlrpc",
)
NODE_NET = re.compile(
    r"\bfetch\s*\(|\b(?:http|https)\s*\.\s*(?:get|request)\s*\(|require\s*\(\s*['\"](?:node:)?https?['\"]|"
    r"import\s*\(\s*['\"](?:node:)?https?['\"]|\bXMLHttpRequest\b",
    re.I,
)
HEREDOC = re.compile(r"<<-?\s*['\"]?\w+|@['\"]\s*\n")   # bash <<EOF, PowerShell @' … '@
PS = re.compile(r"\b(Invoke-WebRequest|Invoke-RestMethod|iwr|irm|curl\.exe|wget|Start-BitsTransfer|Net\.WebClient|"
                r"HttpClient|DownloadString|DownloadFile)\b", re.I)
URL = re.compile(r"https?://([^/\s\"'`:;)]+)", re.I)
DYN_URL_RE = re.compile(
    r"https?://[^/\s\"'`]*[\"'`]\s*[+%,]"
    r"|https?://[^/\s\"'`]*[{}$%]"
    r"|[\"']https?[\"']\s*\+"
    r"|\b(?:base64\.b64decode|b64decode|bytes\.fromhex)\b",
    re.I,
)
HTTP_CONN_RE = re.compile(r"\bHTTPS?Connection\s*\(\s*([^)]*)\)")
EXEMPT = ("localhost", "127.0.0.1", "::1", "0.0.0.0", "netlify.app", "netlify.com", "workers.dev", "cloudflare.com",
          "github.com", "githubusercontent.com", "npmjs.org", "pypi.org", "pythonhosted.org")
ADVICE = ("Network access to archive websites only through the brake against being blocked (tools/polite.py), "
          "helpers included:\n"
          "  python3 -I tools/polite.py curl …            instead of curl/wget\n"
          "  python3 -I tools/polite.py work/x.py …       instead of python3 work/x.py (a script using the network)\n"
          "  python3 -I tools/polite.py bash work/x.sh …\n"
          "The tools in tools/ have the brake built in, run them normally. Do not work around the brake (another "
          "command, the browser).")


# Archive domains for WebFetch / read_url_content (they bypass both the brake and the browser; other websites such as
# Wikipedia are allowed). Also merged dynamically with polite.LIMITS and polite.FORBIDDEN so adding a new archive there suffices.
ARCHIVES = [
    "mza.cz", "actapublica.eu", "archives.cz", "ceskearchivy.cz", "soapraha.cz", "portafontium.eu",
    "soalitomerice.cz", "vychodoceskearchivy.cz", "ahmp.cz", "nacr.cz", "matricula-online.eu", "familysearch.org",
    "arch.be", "kramerius5.nkp.cz", "kramerius.army.cz", "anno.onb.ac.at", "akon.onb.ac.at", "ags.cuzk.gov.cz",
    "gis.cenia.cz", "arolsen-archives.org", "www.holocaust.cz", "www.pamatnik-terezin.cz",
    "digiarchiv.brno.cz", "www.ceskadigitalniknihovna.cz",
]
ADVICE_WEBFETCH = ("Do not read archive websites via WebFetch / read_url_content – it bypasses the network brake and "
                   "some archives forbid automated fetching. Use a tool in tools/ (through the brake), or the browser "
                   "per reference/portals.md (at least 10 s between pages, SKILL.md – Being gentle with archives). "
                   "Do not work around the brake.")

# curl/wget options that consume the next argument as a value (so e.g. `-o preview.jpg` is not treated as a URL).
_CURL_VALUE = {
    "--output", "--header", "--user-agent", "--data", "--data-raw", "--data-binary", "--data-urlencode",
    "--data-ascii", "--json", "--referer", "--user", "--proxy", "--write-out", "--cookie", "--cookie-jar",
    "--request", "--upload-file", "--form", "--form-string", "--max-time", "--range", "--config",
    "--connect-timeout", "--retry", "--retry-delay", "--retry-max-time", "--limit-rate", "--continue-at",
    "--output-dir", "--resolve", "--connect-to", "--cacert", "--capath", "--cert", "--key", "--dump-header",
    "--speed-limit", "--speed-time", "--max-filesize", "--max-redirs", "--time-cond", "--interface",
    "--proto", "--proto-redir", "--stderr", "--trace", "--trace-ascii", "--etag-save", "--etag-compare",
    "--output-document", "--directory-prefix", "--output-file", "--append-output", "--input-file",
}
_CURL_SHORT = set("oHAdeuxwbcXTFmrKCDEYyzOPUa")
_BARE_HOST = re.compile(r"(?i)^[a-z0-9-]+(\.[a-z0-9-]+)+\.?(:\d+)?([/?#].*)?$")


def is_archive(host):
    all_hosts = list(ARCHIVES)
    tools_dir = os.path.dirname(os.path.abspath(__file__))
    inserted = False
    try:   # lazy import – loading polite takes ~0.1 s and the guard runs before every command
        sys.path.insert(0, tools_dir)
        inserted = True
        import polite
        all_hosts += [h for h in (*polite.LIMITS, *polite.FORBIDDEN) if "openstreetmap" not in h]
    except Exception:   # noqa: BLE001 – without polite the static list above suffices
        pass
    finally:
        if inserted and sys.path and sys.path[0] == tools_dir:
            sys.path.pop(0)
    host = (host or "").lower().rstrip(".")
    return bool(host) and any(host == a or host.endswith("." + a) for a in all_hosts)


def exempt(host):
    host = (host or "").lower().strip("[]").rstrip(".")
    return bool(host) and any(host == v or host.endswith("." + v) for v in EXEMPT)


def only_exempt(text):
    """Return True only if text contains solely exempt URLs and no dynamic host construction."""
    if DYN_URL_RE.search(text):
        return False
    for m in HTTP_CONN_RE.finditer(text):
        arg = m.group(1).split(",")[0].strip()
        if not (len(arg) >= 2 and arg[0] in "\"'" and arg[-1] == arg[0] and exempt(arg[1:-1])):
            return False
    hosts = URL.findall(text)
    return bool(hosts) and all(exempt(h) for h in hosts)


def read(path, cwd):
    try:
        with open(os.path.join(cwd, os.path.expanduser(path)), encoding="utf-8", errors="replace") as f:
            return f.read(500_000)
    except OSError:
        return ""


def _imports_polite(content):
    """Detect a real `import polite` / `from polite import ...` via AST (`# import polite` fails; `; import polite` passes)."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "polite" for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module == "polite":
                return True
    return False


def _has_net_py(code, line=False):
    pat = NET_PY_LINE if line else NET_PY
    return bool(pat.search(code) or NET_IMPORTLIB.search(code))


def _until_separator(s):
    """Return the portion of a command up to the first unquoted `;`, `&`, `|`, or `\\n`."""
    q = None
    esc = False
    for i, ch in enumerate(s):
        if esc:
            esc = False
            continue
        if ch == "\\" and q != "'":
            esc = True
            continue
        if q:
            if ch == q:
                q = None
            continue
        if ch in ("'", '"'):
            q = ch
        elif ch in ";&|\n":
            return s[:i]
    return s


def _split_args(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def _curl_analysis(rest_str):
    """Parse curl/wget arguments like polite._curl_urls. Returns (is_config, urls, has_var)."""
    args = _split_args(rest_str)
    urls = []
    has_var = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            for u in args[i + 1:]:
                if "$" in u:
                    has_var = True
                elif re.match(r"(?i)https?://", u):
                    urls.append(u)
                elif _BARE_HOST.match(u):
                    urls.append("http://" + u)
            break
        if a in ("-K", "--config") or a.startswith("--config="):
            return True, urls, has_var
        if a == "--url" and i + 1 < len(args):
            u = args[i + 1]
            if "$" in u:
                has_var = True
            else:
                urls.append(u if "://" in u else "http://" + u)
            i += 2
            continue
        if a.startswith("--url="):
            u = a[6:]
            if "$" in u:
                has_var = True
            else:
                urls.append(u if "://" in u else "http://" + u)
        elif a.startswith("--"):
            if a in _CURL_VALUE:
                i += 1
        elif a.startswith("-") and len(a) > 1:
            k = a[1:]
            for j, c in enumerate(k):
                if c == "K":
                    return True, urls, has_var
                if c in _CURL_SHORT:
                    if j == len(k) - 1:
                        i += 1
                    break
        else:
            if "$" in a:
                has_var = True
            elif re.match(r"(?i)https?://", a):
                urls.append(a)
            elif _BARE_HOST.match(a):
                urls.append("http://" + a)
        i += 1
    return False, urls, has_var


STRING = re.compile(r'"(?:[^"\\]|\\.)*"|\'[^\']*\'')
RUNS_STRING = re.compile(r"(?:-c|--eval|-e|-p|--print|\beval)\s*$")
HEREDOC_BODY = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)^\s*\1\s*$", re.S | re.M)
PY_C = re.compile(r"""^((?:\s+-[a-zA-Z]+|\s+-X\s+\S+|\s+-W\s+\S+)*)\s+-[a-zA-Z]*c\s*("(?:[^"\\]|\\.)*"|'[^']*'|\S+)""")


def without_text(cmd):
    """The command with the content of quoted strings blanked out ('git commit -m "…; curl …"' runs nothing) – except
    strings that really run: after `-c`, `--eval`/`-e`/`-p`/`--print`, or `eval`, and double-quoted ones containing
    `$(…)` or backticks."""
    def replace(m):
        t = m.group(0)
        if RUNS_STRING.search(cmd[:m.start()]) or (t[0] == '"' and ("$(" in t or "`" in t)):
            return t
        return t[0] + " " * (len(t) - 2) + t[-1]
    return STRING.sub(replace, cmd)


def python_code(cmd, pos):
    """Code that Python started at position `pos` really executes: the text after -c (only Python options before it)
    and the bodies of heredocs in the command (also a heredoc the script is only writing – the file does not exist yet)."""
    m = PY_C.match(cmd[pos:])
    return ([m.group(2).strip("\"'")] if m else []), [t for _, t in HEREDOC_BODY.findall(cmd)]


def _parse_python_args(rest_str):
    """Parse arguments after `python3`: returns (mode, target, rest_args).

    mode is 'm' (module), 'c' (inline code), 'script' (file or '-'), or None.
    """
    tokens = _split_args(rest_str)
    i = 0
    while i < len(tokens):
        a = tokens[i]
        if a in ("-X", "-W", "--check-hash-based-pycs"):
            i += 2
            continue
        if a.startswith(("-X", "-W")) and len(a) > 2:
            i += 1
            continue
        if re.fullmatch(r"-[a-zA-Z]+", a):
            flags = a[1:]
            if "c" in flags:
                pos_c = flags.index("c")
                code = flags[pos_c + 1:] if pos_c + 1 < len(flags) else (tokens[i + 1] if i + 1 < len(tokens) else "")
                return "c", code, tokens[i + 2:]
            if "m" in flags:
                pos_m = flags.index("m")
                mod = flags[pos_m + 1:] if pos_m + 1 < len(flags) else (tokens[i + 1] if i + 1 < len(tokens) else "")
                return "m", mod, tokens[i + 2:]
            i += 1
            continue
        return "script", a, tokens[i + 1:]
    return None, "", []


def _node_inline_code(rest_str):
    """Return inline code from `node -e / --eval / -p / --print`, or None for a normal JS file invocation."""
    tokens = _split_args(rest_str)
    i = 0
    while i < len(tokens):
        a = tokens[i]
        if a in ("-e", "--eval", "-p", "--print"):
            return tokens[i + 1] if i + 1 < len(tokens) else ""
        if a.startswith("--eval="):
            return a[len("--eval="):]
        if a.startswith("--print="):
            return a[len("--print="):]
        if re.fullmatch(r"-[a-zA-Z]+", a) and ("e" in a[1:] or "p" in a[1:]):
            return tokens[i + 1] if i + 1 < len(tokens) else ""
        if a in ("-r", "--require", "--import", "--loader", "--conditions", "--test-name-pattern", "--env-file"):
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        # First non-option argument is a JS file (e.g. `node --test web/tests/worker.test.mjs`) -> allow.
        return None
    return None


def judge(tool, cmd, cwd, url=""):
    """Return the reason for denying, or None (let it through)."""
    if tool in ("WebFetch", "read_url_content"):
        m = URL.match(url.strip())
        return f"{tool} to an archive website ({m.group(1)})" if m and is_archive(m.group(1)) else None
    if tool in ("Monitor", "run_command"):   # runs a command in bash just like Bash
        tool = "Bash"
    if tool == "PowerShell":
        if PS.search(cmd) and BRAKE not in cmd and not only_exempt(cmd):
            return "PowerShell downloads from the web outside the brake"
        tool = "Bash"   # judge python and curl.exe in PowerShell the same way
    if tool != "Bash":
        return None
    bare = without_text(cmd)   # curl/wget/script only where it really runs, not in quoted text
    for m in CURL.finditer(bare):
        rest = _until_separator(cmd[m.end():])
        is_cfg, urls, has_var = _curl_analysis(rest)
        if is_cfg:
            return f"{m.group(1)} with -K/--config outside the brake"
        if has_var:
            return f"{m.group(1)} straight to the web"
        if urls:
            hosts = [urlsplit(u).hostname or "" for u in urls]
            if not all(exempt(h) for h in hosts):
                return f"{m.group(1)} straight to the web"
    for m in PYTHON.finditer(cmd):
        rest_str = _until_separator(cmd[m.end():])
        mode, target, _ = _parse_python_args(rest_str)
        if mode == "script" and target.strip("\"'").endswith(BRAKE):
            continue
        if mode == "m":
            if any(target == sm or target.startswith(sm + ".") for sm in NET_MODULES_M):
                return f"Python -m {target} uses the network outside the brake"
            continue
        if mode == "script" and target.strip("\"'").endswith(".py"):
            content = read(target.strip("\"'"), cwd)
            if _imports_polite(content):          # tools in tools/ brake themselves (verified via AST)
                continue
            if _has_net_py(content) and not only_exempt(content):   # network only to exempt sites (version.py → GitHub) passes
                return f"Python script {target} uses the network"
        c_code, heredocs = python_code(cmd, m.end())   # only code Python really runs, not the rest of the command
        if mode == "c" and target and target not in c_code:
            c_code.append(target)
        if mode == "script" and target == "-" and not heredocs:   # code through a pipe ("echo … | python -"): judge the whole command
            c_code.append(cmd)
        if any(_has_net_py(k) and not only_exempt(k) for k in c_code) or \
                any(_has_net_py(t, line=True) and not only_exempt(t) for t in heredocs):
            return "Python with a network import right in the command"
    for m in NODE.finditer(bare):
        rest_str = _until_separator(cmd[m.end():])
        code = _node_inline_code(rest_str)
        if code is not None and (NODE_NET.search(code) or URL.search(code)) and not only_exempt(code):
            return "node inline code uses the network outside the brake"
    for m in SHELL.finditer(bare):
        if os.path.basename(m.group(1)) == "nvm.sh":
            continue
        content = read(m.group(1), cwd)
        if BRAKE not in content and CURL.search(content) and not only_exempt(content):
            return f"shell script {m.group(1)} calls curl/wget"
    return None


def main():
    is_agy = False
    try:
        if hasattr(sys.stdin, "reconfigure"):   # Claude Code / Antigravity send UTF-8; on Windows it would be read as cp1250
            sys.stdin.reconfigure(encoding="utf-8-sig")
        data = json.load(sys.stdin)
        cwd = data.get("cwd") or os.getcwd()
        if "toolCall" in data:   # Google Antigravity PreToolUse hook format (run_command / read_url_content)
            is_agy = True
            tc = data.get("toolCall") or {}
            tool = tc.get("name", "")
            args = tc.get("args") or {}
            cmd = args.get("CommandLine") or args.get("command") or ""
            url = args.get("Url") or args.get("url") or ""
        else:   # Claude Code PreToolUse hook format
            tool = data.get("tool_name", "")
            ti = data.get("tool_input") or {}
            cmd = ti.get("command") or ti.get("CommandLine") or ""
            url = ti.get("url") or ti.get("Url") or ""
        reason = judge(tool, cmd, cwd, url)
    except Exception:          # a broken guard lets the command through
        if is_agy:
            print(json.dumps({"decision": "allow"}))
        return 0
    advice = ADVICE_WEBFETCH if tool in ("WebFetch", "read_url_content") else ADVICE
    if is_agy:
        if reason:
            print(json.dumps({"decision": "deny", "reason": f"Network guard: {reason}.\n{advice}"}))
        else:
            print(json.dumps({"decision": "allow"}))
    elif reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"Network guard: {reason}.\n{advice}"}}))   # \uXXXX escapes: safe in any code page
    return 0


if __name__ == "__main__":
    sys.exit(main())
