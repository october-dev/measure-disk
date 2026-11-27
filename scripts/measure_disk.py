#!/usr/bin/env python3
"""measure-disk: find every kind of sellable data on a disk, laptop or PC. Counts only, never content.

Usage:
  measure_disk.py [<root> ...] --out DIR [--label NAME] [--tag K:V] [--cutoff 2025-01-01]
                  [--include-system-data] [--max-files N] [--no-apps] [--no-tools] [--no-peek]
                  [--app-data-dir DIR] [--discover-tools [--yes] | --discover-declined]

With no roots it scans the home folder. Pass mounted drives (/Volumes/Backup, D:\\, /mnt/nas)
to scan them too. It writes:
  measure.json  schema october.measure/v1, kind "disk"
  report.md     human-readable data manifest with next steps

It is built for teams that do not know what data they have. It walks the folders using
file metadata only (name, extension, size, dates) and sorts everything into data types
buyers care about: source code and git repos, documents, spreadsheets, email archives,
chat exports, databases, datasets, design and 3D files, game projects, audio, video,
notebooks, archives and disk images. It also notes which work apps and cloud sync folders
are present, so you know which accounts to export next.

It also matches the `local_signals` of the buyer tool list (docs/tools.json, vendored from
measure-data) to say which tools the company uses: file and folder names, the member list
of .zip files, the header line of .csv files and the first 4 KB of a few dump formats, all in
memory (--no-peek limits it to names). Desktop-app data folders are checked by name.
Opt-in, with --discover-tools and an explicit yes, it also counts visits to known tool domains
in browser history and mail by sender domain from local mail headers (scripts/discover_tools.py).

What it never writes: file or folder names, paths, repository remotes, or any content.
It never reads documents, mail or database contents. Cloud-only placeholders are counted,
never read, so nothing is downloaded.

Python 3.9+ standard library only. No network calls. Read-only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import re
import stat
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discover_tools  # noqa: E402
import tool_signals  # noqa: E402

TOOL = "measure-disk"
VERSION = "0.3.0"
SCHEMA = "october.measure/v1"

# --------------------------------------------------------------------------------------
# Data types. extension -> category. One line per category; add extensions freely.
# --------------------------------------------------------------------------------------
CATEGORIES = {
    "source_code": ".py .js .jsx .ts .tsx .mjs .cjs .java .kt .kts .scala .go .rs .c .h .cc .cpp .cxx .hpp .hh .cs "
                   ".m .mm .swift .rb .php .pl .lua .dart .ex .exs .erl .hs .clj .elm .r .jl .sol .vue .svelte "
                   ".sh .bash .zsh .ps1 .bat .sql .graphql .proto .gd .shader .hlsl .glsl .cg .tf .nix .zig",
    "documents": ".doc .docx .odt .rtf .pages .pdf .md .markdown .txt .tex .rst .wpd .epub",
    "spreadsheets": ".xls .xlsx .xlsm .xlsb .ods .numbers .tsv",
    "presentations": ".ppt .pptx .key .odp",
    "email_archives": ".mbox .pst .ost .eml .emlx .msg .olm .mbx",
    "databases": ".sqlite .sqlite3 .db .db3 .mdb .accdb .dbf .frm .ibd .myd .bak .dump .sql.gz .bson .realm .fdb .gdb",
    "datasets": ".csv .parquet .jsonl .ndjson .arrow .feather .avro .orc .h5 .hdf5 .npy .npz .pkl .pickle .tfrecord "
                ".xml .json .yaml .yml .sav .dta .sas7bdat .rds .rdata .mat",
    "notebooks": ".ipynb .rmd .qmd",
    "design_and_art": ".psd .psb .ai .indd .idml .fig .sketch .xd .aep .prproj .kra .procreate .afdesign .afphoto "
                      ".clip .svg .eps .cdr .xcf",
    "3d_and_cad": ".blend .ma .mb .max .c4d .hip .ztl .spp .sbs .fbx .obj .gltf .glb .stl .dae .usd .usda .usdc .usdz "
                  ".abc .ply .skp .dwg .dxf .sldprt .sldasm .slddrw .f3d .ipt .iam .3dm .fcstd .step .stp .iges .igs",
    "game_assets": ".unity .prefab .mat .anim .controller .uasset .umap .tscn .tres .unitypackage .pak",
    "images": ".png .jpg .jpeg .gif .webp .tif .tiff .bmp .heic .heif .raw .cr2 .cr3 .nef .arw .dng .exr .hdr .tga",
    "video": ".mp4 .mov .m4v .avi .mkv .webm .wmv .flv .mts .m2ts .mxf .braw .r3d",
    "audio": ".wav .mp3 .m4a .aac .flac .ogg .aif .aiff .wma .opus .mid .midi .als .logicx .flp .ptx .rpp",
    "logs": ".log .har .trace .evtx",
    "archives": ".zip .tar .gz .tgz .bz2 .xz .7z .rar .zst",
    "disk_images_and_vms": ".dmg .iso .img .vmdk .vdi .vhd .vhdx .qcow2 .ova .ovf .sparseimage .sparsebundle",
}
EXT_CATEGORY = {}
for _cat, _exts in CATEGORIES.items():
    for _e in _exts.split():
        EXT_CATEGORY[_e] = _cat

# How each category is usually sold, and which October tool measures it in depth.
CATEGORY_INFO = {
    "source_code": ("Code and commit history for coding models", "measure-code"),
    "documents": ("Internal docs, specs, contracts and reports", "measure-data"),
    "spreadsheets": ("Business operations, finance and planning data", "measure-data"),
    "presentations": ("Decks: strategy, sales and reviews", "measure-data"),
    "email_archives": ("Email: how work was negotiated and decided", "measure-data"),
    "databases": ("Production or analytics databases and backups", "measure-data"),
    "datasets": ("Structured records, exports and telemetry", "measure-data"),
    "notebooks": ("Analysis and ML notebooks", "measure-code"),
    "design_and_art": ("Editable design files", "measure-art"),
    "3d_and_cad": ("3D models, scenes and CAD", "measure-art"),
    "game_assets": ("Game engine scenes and assets", "measure-art"),
    "images": ("Photos, renders and screenshots", "measure-art"),
    "video": ("Video footage and edits", "measure-art"),
    "audio": ("Audio, music projects and recordings", "measure-art"),
    "logs": ("Logs and traces from real systems", "measure-data"),
    "archives": ("Compressed archives (contents not opened)", None),
    "disk_images_and_vms": ("Disk images and virtual machines (contents not opened)", None),
}
LABELS = {
    "source_code": "Source code", "documents": "Documents", "spreadsheets": "Spreadsheets",
    "presentations": "Presentations", "email_archives": "Email archives", "databases": "Databases",
    "datasets": "Datasets and exports", "notebooks": "Notebooks", "design_and_art": "Design files",
    "3d_and_cad": "3D and CAD", "game_assets": "Game assets", "images": "Images", "video": "Video",
    "audio": "Audio", "logs": "Logs", "archives": "Archives", "disk_images_and_vms": "Disk images and VMs",
}

# Project roots: a marker file in a folder means "a project lives here".
PROJECT_MARKERS = {
    "package.json": "JavaScript / TypeScript", "pyproject.toml": "Python", "setup.py": "Python",
    "requirements.txt": "Python", "Cargo.toml": "Rust", "go.mod": "Go", "pom.xml": "Java / Kotlin",
    "build.gradle": "Java / Kotlin / Android", "build.gradle.kts": "Java / Kotlin / Android",
    "Gemfile": "Ruby", "composer.json": "PHP", "pubspec.yaml": "Flutter / Dart", "Package.swift": "Swift",
    "CMakeLists.txt": "C / C++", "mix.exs": "Elixir", "project.godot": "Godot game",
}
PROJECT_SUFFIXES = {".xcodeproj": "Xcode (iOS / macOS)", ".uproject": "Unreal game", ".sln": ".NET / C#",
                    ".csproj": ".NET / C#"}

# Folders never walked: dependencies, caches, build output, OS internals.
SKIP_DIRS = {
    "node_modules", ".venv", "venv", "env", "site-packages", "__pycache__", ".tox", ".mypy_cache",
    ".pytest_cache", ".gradle", "Pods", "DerivedData", ".next", ".nuxt", ".turbo", ".parcel-cache",
    "bower_components", "Caches", "$RECYCLE.BIN", "System Volume Information",
}
HOME_ONLY_SKIPS = {"Library", "AppData"}  # app internals under the home folder; probed separately
SKIP_DIR_SUFFIXES = (".app", ".framework", ".bundle", ".photoslibrary", ".musiclibrary", ".xcassets")
SYSTEM_ROOTS = {"/System", "/private", "/usr", "/bin", "/sbin", "/dev", "/proc", "/sys", "/etc", "/var",
                "/opt", "/Applications", "/Library", "C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)"}

# Export packages recognised by their file layout (folder names are read, never written).
def detect_export(dirname: str, files: set) -> str | None:
    if "channels.json" in files and "users.json" in files:
        return "Slack workspace export"
    if "integration_logs.json" in files and "channels.json" in files:
        return "Slack workspace export"
    if dirname.lower() == "takeout" or "archive_browser.html" in files:
        return "Google Takeout"
    if "account" in files and "messages" in files and "servers" in files:
        return "Discord data package"
    if any(f.lower().startswith("whatsapp chat") for f in files):
        return "WhatsApp chat export"
    if "result.json" in files and any(f.startswith("chats") for f in files):
        return "Telegram export"
    if "conversations.json" in files and "chat.html" in files:
        return "ChatGPT export"
    return None


NOTION_EXPORT_RE = re.compile(r" [0-9a-f]{32}(\.md|\.csv)?$")

# Work apps and sync clients. Presence tells you which accounts to export next.
APP_SOURCES = {
    "Slack": ("chat", "Export the workspace (Admin > Settings > Import/Export), then measure-data"),
    "Discord": ("chat", "Export servers with an exporter, then measure-data"),
    "Microsoft Teams": ("chat", "Export with Microsoft Purview / eDiscovery, then measure-data"),
    "Zoom": ("meetings", "Download cloud recordings and transcripts"),
    "Notion": ("docs", "Export workspace as Markdown & CSV, then measure-data"),
    "Linear": ("tickets", "Export issues (Settings > Import/Export), then measure-data"),
    "Jira": ("tickets", "Export issues and comments, then measure-data"),
    "Confluence": ("docs", "Export spaces, then measure-data"),
    "Figma": ("design", "Download .fig files, then measure-art"),
    "Microsoft Outlook": ("email", "Export mailboxes to .pst / .olm, then measure-data"),
    "Thunderbird": ("email", "Mail is stored locally as mbox; run measure-data on the profile"),
    "Mail": ("email", "Apple Mail stores messages locally; export mailboxes to mbox"),
    "Docker": ("databases", "Dump databases in containers and volumes, then measure-data"),
    "Postgres": ("databases", "pg_dump each database, then measure-data"),
    "MySQL Workbench": ("databases", "mysqldump each database, then measure-data"),
    "TablePlus": ("databases", "Saved connections point at databases worth dumping"),
    "DBeaver": ("databases", "Saved connections point at databases worth dumping"),
    "Unity Hub": ("game", "Unity projects: measure-art and measure-code"),
    "Unreal Engine": ("game", "Unreal projects: measure-art and measure-code"),
    "Blender": ("3d", "Blender scenes: measure-art"),
    "Adobe": ("design", "Creative Cloud files: measure-art"),
    "GitHub Desktop": ("code", "Cloned repos: measure-code"),
    "Xcode": ("code", "Apps: measure-code"),
    "Android Studio": ("code", "Apps: measure-code"),
    "Dropbox": ("sync", "Make folders available offline, then rescan"),
    "Google Drive": ("sync", "Make folders available offline, or use Google Takeout"),
    "OneDrive": ("sync", "Make folders available offline, then rescan"),
    "Box": ("sync", "Make folders available offline, then rescan"),
    "iCloud Drive": ("sync", "Turn off Optimize Storage or download folders, then rescan"),
}
APP_PATTERNS = {  # lowercase substrings of app bundles / install folders / app-data folders
    "Slack": ["slack"], "Discord": ["discord"], "Microsoft Teams": ["microsoft teams", "teams"],
    "Zoom": ["zoom.us", "zoom"], "Notion": ["notion"], "Linear": ["linear"], "Jira": ["jira"],
    "Confluence": ["confluence"], "Figma": ["figma"], "Microsoft Outlook": ["microsoft outlook", "outlook"],
    "Thunderbird": ["thunderbird"], "Docker": ["docker"], "Postgres": ["postgres", "postgresql"],
    "MySQL Workbench": ["mysqlworkbench", "mysql workbench"], "TablePlus": ["tableplus"], "DBeaver": ["dbeaver"],
    "Unity Hub": ["unity hub", "unityhub"], "Unreal Engine": ["epic games", "unreal"], "Blender": ["blender"],
    "Adobe": ["adobe"], "GitHub Desktop": ["github desktop"], "Xcode": ["xcode"],
    "Android Studio": ["android studio"], "Dropbox": ["dropbox"], "Google Drive": ["google drive", "googledrive"],
    "OneDrive": ["onedrive"], "Box": ["box sync", "box drive"],
}

SIZE_BANDS = [(1 << 20, "<1 MB"), (100 << 20, "1-100 MB"), (1 << 30, "100 MB-1 GB"), (10 << 30, "1-10 GB")]


def size_band(n: int) -> str:
    for lim, name in SIZE_BANDS:
        if n < lim:
            return name
    return ">10 GB"


def ext_of(name: str) -> str:
    low = name.lower()
    if low.endswith(".sql.gz"):
        return ".sql.gz"
    i = low.rfind(".")
    return low[i:] if i > 0 else ""


def year_of(ts: float) -> str | None:
    try:
        y = dt.datetime.fromtimestamp(ts, dt.timezone.utc).year
    except (OverflowError, OSError, ValueError):
        return None
    return str(y) if 1985 <= y <= dt.datetime.now().year + 1 else None


def is_placeholder(st: os.stat_result) -> bool:
    """Cloud-only file: has a size but no blocks on disk (iCloud, Dropbox, OneDrive, Drive)."""
    blocks = getattr(st, "st_blocks", None)
    if blocks is not None and st.st_size > 0 and blocks == 0:
        return True
    flags = getattr(st, "st_file_attributes", 0)  # Windows: FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS / OFFLINE
    return bool(flags & (0x00400000 | 0x00001000))


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n:,} {word if n == 1 else (many or word + 's')}"


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:,.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"


# --------------------------------------------------------------------------------------
# Walk
# --------------------------------------------------------------------------------------
class Scan:
    def __init__(self, cutoff: dt.date | None, max_files: int | None, detector=None):
        self.detector = detector
        self.mail_files = None   # set to a list when --discover-tools runs; paths stay in memory only
        self.cutoff_ts = (dt.datetime(cutoff.year, cutoff.month, cutoff.day, tzinfo=dt.timezone.utc).timestamp()
                          if cutoff else None)
        self.max_files = max_files
        self.files = 0
        self.bytes = 0
        self.uncategorised_files = 0
        self.uncategorised_bytes = 0
        self.placeholders = 0
        self.placeholder_bytes = 0
        self.unreadable_dirs = 0
        self.skipped_dirs = 0
        self.truncated = False
        self.cat = defaultdict(lambda: {"files": 0, "bytes": 0, "pre_cutoff_files": 0, "by_year": Counter(),
                                        "by_size": Counter(), "ext": Counter()})
        self.years = Counter()
        self.first_ts = None
        self.last_ts = None
        self.git = {"repos": 0, "bytes": 0, "with_remote": 0, "without_remote": 0, "reflog_entries": 0,
                    "last_activity_by_year": Counter(), "first_activity_by_year": Counter(), "bare_or_mirror": 0}
        self.projects = Counter()
        self.exports = Counter()
        self.notion_like_dirs = 0
        self.started = time.time()
        self.home = Path.home()

    # --- git -------------------------------------------------------------------------
    def add_git(self, gitdir: Path, bare: bool = False):
        g = self.git
        g["repos"] += 1
        if bare:
            g["bare_or_mirror"] += 1
        try:
            cfg = (gitdir / "config").read_text(errors="ignore")
            if "[remote " in cfg:
                g["with_remote"] += 1
            else:
                g["without_remote"] += 1
        except OSError:
            g["without_remote"] += 1
        head_log = gitdir / "logs" / "HEAD"
        try:
            st = head_log.stat()
            y = year_of(st.st_mtime)
            if y:
                g["last_activity_by_year"][y] += 1
            with open(head_log, "rb") as fh:
                first = fh.readline()
                n = 1 + sum(1 for _ in fh)
            g["reflog_entries"] += n
            m = re.search(rb"> (\d{9,11}) [+-]\d{4}\t", first)
            if m:
                y = year_of(int(m.group(1)))
                if y:
                    g["first_activity_by_year"][y] += 1
        except OSError:
            pass
        size = 0
        for dp, _dn, fn in os.walk(gitdir):
            for f in fn:
                try:
                    size += os.lstat(os.path.join(dp, f)).st_size
                except OSError:
                    pass
        g["bytes"] += size

    # --- files -----------------------------------------------------------------------
    def add_file(self, name: str, st: os.stat_result):
        self.files += 1
        if is_placeholder(st):
            self.placeholders += 1
            self.placeholder_bytes += st.st_size
            return
        size = st.st_size
        self.bytes += size
        ts = st.st_mtime
        y = year_of(ts)
        if y:
            self.years[y] += 1
            self.first_ts = ts if self.first_ts is None else min(self.first_ts, ts)
            self.last_ts = ts if self.last_ts is None else max(self.last_ts, ts)
        e = ext_of(name)
        cat = EXT_CATEGORY.get(e)
        if cat is None:
            self.uncategorised_files += 1
            self.uncategorised_bytes += size
            return
        c = self.cat[cat]
        c["files"] += 1
        c["bytes"] += size
        c["ext"][e] += 1
        c["by_size"][size_band(size)] += 1
        if y:
            c["by_year"][y] += 1
        if self.cutoff_ts and ts < self.cutoff_ts:
            c["pre_cutoff_files"] += 1

    def walk(self, root: Path):
        stack = [root]
        last_print = time.time()
        while stack:
            d = stack.pop()
            if str(d) in SYSTEM_ROOTS and d != root:
                self.skipped_dirs += 1
                continue
            try:
                entries = list(os.scandir(d))
            except OSError:
                self.unreadable_dirs += 1
                continue
            names = {e.name for e in entries}
            det = self.detector
            if det:
                det.folder(d.name, names)
                if d.name in APP_DATA_PARENTS:
                    for e in entries:
                        if e.is_dir(follow_symlinks=False):
                            det.app_data_child(d.name, e.name)
            # project / export / git detection for this folder (names stay in memory only)
            for marker, kind in PROJECT_MARKERS.items():
                if marker in names:
                    self.projects[kind] += 1
                    break
            exp = detect_export(d.name, names)
            if exp:
                self.exports[exp] += 1
            if sum(1 for n in names if NOTION_EXPORT_RE.search(n)) >= 3:
                self.notion_like_dirs += 1
            if "HEAD" in names and "objects" in names and "refs" in names and d.name != ".git":
                self.add_git(d, bare=True)
                continue
            for e in entries:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        n = e.name
                        if n == ".git":
                            if det:
                                det.hidden_folder(n)
                            self.add_git(Path(e.path))
                            continue
                        low = n.lower()
                        for suf, kind in PROJECT_SUFFIXES.items():
                            if low.endswith(suf):
                                self.projects[kind] += 1
                        if low.endswith(".sparsebundle"):
                            self.add_file(n, e.stat(follow_symlinks=False))
                            continue
                        if (n in SKIP_DIRS or low.endswith(SKIP_DIR_SUFFIXES) or n.startswith(".")
                                or (n in HOME_ONLY_SKIPS and d == self.home)):
                            self.skipped_dirs += 1
                            if det:
                                det.hidden_folder(n)
                            continue
                        stack.append(Path(e.path))
                    elif e.is_file(follow_symlinks=False):
                        low = e.name.lower()
                        for suf, kind in PROJECT_SUFFIXES.items():
                            if low.endswith(suf):
                                self.projects[kind] += 1
                        if low == "projectversion.txt" and d.name == "ProjectSettings":
                            self.projects["Unity game"] += 1
                        st = e.stat(follow_symlinks=False)
                        self.add_file(e.name, st)
                        if det:
                            det.file(e.name, e.path, is_placeholder(st))
                        if self.mail_files is not None and low.endswith(MAIL_FILE_EXTS) and not is_placeholder(st):
                            self.mail_files.append(Path(e.path))
                        if self.max_files and self.files >= self.max_files:
                            self.truncated = True
                            return
                except OSError:
                    continue
            if time.time() - last_print > 10:
                last_print = time.time()
                print(f"  ... {self.files:,} files, {human(self.bytes)} so far", file=sys.stderr)


# --------------------------------------------------------------------------------------
# Apps, sync folders and local mail stores (presence and counts only)
# --------------------------------------------------------------------------------------
def app_dirs() -> list[Path]:
    home = Path.home()
    sysname = platform.system()
    if sysname == "Darwin":
        return [Path("/Applications"), home / "Applications", home / "Library" / "Application Support",
                home / "Library" / "Containers", home / "Library" / "Group Containers", home / "Library" / "CloudStorage"]
    if sysname == "Windows":
        env = os.environ
        return [Path(p) for p in (env.get("ProgramFiles", ""), env.get("ProgramFiles(x86)", ""),
                                  env.get("LOCALAPPDATA", ""), env.get("APPDATA", ""),
                                  os.path.join(env.get("LOCALAPPDATA", ""), "Programs")) if p]
    return [home / ".config", home / ".local" / "share", Path("/usr/share/applications"), Path("/opt"),
            home / ".var" / "app", Path("/snap")]


MAIL_FILE_EXTS = (".mbox", ".mbx", ".eml", ".pst", ".ost")

# Folders that hold per-app data folders, for copied user profiles found during the walk.
APP_DATA_PARENTS = {"Application Support", "Containers", "Group Containers", "Roaming", "Local"}


def app_data_roots() -> list[Path]:
    """Where desktop apps keep their data (message and meeting caches live here)."""
    home = Path.home()
    sysname = platform.system()
    if sysname == "Darwin":
        lib = home / "Library"
        return [lib / "Application Support", lib / "Containers", lib / "Group Containers"]
    if sysname == "Windows":
        return [Path(p) for p in (os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", "")) if p]
    return [home / ".config", home / ".local" / "share", home / ".var" / "app"]


def detect_apps() -> dict:
    found = set()
    names = []
    for d in app_dirs():
        try:
            names.extend(e.name.lower() for e in os.scandir(d))
        except OSError:
            continue
    home = Path.home()
    for n in ("Dropbox", "Google Drive", "OneDrive", "Box", "iCloud Drive (Archive)"):
        if (home / n).exists():
            names.append(n.lower())
    if (home / "Library" / "Mobile Documents" / "com~apple~CloudDocs").exists():
        found.add("iCloud Drive")
    for app, pats in APP_PATTERNS.items():
        for n in names:
            if any(p == n or n.startswith(p) or f"{p}." in n or f".{p}" in n or n.endswith(p) or f" {p}" in n
                   for p in pats):
                found.add(app)
                break
    return {a: {"type": APP_SOURCES[a][0], "next_step": APP_SOURCES[a][1]} for a in sorted(found)}


def count_local_mail() -> dict:
    """Message counts in local mail stores. Files are counted by extension, never opened."""
    home = Path.home()
    stores = {
        "Apple Mail": home / "Library" / "Mail",
        "Thunderbird": home / "Library" / "Thunderbird" if platform.system() == "Darwin" else home / ".thunderbird",
        "Outlook (Mac)": home / "Library" / "Group Containers" / "UBF8T346G9.Office" / "Outlook",
        "Outlook (Windows)": Path(os.environ.get("LOCALAPPDATA", "/nonexistent")) / "Microsoft" / "Outlook",
    }
    out = {}
    for name, root in stores.items():
        if not root.exists():
            continue
        msgs = byts = 0
        try:
            for dp, _dn, fn in os.walk(root):
                for f in fn:
                    low = f.lower()
                    if low.endswith((".emlx", ".eml", ".pst", ".ost", ".olm", ".olk15message", ".olk16message")) or (
                            name == "Thunderbird" and "." not in f and not low.startswith(("msgfilter", "popstate"))):
                        msgs += 1
                        try:
                            byts += os.lstat(os.path.join(dp, f)).st_size
                        except OSError:
                            pass
        except OSError:
            continue
        if msgs:
            out[name] = {"files": msgs, "bytes": byts}
    return out


def volume_info(root: Path) -> dict:
    try:
        st = os.statvfs(root) if hasattr(os, "statvfs") else None
        if st:
            total = st.f_blocks * st.f_frsize
            free = st.f_bavail * st.f_frsize
            return {"capacity_bytes": total, "used_bytes": total - free}
    except OSError:
        pass
    try:
        import shutil
        u = shutil.disk_usage(root)
        return {"capacity_bytes": u.total, "used_bytes": u.used}
    except OSError:
        return {}


# --------------------------------------------------------------------------------------
# Scoring and output
# --------------------------------------------------------------------------------------
HIGH_VALUE = ["source_code", "email_archives", "databases", "datasets", "design_and_art", "3d_and_cad",
              "game_assets", "spreadsheets", "documents", "notebooks", "logs", "presentations"]


def tools_block(scan: Scan, app_data_checked: bool, discovery: dict | None = None) -> dict:
    det = scan.detector
    if det is None:
        return {"tools_detection": {"status": "tool list not found"}, "tools_detected": [],
                "tools_not_detected_by_category": {}}
    found = det.results()
    if discovery and discovery.get("result"):
        found += discovery["result"]["browser"] + discovery["result"]["mail"]
    doc = det.doc
    return {
        "tools_detection": {
            "status": "done", "list": "measure-data docs/tools.json (vendored)", "list_schema": doc.get("schema"),
            "tools_on_list": len(doc["tools"]),
            "tools_with_local_signals": sum(1 for t in doc["tools"] if t.get("local_signals")),
            "peeked_inside_files": det.peek, "app_data_checked": app_data_checked,
            "note": "disk: evidence = matching files or folders; browser: visits; mail: emails."
                    " Names, paths, URLs and addresses are never written",
        },
        "tools_detected": found,
        "tools_not_detected_by_category": tool_signals.not_detected(doc, [t["tool"] for t in found]),
        "discover_tools": (discovery or {}).get("status", "not_asked"),
        "discover_tools_detail": (discovery or {}).get("detail", {}),
    }


def build(scan: Scan, roots: list[Path], label: str, tags: list[str], cutoff: dt.date | None,
          apps: dict, mail: dict, include_system: bool, app_data_checked: bool = False,
          discovery: dict | None = None) -> dict:
    cats = {}
    for k in CATEGORIES:
        c = scan.cat.get(k)
        if not c or not c["files"]:
            continue
        cats[k] = {
            "label": LABELS[k], "files": c["files"], "bytes": c["bytes"],
            "pre_cutoff_files": c["pre_cutoff_files"] if cutoff else None,
            "by_year": dict(sorted(c["by_year"].items())), "by_size": dict(c["by_size"]),
            "top_extensions": dict(c["ext"].most_common(8)),
            "what_buyers_use_it_for": CATEGORY_INFO[k][0], "measure_next_with": CATEGORY_INFO[k][1],
        }
    g = scan.git
    git = {k: (dict(sorted(v.items())) if isinstance(v, Counter) else v) for k, v in g.items()}

    # next steps, most valuable first
    steps = []
    if g["repos"]:
        steps.append({"tool": "measure-code", "why": plural(g["repos"], "git repository", "git repositories")
                      + f" ({g['without_remote']:,} only on this machine)"})
    if mail or "email_archives" in cats or scan.exports:
        n = sum(m["files"] for m in mail.values()) + cats.get("email_archives", {}).get("files", 0)
        bits = []
        if n:
            bits.append(f"{n:,} local mail files")
        if scan.exports:
            bits.append(f"{sum(scan.exports.values()):,} chat or account exports")
        steps.append({"tool": "measure-data", "why": ", ".join(bits) or "mail and exports"})
    data_files = sum(cats.get(k, {}).get("files", 0) for k in ("databases", "datasets", "spreadsheets", "documents", "logs"))
    if data_files:
        steps.append({"tool": "measure-data", "why": f"{data_files:,} documents, spreadsheets, databases and datasets"})
    art_files = sum(cats.get(k, {}).get("files", 0) for k in ("design_and_art", "3d_and_cad", "game_assets"))
    if art_files:
        steps.append({"tool": "measure-art", "why": f"{art_files:,} design, 3D, CAD and game files"})
    for app, info in apps.items():
        if info["type"] in ("chat", "docs", "tickets", "email", "databases", "meetings"):
            steps.append({"tool": "export", "why": f"{app} is installed: {info['next_step']}"})
    tb = tools_block(scan, app_data_checked, discovery)
    if tb["tools_detected"]:
        n_tools = len({t["tool"] for t in tb["tools_detected"]})
        steps.append({"tool": "tools", "why": plural(n_tools, "tool") + " detected;"
                      " follow each one's next step in Tools detected, then ask which other tools the company uses"})
    if scan.placeholders:
        steps.append({"tool": "rescan", "why": f"{scan.placeholders:,} cloud-only files ({human(scan.placeholder_bytes)})"
                      " were not counted; make them available offline and run again"})

    # simple signal of how promising this machine is
    signal_bytes = sum(cats.get(k, {}).get("bytes", 0) for k in HIGH_VALUE) + g["bytes"]
    signal_kinds = sum(1 for k in HIGH_VALUE if cats.get(k, {}).get("files", 0) >= 50) + (1 if g["repos"] else 0) \
        + (1 if mail else 0) + (1 if scan.exports else 0)
    verdict = "worth a closer look" if (g["repos"] >= 3 or signal_kinds >= 3 or signal_bytes > (5 << 30)) else \
        "some data" if signal_kinds >= 1 else "little sellable data found"

    return {
        "schema": SCHEMA, "kind": "disk", "tool": TOOL, "tool_version": VERSION,
        "measured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "label": label, "tags": tags, "cutoff": cutoff.isoformat() if cutoff else None,
        "machine": {"os": platform.system(), "include_system_data": include_system},
        "verdict": verdict,
        "totals": {
            "roots": len(roots), "files_scanned": scan.files, "bytes_scanned": scan.bytes,
            "categorised_files": sum(c["files"] for c in cats.values()),
            "categorised_bytes": sum(c["bytes"] for c in cats.values()),
            "uncategorised_files": scan.uncategorised_files, "uncategorised_bytes": scan.uncategorised_bytes,
            "cloud_placeholders_not_read": scan.placeholders, "cloud_placeholder_bytes": scan.placeholder_bytes,
            "skipped_dirs": scan.skipped_dirs, "unreadable_dirs": scan.unreadable_dirs,
            "truncated_at_max_files": scan.truncated, "seconds": round(time.time() - scan.started, 1),
        },
        "volumes": [volume_info(r) for r in roots],
        "span": {"first": dt.datetime.fromtimestamp(scan.first_ts, dt.timezone.utc).date().isoformat() if scan.first_ts else None,
                 "last": dt.datetime.fromtimestamp(scan.last_ts, dt.timezone.utc).date().isoformat() if scan.last_ts else None},
        "by_year": dict(sorted(scan.years.items())),
        "categories": dict(sorted(cats.items(), key=lambda kv: -kv[1]["bytes"])),
        "git": git,
        "projects": dict(scan.projects.most_common()),
        "exports_found": dict(scan.exports.most_common()),
        "notion_like_export_folders": scan.notion_like_dirs,
        "local_mail": mail,
        "apps_and_sync": apps,
        **tb,
        "tools_owner_reported": {"status": "not_asked", "tools": [], "unlisted_count": 0},
        "next_steps": steps,
        "privacy": {"names": "not emitted", "paths": "not emitted", "content": "never opened",
                    "remotes": "presence only, URLs not read into output"},
    }


def tools_report(d: dict) -> list:
    td = d.get("tools_detection", {})
    if td.get("status") != "done":
        return ["- Tool list not found (docs/tools.json); detection skipped"]
    L = [f"Matched against the {td['tools_on_list']:,} tools buyers ask about ({td['tools_with_local_signals']:,} of"
         " them leave traces on disk). Counts only: no names, paths, URLs or addresses.", ""]
    if d["tools_detected"]:
        L += ["| tool | category | found via | evidence | years | next step |", "|---|---|---|---|---|---|"]
        for t in d["tools_detected"]:
            if t["source"] == "disk":
                ev, yrs = plural(t["evidence"], "file or folder", "files or folders"), "-"
            else:
                n = t.get("visits", t.get("emails", 0))
                ev = plural(n, "visit") if "visits" in t else plural(n, "email")
                yrs = (f"{t['first_year']}" if t["first_year"] == t["last_year"] else
                       f"{t['first_year']}-{t['last_year']}") if t.get("first_year") else "-"
            L.append(f"| {t['tool']} | {t['category']} | {t['source']} | {ev} | {yrs} | {t['next_step']} |")
    else:
        L.append("- No tools detected")
    st = d.get("discover_tools", "not_asked")
    L += ["", {"not_asked": "Browser history and mail headers were not checked (opt-in: --discover-tools).",
               "declined": "The owner declined browser-history and mail-header discovery.",
               "done": "Browser history and mail headers were checked (visits and emails per tool only).",
               "partly_not_permitted": "Browser history and mail headers were checked; some stores were not"
                                       " permitted (macOS Full Disk Access) and were skipped.",
               "not_permitted": "Browser history and mail headers could not be read: not permitted"
                                " (macOS Full Disk Access)."}.get(st, f"Discovery: {st}.")]
    nd = d.get("tools_not_detected_by_category") or {}
    if nd:
        L += ["", "Not detected (cloud-only tools leave no trace on disk, so ask the owner): "
              + ", ".join(f"{c} {len(v)}" for c, v in nd.items())]
    return L


def owner_report(d: dict) -> list:
    o = d.get("tools_owner_reported") or {}
    st = o.get("status", "not_asked")
    if st == "not_asked":
        return ["- Not asked yet. The agent shows the categories above and asks which of these tools the company also uses."]
    if st == "declined":
        return ["- The owner chose not to answer."]
    L = ["Named by the owner when asked (kept apart from the detected tools above):", ""]
    if o.get("tools"):
        L += ["| tool | category | next step | also detected |", "|---|---|---|---|"]
        L += [f"| {t['tool']} | {t['category']} | {t['next_step']} | {'yes' if t.get('also_detected') else 'no'} |"
              for t in o["tools"]]
    else:
        L.append("- None of the listed tools")
    if o.get("unlisted_count"):
        L += ["", f"- Plus {o['unlisted_count']:,} tool(s) not on the list (names not recorded)"]
    return L


def report(d: dict) -> str:
    t = d["totals"]
    L = [f"# Data manifest: {d['label']}", "",
         f"Measured {d['measured_at'][:10]} with {TOOL} {VERSION}. Counts only: no file names, paths or content.", "",
         "## 1. Headline", "",
         f"- **Verdict: {d['verdict']}**",
         f"- {t['files_scanned']:,} files scanned ({human(t['bytes_scanned'])}) across {t['roots']} root(s)"
         f" in {t['seconds']:.0f}s",
         f"- {t['categorised_files']:,} files ({human(t['categorised_bytes'])}) fall into data types buyers ask for"]
    if d["git"]["repos"]:
        g = d["git"]
        L.append(f"- {plural(g['repos'], 'git repository', 'git repositories')} ({human(g['bytes'])} of history),"
                 f" {g['without_remote']:,} with no remote (they may exist nowhere else)")
    if d["span"]["first"]:
        L.append(f"- File dates {d['span']['first']} to {d['span']['last']}")
    if t["cloud_placeholders_not_read"]:
        L.append(f"- {t['cloud_placeholders_not_read']:,} cloud-only files ({human(t['cloud_placeholder_bytes'])})"
                 " were not downloaded or counted")
    if t["truncated_at_max_files"]:
        L.append("- Stopped early at --max-files; totals are partial")
    L += ["", "## 2. What data is here", "",
          "| data type | files | size | used for | measure next with |", "|---|---|---|---|---|"]
    for k, c in d["categories"].items():
        L.append(f"| {c['label']} | {c['files']:,} | {human(c['bytes'])} | {c['what_buyers_use_it_for']} |"
                 f" {c['measure_next_with'] or '-'} |")
    if d["cutoff"]:
        L += ["", f"Files last modified before {d['cutoff']} (older data is usually worth more, because it predates"
              " AI-generated content):", ""]
        for k, c in d["categories"].items():
            if c["files"]:
                L.append(f"- {c['label']}: {c['pre_cutoff_files'] / c['files']:.0%}")
    L += ["", "## 3. Code and projects", ""]
    g = d["git"]
    if g["repos"]:
        L.append(f"- Git repositories: {g['repos']:,} ({g['with_remote']:,} with a remote, {g['without_remote']:,} local only,"
                 f" {g['bare_or_mirror']:,} bare or mirror)")
        if g["last_activity_by_year"]:
            L.append("- Last activity by year: " + ", ".join(f"{y} {n}" for y, n in g["last_activity_by_year"].items()))
    else:
        L.append("- No git repositories found")
    if d["projects"]:
        L.append("- Project folders: " + ", ".join(f"{k} {v:,}" for k, v in d["projects"].items()))
    L += ["", "## 4. Exports, mail and work apps", ""]
    if d["exports_found"]:
        L += [f"- {k}: {v:,}" for k, v in d["exports_found"].items()]
    if d["notion_like_export_folders"]:
        L.append(f"- Folders that look like Notion exports: {d['notion_like_export_folders']:,}")
    for k, m in d["local_mail"].items():
        L.append(f"- {k}: {m['files']:,} local mail files ({human(m['bytes'])})")
    if d["apps_and_sync"]:
        L += ["", "| app | holds | to get the data |", "|---|---|---|"]
        L += [f"| {a} | {i['type']} | {i['next_step']} |" for a, i in d["apps_and_sync"].items()]
    if not (d["exports_found"] or d["local_mail"] or d["apps_and_sync"]):
        L.append("- None found")
    L += ["", "## 5. Tools detected", ""]
    L += tools_report(d)
    L += ["", "## 6. Tools the owner reported", ""]
    L += owner_report(d)
    L += ["", "## 7. By year (all files, last modified)", ""]
    L += [f"- {y}: {n:,}" for y, n in d["by_year"].items()] or ["- none"]
    L += ["", "## 8. Next steps", ""]
    L += [f"{i}. **{s['tool']}**: {s['why']}" for i, s in enumerate(d["next_steps"], 1)] or ["Nothing to do."]
    L += ["", "Send `measure.json` and this report to whoever is valuing the data. They hold counts only.", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("roots", nargs="*", help="folders or drives to scan (default: your home folder)")
    ap.add_argument("--out", required=True, help="output folder (must be outside the roots' data you care about)")
    ap.add_argument("--label", default=None, help="name for this machine or collection, e.g. founder-laptop")
    ap.add_argument("--tag", action="append", default=[], help="K:V tag, repeatable")
    ap.add_argument("--cutoff", default="2025-01-01", help="report share of files older than this (YYYY-MM-DD)")
    ap.add_argument("--include-system-data", action="store_true",
                    help="also walk Library / AppData (slow; app caches are mostly noise)")
    ap.add_argument("--no-apps", action="store_true",
                    help="skip installed-app and local-mail checks (use when scanning someone else's drive)")
    ap.add_argument("--max-files", type=int, default=None, help="stop after this many files (quick look)")
    ap.add_argument("--no-tools", action="store_true", help="skip buyer-tool detection from docs/tools.json")
    ap.add_argument("--no-peek", action="store_true",
                    help="tool detection by names only: do not read zip member lists, CSV header lines or file heads")
    ap.add_argument("--discover-tools", action="store_true",
                    help="opt-in: also count visits to known tool domains in browser history and mail by sender"
                         " domain in local mail headers; asks for a yes at the terminal (or pass --yes)")
    ap.add_argument("--yes", action="store_true",
                    help="with --discover-tools: the user already agreed (for non-interactive runs)")
    ap.add_argument("--discover-declined", action="store_true",
                    help="record that the user declined tool discovery (discover_tools: declined)")
    ap.add_argument("--discover-home", default=None, help=argparse.SUPPRESS)      # tests: fake home folder
    ap.add_argument("--discover-layout", choices=("darwin", "windows", "linux"), default=None,
                    help=argparse.SUPPRESS)                                          # tests: OS folder layout
    ap.add_argument("--app-data-dir", action="append", default=[],
                    help="check this folder for desktop-app data instead of the OS defaults (repeatable;"
                         " works with --no-apps, e.g. a copied user profile)")
    a = ap.parse_args(argv)

    discovery = None
    if a.discover_declined and a.discover_tools:
        print("pass either --discover-tools or --discover-declined", file=sys.stderr)
        return 2
    if a.discover_declined:
        discovery = {"status": "declined"}
    elif a.discover_tools:
        if a.no_tools:
            print("--discover-tools needs the tool list; drop --no-tools", file=sys.stderr)
            return 2
        if a.yes:
            consent = True
        elif sys.stdin.isatty():
            consent = discover_tools.ask_consent()
        else:
            print("refusing --discover-tools: it reads browser history and mail headers and needs an explicit yes."
                  " Ask the user, then run again with --discover-tools --yes, or record a no with"
                  " --discover-declined.", file=sys.stderr)
            return 2
        discovery = {"status": "consented"} if consent else {"status": "declined"}

    roots = [Path(r).expanduser().resolve() for r in (a.roots or [str(Path.home())])]
    for r in roots:
        if not r.exists():
            print(f"root not found: {r}", file=sys.stderr)
            return 2
    out = Path(a.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    cutoff = dt.date.fromisoformat(a.cutoff) if a.cutoff else None
    if a.include_system_data:
        HOME_ONLY_SKIPS.clear()
    label = a.label or f"{platform.system().lower()}-disk"

    detector = None
    if not a.no_tools:
        doc = tool_signals.load_tools()
        if doc is None:
            print("tool list docs/tools.json not found; skipping tool detection", file=sys.stderr)
        else:
            detector = tool_signals.ToolDetector(doc, peek=not a.no_peek)
    scan = Scan(cutoff, a.max_files, detector)
    if discovery and discovery["status"] == "consented" and detector:
        scan.mail_files = []
    for r in roots:
        print(f"scanning root {roots.index(r) + 1} of {len(roots)} ...", file=sys.stderr)
        scan.walk(r)
        if scan.truncated:
            break
    apps, mail = {}, {}
    if not a.no_apps:
        print("checking installed apps and local mail ...", file=sys.stderr)
        apps = detect_apps()
        mail = count_local_mail()
        if "Apple Mail" in mail:
            apps["Mail"] = {"type": APP_SOURCES["Mail"][0], "next_step": APP_SOURCES["Mail"][1]}
    app_data_checked = False
    if detector and (a.app_data_dir or not a.no_apps):
        detector.scan_app_data([Path(p).expanduser() for p in a.app_data_dir] or app_data_roots())
        app_data_checked = True
    if discovery and discovery["status"] == "consented":
        print("discovering tools from browser history and mail headers ...", file=sys.stderr)
        res = discover_tools.discover(detector.doc, a.discover_home and Path(a.discover_home).expanduser(),
                                      a.discover_layout, scan.mail_files or [])
        st = res["status"]
        found_any = any(v in ("read", "partly_read") for v in st["browsers"].values()) or \
            any(v in ("read", "partly_read") for v in st["mail"].values() if isinstance(v, str)) or \
            any(st["mail"]["mail files on the scanned roots"][k] for k in ("mbox_read", "eml_read"))
        status = ("partly_not_permitted" if found_any else "not_permitted") if res["not_permitted"] else "done"
        discovery = {"status": status, "detail": st, "result": res}
    d = build(scan, roots, label, a.tag, cutoff, apps, mail, a.include_system_data, app_data_checked, discovery)
    (out / "measure.json").write_text(json.dumps(d, indent=2) + "\n")
    (out / "report.md").write_text(report(d))
    print(f"done: {d['totals']['files_scanned']:,} files, verdict: {d['verdict']}", file=sys.stderr)
    print(f"wrote {out / 'measure.json'} and {out / 'report.md'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
