"""Opt-in tool discovery from browser history and mail headers (measure-disk --discover-tools).

Reads, locally and read-only:
  - browser history databases (Chrome, Edge, Brave, Arc, Firefox, Safari), copied to a temporary
    folder first because browsers lock them; only the host of each visited page is used
  - mail headers (From and Date only) in Apple Mail, Thunderbird, Outlook for Mac message sources,
    and .mbox / .eml files found during the scan; only the sender's domain is used

and matches hosts and sender domains against `domains` / `mail_domains` in docs/tools.json.
Output per tool: name, category, a visit or email count and the first and last year seen.
URLs, hosts, paths, subjects, bodies and addresses are never written. No network calls.
Python 3.9+ standard library only.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import os
import platform
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from email.parser import BytesHeaderParser
from pathlib import Path
from urllib.parse import urlsplit

import tool_signals

CONSENT_TEXT = """\
Tool discovery (--discover-tools) is about to read, on this machine only:
  - your browser history (Chrome, Edge, Brave, Arc, Firefox, Safari): the web address of each visit,
    to count visits to known work tools such as app.hubspot.com
  - the From and Date headers of your local mail (Apple Mail, Thunderbird, Outlook, .mbox/.eml files),
    to count mail from tools such as slack.com
It writes only tool names, visit or email counts and the first and last year seen into measure.json
and report.md. No web address, subject, message body or email address is written, and nothing leaves
this machine. macOS may ask for Full Disk Access for Safari and Mail; you can say no.
"""

HEADER_CAP = 64 * 1024
MAX_MAIL_FILES = 500_000


def ask_consent(stdin=None, stderr=None) -> bool:
    """Interactive yes/no at a terminal. Returns False when there is no terminal."""
    stdin = stdin or sys.stdin
    stderr = stderr or sys.stderr
    if not (hasattr(stdin, "isatty") and stdin.isatty()):
        return False
    stderr.write(CONSENT_TEXT + "\nType yes to allow it, anything else to skip: ")
    stderr.flush()
    try:
        answer = stdin.readline()
    except (OSError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("yes", "y")


# --------------------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------------------
class Matcher:
    def __init__(self, doc: dict, key: str):
        self.owner = {}
        for t in doc["tools"]:
            for h in t.get(key, []):
                self.owner[h.lower()] = t["tool"]

    def tool_for(self, host: str) -> str | None:
        host = host.lower().strip(".")
        while host:
            t = self.owner.get(host)
            if t:
                return t
            i = host.find(".")
            if i < 0:
                return None
            host = host[i + 1:]
        return None


class Tally:
    """Per-tool counts and years. Holds tool names only."""

    def __init__(self):
        self.n = Counter()
        self.years = defaultdict(set)

    def add(self, tool: str, year: int | None):
        self.n[tool] += 1
        if year and 1990 <= year <= dt.date.today().year + 1:
            self.years[tool].add(year)

    def rows(self, doc: dict, source: str, unit: str) -> list:
        by = {t["tool"]: t for t in doc["tools"]}
        out = []
        for tool, n in sorted(self.n.items(), key=lambda kv: (-kv[1], kv[0].lower())):
            ys = self.years.get(tool) or set()
            out.append({"tool": tool, "category": by[tool]["category"], "source": source, unit: n,
                        "first_year": min(ys) if ys else None, "last_year": max(ys) if ys else None,
                        "next_step": tool_signals.next_step(by[tool])})
        return out


# --------------------------------------------------------------------------------------
# Browsers
# --------------------------------------------------------------------------------------
def browser_locations(home: Path, layout: str) -> dict:
    """Browser -> list of candidate profile folders (globs resolved later)."""
    if layout == "darwin":
        sup = home / "Library" / "Application Support"
        return {
            "Chrome": ("chromium", sup / "Google" / "Chrome"),
            "Edge": ("chromium", sup / "Microsoft Edge"),
            "Brave": ("chromium", sup / "BraveSoftware" / "Brave-Browser"),
            "Arc": ("chromium", sup / "Arc" / "User Data"),
            "Firefox": ("firefox", sup / "Firefox" / "Profiles"),
            "Safari": ("safari", home / "Library" / "Safari"),
        }
    if layout == "windows":
        local = home / "AppData" / "Local"
        roaming = home / "AppData" / "Roaming"
        return {
            "Chrome": ("chromium", local / "Google" / "Chrome" / "User Data"),
            "Edge": ("chromium", local / "Microsoft" / "Edge" / "User Data"),
            "Brave": ("chromium", local / "BraveSoftware" / "Brave-Browser" / "User Data"),
            "Firefox": ("firefox", roaming / "Mozilla" / "Firefox" / "Profiles"),
        }
    cfg = home / ".config"
    return {
        "Chrome": ("chromium", cfg / "google-chrome"),
        "Edge": ("chromium", cfg / "microsoft-edge"),
        "Brave": ("chromium", cfg / "BraveSoftware" / "Brave-Browser"),
        "Firefox": ("firefox", home / ".mozilla" / "firefox"),
    }


def _history_files(kind: str, root: Path) -> list:
    if kind == "safari":
        return [root / "History.db"]
    if kind == "firefox":
        return sorted(root.glob("*/places.sqlite"))
    out = []
    for name in ("Default", "Guest Profile"):
        out.append(root / name / "History")
    out += sorted(root.glob("Profile */History"))
    return out


def _copy_db(src: Path, tmp: Path) -> Path:
    dst = tmp / ("h%d.sqlite" % len(list(tmp.iterdir())))
    shutil.copyfile(src, dst)
    for suffix in ("-wal", "-shm"):
        side = Path(str(src) + suffix)
        if side.exists():
            try:
                shutil.copyfile(side, Path(str(dst) + suffix))
            except OSError:
                pass
    return dst


def _host(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def _year_chromium(t) -> int | None:   # microseconds since 1601-01-01
    try:
        return (dt.datetime(1601, 1, 1) + dt.timedelta(microseconds=int(t))).year if t else None
    except (OverflowError, ValueError, TypeError):
        return None


def _year_unix_us(t) -> int | None:
    try:
        return dt.datetime.fromtimestamp(int(t) / 1e6, dt.timezone.utc).year if t else None
    except (OverflowError, ValueError, TypeError, OSError):
        return None


def _year_safari(t) -> int | None:   # seconds since 2001-01-01
    try:
        return (dt.datetime(2001, 1, 1) + dt.timedelta(seconds=float(t))).year if t is not None else None
    except (OverflowError, ValueError, TypeError):
        return None


def _read_history(kind: str, db: Path, m: Matcher, tally: Tally) -> int:
    con = sqlite3.connect(str(db))
    try:
        if kind == "chromium":
            q = "SELECT u.url, v.visit_time FROM visits v JOIN urls u ON u.id = v.url"
            rows = ((_host(u), _year_chromium(t)) for u, t in con.execute(q))
        elif kind == "firefox":
            q = ("SELECT p.rev_host, v.visit_date FROM moz_historyvisits v JOIN moz_places p ON p.id = v.place_id")
            rows = (((rh or "")[::-1].strip("."), _year_unix_us(t)) for rh, t in con.execute(q))
        else:
            q = "SELECT i.url, v.visit_time FROM history_visits v JOIN history_items i ON i.id = v.history_item"
            rows = ((_host(u), _year_safari(t)) for u, t in con.execute(q))
        n = 0
        for host, year in rows:
            n += 1
            tool = m.tool_for(host) if host else None
            if tool:
                tally.add(tool, year)
        return n
    finally:
        con.close()


def scan_browsers(doc: dict, home: Path, layout: str) -> tuple:
    m = Matcher(doc, "domains")
    tally = Tally()
    status = {}
    with tempfile.TemporaryDirectory(prefix="measure-disk-") as tmpdir:
        tmp = Path(tmpdir)
        for browser, (kind, root) in browser_locations(home, layout).items():
            files = [f for f in _history_files(kind, root)]
            if not root.exists():
                status[browser] = "not_found"
                continue
            existing, denied = [], False
            for f in files:
                try:
                    if f.exists():
                        with open(f, "rb"):
                            pass
                        existing.append(f)
                except PermissionError:
                    denied = True
                except OSError:
                    continue
            if not existing:
                status[browser] = "not_permitted" if denied else "not_found"
                continue
            read = err = 0
            for f in existing:
                try:
                    _read_history(kind, _copy_db(f, tmp), m, tally)
                    read += 1
                except PermissionError:
                    denied = True
                except (OSError, sqlite3.Error):
                    err += 1
            status[browser] = "read" if read else ("not_permitted" if denied else "unreadable")
            if read and denied:
                status[browser] = "partly_read"
    return tally, status


# --------------------------------------------------------------------------------------
# Mail
# --------------------------------------------------------------------------------------
_parser = BytesHeaderParser()


def _from_date(header_bytes: bytes) -> tuple:
    try:
        msg = _parser.parsebytes(header_bytes)
    except Exception:   # malformed headers: skip the message
        return None, None
    addr = email.utils.parseaddr(str(msg.get("From", "")))[1]
    dom = addr.rsplit("@", 1)[1].lower().strip(">. ") if "@" in addr else None
    year = None
    raw = msg.get("Date")
    if raw:
        try:
            year = email.utils.parsedate_to_datetime(str(raw)).year
        except (TypeError, ValueError, IndexError):
            year = None
    return dom, year


def _single_message_headers(path: Path, skip_first_line: bool = False) -> bytes:
    with open(path, "rb") as fh:
        if skip_first_line:
            fh.readline()   # .emlx: byte count
        data = fh.read(HEADER_CAP)
    end = data.find(b"\n\n")
    end2 = data.find(b"\r\n\r\n")
    cut = min([e for e in (end, end2) if e >= 0], default=len(data))
    return data[:cut + 1]


def _mbox_headers(path: Path):
    """Yield the header block of each message in an mbox, never keeping bodies."""
    with open(path, "rb") as fh:
        in_headers, buf, prev_blank, size = False, [], True, 0
        for line in fh:
            if line.startswith(b"From ") and prev_blank:
                if in_headers and buf:
                    yield b"".join(buf)
                in_headers, buf, size = True, [], 0
                prev_blank = False
                continue
            if in_headers:
                if line in (b"\n", b"\r\n"):
                    yield b"".join(buf)
                    in_headers, buf = False, []
                elif size < HEADER_CAP:
                    buf.append(line)
                    size += len(line)
            prev_blank = line in (b"\n", b"\r\n")
        if in_headers and buf:
            yield b"".join(buf)


def mail_locations(home: Path, layout: str) -> dict:
    if layout == "darwin":
        return {
            "Apple Mail": home / "Library" / "Mail",
            "Thunderbird": home / "Library" / "Thunderbird" / "Profiles",
            "Outlook (Mac)": home / "Library" / "Group Containers" / "UBF8T346G9.Office" / "Outlook",
        }
    if layout == "windows":
        return {"Thunderbird": home / "AppData" / "Roaming" / "Thunderbird" / "Profiles"}
    return {"Thunderbird": home / ".thunderbird"}


def _walk_files(root: Path):
    for dp, _dn, fn in os.walk(root, onerror=_raise):
        for f in fn:
            yield Path(dp) / f


def _raise(err):
    if isinstance(err, PermissionError):
        raise err


def scan_mail(doc: dict, home: Path, layout: str, extra_files=()) -> tuple:
    m = Matcher(doc, "mail_domains")
    tally = Tally()
    status = {}
    budget = [MAX_MAIL_FILES]

    def count(header_bytes):
        dom, year = _from_date(header_bytes)
        tool = m.tool_for(dom) if dom else None
        if tool:
            tally.add(tool, year)

    for store, root in mail_locations(home, layout).items():
        if not root.exists():
            status[store] = "not_found"
            continue
        msgs = 0
        try:
            os.listdir(root)
            for f in _walk_files(root):
                if budget[0] <= 0:
                    break
                low = f.name.lower()
                try:
                    if store == "Apple Mail" and low.endswith(".emlx"):
                        count(_single_message_headers(f, skip_first_line=True)); msgs += 1; budget[0] -= 1
                    elif store == "Outlook (Mac)" and low.endswith(".olk15msgsource"):
                        count(_single_message_headers(f)); msgs += 1; budget[0] -= 1
                    elif store == "Thunderbird" and "." not in f.name and f.parent.name != f.name and \
                            any(p in ("Mail", "ImapMail") for p in f.parts):
                        for hb in _mbox_headers(f):
                            count(hb); msgs += 1
                        budget[0] -= 1
                except PermissionError:
                    raise
                except OSError:
                    continue
        except PermissionError:
            status[store] = "not_permitted" if not msgs else "partly_read"
            continue
        status[store] = "read" if msgs else ("not_readable" if store == "Outlook (Mac)" else "no_messages")

    mbox_n = eml_n = pst_n = 0
    for f in extra_files:
        low = f.name.lower()
        try:
            if low.endswith((".mbox", ".mbx")):
                for hb in _mbox_headers(f):
                    count(hb)
                mbox_n += 1
            elif low.endswith(".eml"):
                count(_single_message_headers(f)); eml_n += 1
            elif low.endswith((".pst", ".ost")):
                pst_n += 1
        except OSError:
            continue
    status["mail files on the scanned roots"] = {"mbox_read": mbox_n, "eml_read": eml_n,
                                                 "pst_or_ost_not_readable": pst_n}
    return tally, status


# --------------------------------------------------------------------------------------
def discover(doc: dict, home: Path | None = None, layout: str | None = None, mail_files=()) -> dict:
    home = Path(home) if home else Path.home()
    layout = layout or {"Darwin": "darwin", "Windows": "windows"}.get(platform.system(), "linux")
    bt, bstatus = scan_browsers(doc, home, layout)
    mt, mstatus = scan_mail(doc, home, layout, mail_files)
    statuses = [s for s in list(bstatus.values()) + [v for v in mstatus.values() if isinstance(v, str)]]
    return {
        "browser": bt.rows(doc, "browser", "visits"),
        "mail": mt.rows(doc, "mail", "emails"),
        "status": {"browsers": bstatus, "mail": mstatus},
        "not_permitted": any(s in ("not_permitted", "partly_read") for s in statuses),
    }
