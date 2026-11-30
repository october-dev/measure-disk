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

Python 3.9+ standard library only. No network calls (the opt-in --vcs-cli runs the installed p4, svn or cm
clients, which talk to their own servers). Read-only.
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
import names  # noqa: E402
import hashlib  # noqa: E402
import studio_signals  # noqa: E402
import tool_signals  # noqa: E402

TOOL = "measure-disk"
VERSION = "0.5.3"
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
    """Cloud-only file (iCloud, Dropbox, OneDrive, Drive): Windows marks it RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN or
    OFFLINE; macOS marks it dataless (SF_DATALESS). Elsewhere (cloud mounts on Linux) a size with no blocks on disk is
    taken as cloud-only. A sparse file on macOS (no blocks, not dataless) is not a placeholder: it holds 0 bytes."""
    flags = getattr(st, "st_file_attributes", 0) or 0
    if flags & (0x00400000 | 0x00040000 | 0x00001000):
        return True
    if sys.platform == "darwin" and hasattr(st, "st_flags"):
        return bool(st.st_flags & 0x40000000)
    blocks = getattr(st, "st_blocks", None)
    return blocks is not None and st.st_size > 0 and blocks == 0


def first_line(path: str) -> str:
    """The header line of a CSV, read in memory to recognise string tables. Never stored."""
    with open(path, "rb") as fh:
        return fh.read(4096).split(b"\n", 1)[0].decode("utf-8-sig", "replace")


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
    def __init__(self, cutoff: dt.date | None, max_files: int | None, detector=None, cutoff_early: dt.date | None = None,
                 peek: bool = True):
        self.detector = detector
        self.studio = studio_signals.StudioCounter()
        self.peek = peek
        self.vcs_paths = {"perforce": [], "svn": [], "plastic": []}   # in memory only, for the opt-in --vcs-cli counts
        self.early_ts = (dt.datetime(cutoff_early.year, cutoff_early.month, cutoff_early.day, tzinfo=dt.timezone.utc).timestamp()
                         if cutoff_early else None)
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
        self.cat = defaultdict(lambda: {"files": 0, "bytes": 0, "pre_cutoff_files": 0, "pre_chatgpt_files": 0, "by_year": Counter(),
                                        "by_size": Counter(), "ext": Counter()})
        self.years = Counter()
        self.first_ts = None
        self.last_ts = None
        self.git = {"repos": 0, "bytes": 0, "with_remote": 0, "without_remote": 0, "reflog_entries": 0,
                    "last_activity_by_year": Counter(), "first_activity_by_year": Counter(), "bare_or_mirror": 0,
                    "shallow": 0}
        self.minutes = Counter()
        self.projects = Counter()
        self.exports = Counter()
        self.notion_like_dirs = 0
        self.seen_dirs = set()     # (device, inode) of folders walked: overlapping roots and bind mounts count once
        self.seen_links = set()    # (device, inode) of files with several hard links: each file's data counts once
        self.hardlink_dups = 0
        self.overlap_dirs = 0
        self.sparse_files = 0
        self.apparent_bytes = 0    # sizes as listed (sparse and compressed files may list more than they hold)
        self.undated_files = 0
        self.exclude = set()       # folders never scanned (the output folder when it sits inside a root)
        self.excluded_dirs = 0
        self.started = time.time()
        self.home = Path.home()

    # --- git -------------------------------------------------------------------------
    def add_git(self, gitdir: Path, bare: bool = False):
        g = self.git
        g["repos"] += 1
        if bare:
            g["bare_or_mirror"] += 1
        if (gitdir / "shallow").exists():  # a --depth clone: only part of the history is on this disk
            g["shallow"] += 1
        try:
            cfg = (gitdir / "config").read_text(encoding="utf-8", errors="ignore")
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
        if getattr(st, "st_nlink", 1) > 1 and getattr(st, "st_ino", 0):
            key = (st.st_dev, st.st_ino)
            if key in self.seen_links:
                self.hardlink_dups += 1
                return
            self.seen_links.add(key)
        self.files += 1
        if is_placeholder(st):
            self.placeholders += 1
            self.placeholder_bytes += st.st_size
            return
        size = st.st_size
        self.apparent_bytes += size
        blocks = getattr(st, "st_blocks", None)
        if blocks is not None and blocks * 512 < size - 4096:  # sparse (or compressed): count what it holds
            self.sparse_files += 1
            size = blocks * 512
        self.bytes += size
        ts = st.st_mtime
        y = year_of(ts)
        if y:
            self.years[y] += 1
            self.minutes[int(ts // 60)] += 1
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
        if not y:  # an unset or impossible time (1970, the far future) is undated, not "before the cutoff"
            c["undated_files"] = c.get("undated_files", 0) + 1
            self.undated_files += 1
            return
        if self.cutoff_ts and ts < self.cutoff_ts:
            c["pre_cutoff_files"] += 1
        if self.early_ts and ts < self.early_ts:
            c["pre_chatgpt_files"] += 1

    def walk(self, root: Path):
        stack = [root]
        last_print = time.time()
        while stack:
            d = stack.pop()
            if str(d) in SYSTEM_ROOTS and d != root:
                self.skipped_dirs += 1
                continue
            try:
                dst = os.stat(d)
                dkey = (dst.st_dev, dst.st_ino)
                if dst.st_ino and dkey in self.seen_dirs:
                    self.overlap_dirs += 1
                    continue
                self.seen_dirs.add(dkey)
            except OSError:
                pass
            try:
                entries = list(os.scandir(d))
            except OSError:
                self.unreadable_dirs += 1
                continue
            names = {e.name for e in entries}
            self.studio.folder(d.name, names)
            low_names = {n.lower() for n in names}
            for tool, marks in (("svn", {".svn"}), ("plastic", {".plastic"}), ("perforce", {".p4config", "p4config.txt"})):
                if low_names & marks and len(self.vcs_paths[tool]) < 50:
                    self.vcs_paths[tool].append(d)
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
                        if self.exclude and os.path.realpath(e.path) in self.exclude:
                            self.excluded_dirs += 1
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
                        self.studio.file(e.name, (lambda pth=e.path: first_line(pth)) if self.peek and not is_placeholder(st) else None)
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


# --------------------------------------------------------------------------------------
# Studio assessment: labels, cutoffs, restriction flags, version history, category status, VCS counts
# --------------------------------------------------------------------------------------
LABEL_VALUES = ("verified", "estimated", "self_reported", "unknown", "not_applicable")
CATEGORY_KEYS = ("source_control", "work_tracking", "design_knowledge", "builds_ci", "crash_reports", "profiling",
                 "telemetry", "qa_playtest", "art_source", "engine_content", "audio", "narrative_localisation",
                 "production_client", "communication", "player_support_community", "liveops_backend",
                 "business_systems", "servers_storage")
CATEGORY_STATUSES = ("inspected", "exists_inaccessible", "self_reported", "confirmed_not_used", "unknown")
STATUS_RANK = {s_: i for i, s_ in enumerate(reversed(CATEGORY_STATUSES))}
STATUS_LABEL = {"inspected": "verified", "exists_inaccessible": "unknown", "self_reported": "self_reported",
                "confirmed_not_used": "self_reported", "unknown": "unknown"}
FLAG_KEYS = ("client_owned", "platform_nda", "third_party_middleware", "player_personal_data", "staff_personal_data", "secrets")
OWNERSHIP = ("own", "client_owned", "unclear")
SYNC_APPS = ("Dropbox", "Google Drive", "OneDrive", "Box", "iCloud Drive")
VCS_CLI = {  # tool: (command, how a line is counted, what the count means). Read-only history queries.
    "perforce": (["p4", "changes", "-s", "submitted"], lambda ln: ln.startswith("Change "), "submitted_changes"),
    "svn": (["svn", "log", "--quiet", "--non-interactive"], lambda ln: re.match(r"^r\d+ ", ln) is not None, "revisions"),
    "plastic": (["cm", "find", "changeset", "--format={changesetid}", "--nototal"], lambda ln: ln.strip().isdigit(), "changesets"),
}


def lab(label: str, method: str | None = None, scope: str | None = None) -> dict:
    out = {"label": label}
    if method:
        out["method"] = method
    if scope:
        out["scope"] = scope
    return out


def flag(value=None, label="unknown", method=None, count=None) -> dict:
    out = {"value": value, "label": label}
    if method:
        out["method"] = method
    if count is not None:
        out["count"] = count
    return out


def parse_flags(items: list) -> dict:
    """--flag NAME or --flag NAME=yes|no, self-reported by the owner."""
    out = {}
    for it in items or []:
        name, _, val = it.partition("=")
        name, v = name.strip().lower(), val.strip().lower()
        if name not in FLAG_KEYS or v not in ("", "yes", "true", "no", "false"):
            raise ValueError(f"--flag takes NAME or NAME=yes|no with NAME one of {', '.join(FLAG_KEYS)}")
        out[name] = v in ("", "yes", "true")
    return out


def restrictions_block(studio: dict, ownership: str | None, flags: dict) -> dict:
    """Restriction flags (recorded, not ruled on). Unknown unless found on disk or reported by the owner."""
    f = {k: flag() for k in FLAG_KEYS}
    if studio.get("secret_like_files"):
        f["secrets"] = flag(True, "estimated", "credential-like file names (.env, keys, keystores, password vaults)",
                            studio["secret_like_files"])
    if studio.get("certification_docs"):
        f["platform_nda"] = flag(True, "estimated", "platform certification documents by file name", studio["certification_docs"])
    mw = sum(studio.get("audio_middleware", {}).values()) + studio.get("asset_store_packages", 0)
    if mw:
        f["third_party_middleware"] = flag(True, "estimated", "audio middleware projects and banks or Asset Store packages", mw)
    for k, v in (flags or {}).items():
        f[k] = flag(v, "self_reported")
    own = ownership or "own"
    if own == "client_owned":
        f["client_owned"] = flag(True, "self_reported")
    return {"ownership": own, "ownership_basis": "self_reported" if ownership else "default (the seller owns its data)",
            "flags": f}


def version_history_block(studio: dict, git_repos: int, apps: dict, shallow: int = 0) -> dict:
    v = studio.get("vcs", {})
    def vcs(n, where):
        return ({"status": "retained_not_exported", "label": "estimated", "method": f"{where} found; the history lives on the server"}
                if n else {"status": "not_applicable", "label": "not_applicable", "method": "none found on this disk"})
    sync = [a for a in SYNC_APPS if a in (apps or {})]
    return {
        "git": ({"status": "not_applicable", "label": "not_applicable", "method": "none found on this disk"} if not git_repos else
                {"status": "exported", "label": "verified", "method": "local repositories hold their full history"} if not shallow else
                {"status": "retained_not_exported", "label": "estimated",
                 "method": "every repository here is a shallow clone: only recent history is on this disk; the rest is on the remote"}
                if shallow >= git_repos else
                {"status": "exported", "label": "estimated",
                 "method": f"{shallow} of {git_repos} repositories are shallow clones holding part of their history; the rest hold it all"}),
        "perforce": vcs(v.get("perforce_workspaces", 0), "Perforce workspace settings"),
        "svn": vcs(v.get("svn_working_copies", 0), "SVN working copies"),
        "plastic": vcs(v.get("plastic_workspaces", 0), "Plastic workspaces"),
        "cloud_sync": ({"status": "retained_not_exported", "label": "estimated",
                        "method": "sync services keep earlier file versions online; ask the owner how far back"}
                       if sync else {"status": "unknown", "label": "unknown", "method": "no sync client checked or found"}),
        "local_files": {"status": "not_retained", "label": "estimated",
                        "method": "files on a disk hold their current version only, unless a backup tool keeps more"},
    }


def vcs_counts(scan: "Scan", requested: bool) -> dict:
    """Opt-in (--vcs-cli): read-only history counts from the p4, svn and cm clients, if installed. Each client talks to
    its own server with the user's existing login. Workspaces of one server would repeat the same history, so the
    largest count per tool is reported, not a sum."""
    if not requested:
        return {"status": "not_requested"}
    import shutil
    import subprocess
    out = {"status": "done"}
    for tool, (cmd, counts_line, unit) in VCS_CLI.items():
        paths = scan.vcs_paths[tool]
        r = {"workspaces_found": len(paths), "queried": 0, "status": "not_found", unit: None, "label": "unknown"}
        if paths and shutil.which(cmd[0]) is None:
            r["status"] = "cli_missing"
        elif paths:
            best, failed = None, 0
            env = {**os.environ, "P4CONFIG": os.environ.get("P4CONFIG", ".p4config"), "SVN_NONINTERACTIVE": "1"}
            for pth in paths[:20]:
                try:
                    res = subprocess.run(cmd, cwd=str(pth), capture_output=True, timeout=120, env=env, stdin=subprocess.DEVNULL)
                except (OSError, subprocess.TimeoutExpired):
                    failed += 1
                    continue
                if res.returncode != 0:
                    failed += 1
                    continue
                n = sum(1 for ln in res.stdout.decode("utf-8", "replace").splitlines() if counts_line(ln))
                r["queried"] += 1
                best = n if best is None else max(best, n)
            if best is not None:
                r.update(status="ok", label="verified", method=f"`{' '.join(cmd)}`, largest count across workspaces")
                r[unit] = best
            else:
                r["status"] = "failed"
        out[tool] = r
    return out


def parse_categories(items: list) -> dict:
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        k, v = k.strip(), v.strip()
        if k not in CATEGORY_KEYS or v not in CATEGORY_STATUSES:
            raise ValueError(f"--category takes KEY=STATUS with KEY one of {', '.join(CATEGORY_KEYS)} and STATUS one of "
                             f"{', '.join(CATEGORY_STATUSES)}")
        out[k] = v
    return out


def best_status(a: str, b: str) -> str:
    return a if STATUS_RANK[a] >= STATUS_RANK[b] else b


def tool_category(doc: dict, tool: str) -> str | None:
    m = (doc or {}).get("studio_category_map") or {}
    t = next((x for x in (doc or {}).get("tools", []) if x["tool"] == tool), None)
    if t is None:
        return None
    return (m.get("by_tool") or {}).get(tool) or (m.get("by_category") or {}).get(t["category"])


def category_status(d: dict, tools_doc: dict | None) -> dict:
    """Every studio data category with a status, from what this disk shows. Never drops a category."""
    cs = {k: {"status": "unknown", "evidence": "not established", "label": "unknown"} for k in CATEGORY_KEYS}

    def up(key, status, evidence):
        if key in cs and STATUS_RANK[status] > STATUS_RANK[cs[key]["status"]]:
            cs[key].update(status=status, evidence=evidence)

    cats = d.get("categories") or {}
    studio = d.get("studio") or {}
    files = lambda *ks: sum((cats.get(k) or {}).get("files", 0) for k in ks)  # noqa: E731
    found = studio_signals.categories_found(studio) if studio else {}
    if (d.get("git") or {}).get("repos"):
        found["source_control"] = found.get("source_control", 0) + d["git"]["repos"]
    if files("documents"):
        found["design_knowledge"] = files("documents")
    if files("design_and_art", "3d_and_cad"):
        found["art_source"] = files("design_and_art", "3d_and_cad")
    if files("game_assets") or any(k in (d.get("projects") or {}) for k in ("Unity game", "Unreal game", "Godot game")):
        found["engine_content"] = found.get("engine_content", 0) + files("game_assets")
    if files("audio"):
        found["audio"] = found.get("audio", 0) + files("audio")
    if files("email_archives") or d.get("exports_found") or d.get("local_mail"):
        found["communication"] = 1
    for k in found:
        up(k, "inspected", "files on this disk")
    if (d.get("totals") or {}).get("files_scanned"):
        up("servers_storage", "inspected", "this disk was scanned")
    for t in d.get("tools_detected") or []:
        k = tool_category(tools_doc, t["tool"])
        if k:
            up(k, "exists_inaccessible", "tool traces found; its data was not measured here")
    for t in (d.get("tools_owner_reported") or {}).get("tools") or []:
        k = tool_category(tools_doc, t["tool"])
        if k:
            up(k, "self_reported", "named by the owner")
    measured = {k for k, v in cs.items() if v["status"] == "inspected"}
    for k, st in (d.get("category_status_answers") or {}).items():
        up(k, st, {"exists_inaccessible": "exists, not accessible to this run", "self_reported": "reported by the owner",
                   "confirmed_not_used": "owner confirmed it is not used"}.get(st, "owner answer"))
    for k, v in cs.items():
        v["label"] = STATUS_LABEL[v["status"]]
        if v["status"] == "inspected" and k not in measured:  # the owner said so; this scan did not measure it
            v["label"] = "self_reported"
            v["evidence"] = "reported by the owner as inspected; not measured by this scan"
    unread = (d.get("totals") or {}).get("unreadable_dirs") or 0
    if unread and cs["servers_storage"]["status"] == "inspected":
        cs["servers_storage"]["evidence"] += f"; {unread} folders could not be read (permissions)"
    return cs


def labels_block(d: dict) -> dict:
    t = d["totals"]
    scope = "the scanned roots, cloud placeholders excluded"
    base = lab("estimated", "stopped early at --max-files; partial totals") if t["truncated_at_max_files"] else lab("verified", scope=scope)
    if not t["truncated_at_max_files"] and t.get("unreadable_dirs"):
        base = lab("estimated", f"{t['unreadable_dirs']} folders could not be read (permissions), so totals are a floor")
    dates = lab("estimated", "file modification times, which copies and syncs can reset")
    out = {"totals.files_scanned": base, "totals.bytes_scanned": base, "totals.categorised_files": base,
           "totals.cloud_placeholders_not_read": lab("verified", scope="files with no blocks on disk"),
           "categories": base, "git.repos": base, "git.without_remote": base,
           "git.bytes": lab("verified", scope="size of the .git folders"),
           "git.first_activity_by_year": lab("estimated", "first reflog entry of each clone, not the first commit"),
           "span": dates if (d.get("span") or {}).get("first") else lab("unknown"),
           "cutoffs.pre_2025": dates if d.get("cutoff") else lab("unknown"),
           "cutoffs.pre_chatgpt": dates if d.get("cutoff_early") else lab("unknown"),
           "studio": lab("estimated", "file and folder names (and CSV header lines) matched against studio formats"),
           "tools_detected": lab("verified", scope="traces of the tool on disk; the tool's own data was not measured"),
           "local_mail": lab("verified", scope="message files in local mail stores") if d.get("local_mail") else lab("not_applicable")}
    vc = d.get("vcs_cli") or {}
    out["vcs_cli"] = lab("verified", "read-only client history queries") if vc.get("status") == "done" else lab("not_applicable", "not requested")
    return out


def dates_block(scan) -> dict:
    """Copying a tree without keeping times stamps most files within a few minutes; then modification-time shares
    describe the copy, not the work."""
    dated = sum(scan.minutes.values())
    big = max(10, int(0.01 * dated))
    burst = sum(c for c in scan.minutes.values() if c >= big)
    share = round(burst / dated, 3) if dated else None
    return {"bulk_copy_suspected": bool(dated >= 10 and burst / dated >= 0.5), "files_in_minute_bursts_share": share}


def cutoffs_block(d: dict) -> dict:
    cats = d.get("categories") or {}
    n = sum(c["files"] for c in cats.values())
    def one(date, key):
        if not date:
            return {"date": None, "count": None, "share": None, "label": "unknown"}
        k = sum(c.get(key) or 0 for c in cats.values())
        out = {"date": date, "count": k, "share": round(k / n, 3) if n else None, "label": "estimated" if n else "unknown",
               "method": "categorised files last modified before the date"}
        if (d.get("dates") or {}).get("bulk_copy_suspected"):
            out.update(count=None, share=None, label="unknown")
            out["note"] = (f"modification times look reset by a bulk copy ({d['dates']['files_in_minute_bursts_share']:.0%} of "
                           "dated files fall in a few minutes), so the age of these files is unknown, not 0; use "
                           "measure-art (embedded dates) or the original disk")
        return out
    return {"pre_2025": one(d.get("cutoff"), "pre_cutoff_files"), "pre_chatgpt": one(d.get("cutoff_early"), "pre_chatgpt_files")}


def studio_assessment(d: dict, tools_doc: dict | None) -> None:
    """(Re)compute the derived studio blocks of a measure.json in place; record_tools.py calls this too."""
    d["category_status"] = category_status(d, tools_doc)
    d["labels"] = labels_block(d)
    d["cutoffs"] = cutoffs_block(d)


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
          discovery: dict | None = None, cutoff_early: dt.date | None = None, ownership: str | None = None,
          flags: dict | None = None, vcs_cli: dict | None = None, answers: dict | None = None) -> dict:
    cats = {}
    for k in CATEGORIES:
        c = scan.cat.get(k)
        if not c or not c["files"]:
            continue
        cats[k] = {
            "label": LABELS[k], "files": c["files"], "bytes": c["bytes"],
            "pre_cutoff_files": c["pre_cutoff_files"] if cutoff else None,
            "pre_chatgpt_files": c["pre_chatgpt_files"] if cutoff_early else None,
            "undated_files": c.get("undated_files", 0),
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

    studio = scan.studio.result()
    d = {
        "schema": SCHEMA, "kind": "disk", "tool": TOOL, "tool_version": VERSION,
        "measured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "label": label, "tags": tags, "cutoff": cutoff.isoformat() if cutoff else None,
        "cutoff_early": cutoff_early.isoformat() if cutoff_early else None,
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
            "hardlinked_files_counted_once": scan.hardlink_dups, "folders_seen_twice_skipped": scan.overlap_dirs,
            "sparse_or_compressed_files": scan.sparse_files, "apparent_bytes": scan.apparent_bytes,
            "bytes_basis": "allocated size for sparse or compressed files, listed size otherwise",
            "undated_files": scan.undated_files, "output_folder_excluded": scan.excluded_dirs > 0,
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
        "studio": studio,
        "vcs_cli": vcs_cli or {"status": "not_requested"},
        "restrictions": restrictions_block(studio, ownership, flags or {}),
        "version_history": version_history_block(studio, g["repos"], apps, g.get("shallow", 0)),
        "dates": dates_block(scan),
        "category_status_answers": answers or {},
        "next_steps": steps,
        "privacy": {"names": "not emitted", "paths": "not emitted", "content": "never opened",
                    "remotes": "presence only, URLs not read into output"},
    }
    studio_assessment(d, scan.detector.doc if scan.detector else tool_signals.load_tools())
    return d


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


def studio_report(d: dict) -> list:
    st = d.get("studio")
    if not st:
        return ["- Not measured (older measure.json)"]
    b, c, pr, am, lo, v = st["build_ci"], st["crash_dumps"], st["profiling"], st["audio_middleware"], st["localisation"], st["vcs"]
    L = ["| what | count |", "|---|---|",
         f"| build logs / CI configs / Jenkins homes / Horde or UGS traces | {b['build_logs']:,} / {b['ci_configs']:,} /"
         f" {b['jenkins_homes']:,} / {b['horde_ugs']:,} |",
         f"| crash dumps / crash reports / crash exports | {c['dumps']:,} / {c['crash_reports']:,} / {c['crash_exports']:,} |",
         f"| profiling captures | {pr['captures']:,}" + (" (" + ", ".join(f"{k} {n:,}" for k, n in pr["by_format"].items()) + ")"
                                                      if pr["by_format"] else "") + " |",
         f"| QA and certification documents (by file name) | {st['qa_cert_docs']:,} |",
         f"| Wwise projects / FMOD projects / sound banks | {am['wwise_projects']:,} / {am['fmod_projects']:,} / {am['sound_banks']:,} |",
         f"| localisation files | {lo['files']:,}" + (" (" + ", ".join(f"{k} {n:,}" for k, n in lo["by_format"].items())
                                                    + f"; string tables by header {lo['string_tables_by_header']:,})" if lo["files"] else "") + " |",
         "| engine content | " + ", ".join(f"{k} {n:,}" for k, n in st["engine_content"].items()) + " |",
         f"| Perforce workspaces / SVN working copies / Plastic workspaces | {v['perforce_workspaces']:,} /"
         f" {v['svn_working_copies']:,} / {v['plastic_workspaces']:,} |"]
    vc = d.get("vcs_cli") or {}
    if vc.get("status") == "done":
        for tool in ("perforce", "svn", "plastic"):
            r = vc.get(tool) or {}
            if r.get("workspaces_found"):
                unit = VCS_CLI[tool][2]
                L.append(f"| {tool} history ({unit.replace('_', ' ')}) | " + (f"{r[unit]:,}" if r.get(unit) is not None
                                                                              else r["status"].replace("_", " ")) + " |")
    else:
        L += ["", "Version-control history counts were not requested (opt-in: --vcs-cli)."]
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
    if t.get("unreadable_dirs"):
        L.append(f"- {t['unreadable_dirs']:,} folders could not be read (permissions): totals are a floor")
    if t.get("undated_files"):
        L.append(f"- {t['undated_files']:,} files have no usable date (unset or impossible times): left out of the cutoffs")
    if t.get("output_folder_excluded"):
        L.append("- the output folder sits inside a scanned root and was not counted")
    if d.get("previous_results"):
        L.append(f"- {d['previous_results']['count']} earlier result(s) for other drives are kept in previous/; "
                 "scan all drives in one run for one combined total")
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
                early = (f"; before {d['cutoff_early']} (pre-ChatGPT): {c['pre_chatgpt_files'] / c['files']:.0%}"
                         if d.get("cutoff_early") and c.get("pre_chatgpt_files") is not None else "")
                L.append(f"- {c['label']}: {c['pre_cutoff_files'] / c['files']:.0%}{early}")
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
    L += ["", "## 9. Studio data", ""]
    L += studio_report(d)
    L += ["", "## 10. Category status", "", "Every studio data category, with a status. None is dropped.", "",
          "| category | status | evidence | label |", "|---|---|---|---|"]
    L += [f"| {k.replace('_', ' ')} | {v['status'].replace('_', ' ')} | {v['evidence']} | {v['label']} |"
          for k, v in (d.get("category_status") or {}).items()]
    L += ["", "## 11. Restrictions and version history", ""]
    rs = d.get("restrictions") or {}
    if rs:
        L.append(f"Recorded, not ruled on. Ownership: {rs['ownership'].replace('_', ' ')}; basis: {rs['ownership_basis']}.")
        L += ["", "| flag | value | label | evidence |", "|---|---|---|---|"]
        for k, v in rs["flags"].items():
            val = "unknown" if v["value"] is None else ("yes" if v["value"] else "no")
            L.append(f"| {k.replace('_', ' ')} | {val} | {v['label']} | {plural(v['count'], 'file') if v.get('count') else '-'} |")
    vh = d.get("version_history") or {}
    if vh:
        L += ["", "| store | version history | label |", "|---|---|---|"]
        L += [f"| {k.replace('_', ' ')} | {v['status'].replace('_', ' ')} | {v['label']} |" for k, v in vh.items()]
    L += ["", "Every number in `measure.json` carries a label (`labels`, `cutoffs`): verified, estimated (with a method),"
          " self-reported, unknown (null, never 0) or not applicable."]
    L += ["", "Send `measure.json` and this report to whoever is valuing the data. They hold counts only.", ""]
    return "\n".join(L)


EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ABS_PATH_RX = re.compile(r"(^|[^\w.])(~|/(Users|home|Volumes|private|tmp|var|mnt|media|root|opt|srv|data))(/|$)|"
                         r"(^|[^A-Za-z])[A-Za-z]:[\\/]|\\\\[\w.-]+\\")
SECRET_RX = re.compile(r"AKIA[0-9A-Z]{16}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}|\bsk-[A-Za-z0-9_-]{16,}|"
                       r"\bxox[abprs]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|\bAIza[0-9A-Za-z_-]{30,}|\bglpat-[\w-]{20,}")


def privacy_problems(doc) -> list:
    """Field paths whose text holds an email address, an absolute path (Unix or Windows) or a secret; label and tags
    included."""
    bad, stack = [], [("", doc)]
    while stack:
        p, o = stack.pop()
        if isinstance(o, dict):
            stack.extend((f"{p}.{k}", v) for k, v in o.items())
        elif isinstance(o, list):
            stack.extend((f"{p}[{i}]", v) for i, v in enumerate(o))
        elif isinstance(o, str) and (EMAIL_RX.search(o) or ABS_PATH_RX.search(o) or SECRET_RX.search(o)):
            bad.append(p)
        elif isinstance(o, str) and (p == ".label" or re.match(r"^\.tags\[\d+\]$", p)) and names.label_problems(o):
            bad.append(f"{p} ({', '.join(names.label_problems(o))})")
    return bad


def main(argv=None) -> int:
    for _stream in (sys.stdout, sys.stderr):  # a Windows console in cp1252 must never crash a run on a character
        try:
            _stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("roots", nargs="*", help="folders or drives to scan (default: your home folder)")
    ap.add_argument("--out", required=True, help="output folder (must be outside the roots' data you care about)")
    ap.add_argument("--label", default=None, help="name for this machine or collection, e.g. founder-laptop")
    ap.add_argument("--tag", action="append", default=[], help="K:V tag, repeatable")
    ap.add_argument("--cutoff", default="2025-01-01", help="report share of files older than this (YYYY-MM-DD)")
    ap.add_argument("--cutoff-early", default="2022-11-30",
                    help="second, earlier cutoff for the pre-ChatGPT share (default 2022-11-30)")
    ap.add_argument("--ownership", choices=OWNERSHIP, help="who owns the data on this disk (default: own)")
    ap.add_argument("--flag", action="append", default=[],
                    help="self-reported restriction flag, repeatable: " + ", ".join(FLAG_KEYS) + " (NAME or NAME=no)")
    ap.add_argument("--category", action="append", default=[],
                    help="owner answer for a studio category, KEY=STATUS (repeatable); record_tools.py takes it later too")
    ap.add_argument("--vcs-cli", action="store_true",
                    help="opt-in: count Perforce, SVN and Plastic history with the installed p4 / svn / cm clients (read-only;"
                         " the clients contact their own servers with the user's existing login)")
    ap.add_argument("--include-system-data", action="store_true",
                    help="also walk Library / AppData (slow; app caches are mostly noise)")
    ap.add_argument("--no-apps", action="store_true",
                    help="skip installed-app and local-mail checks (use when scanning someone else's drive)")
    ap.add_argument("--max-files", type=int, default=None, help="stop after this many files (quick look; 1 or more)")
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
    if a.max_files is not None and a.max_files < 1:
        ap.error("--max-files must be 1 or more (leave it out to scan everything)")

    try:
        flags = parse_flags(a.flag)
        answers = parse_categories(a.category)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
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
    nested = [r for r in roots if any(o != r and o in r.parents for o in roots)]
    if nested:
        print(f"{len(nested)} root(s) inside another root: scanned once, as part of the outer root", file=sys.stderr)
    roots = [r for i, r in enumerate(roots) if r not in nested and r not in roots[:i]]
    out = Path(a.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    cutoff = dt.date.fromisoformat(a.cutoff) if a.cutoff else None
    cutoff_early = dt.date.fromisoformat(a.cutoff_early) if a.cutoff_early else None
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
    scan = Scan(cutoff, a.max_files, detector, cutoff_early, peek=not a.no_peek)
    if any(r == out or r in out.parents for r in roots):  # never count our own output
        scan.exclude.add(os.path.realpath(out))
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
    vc = vcs_counts(scan, a.vcs_cli)
    d = build(scan, roots, label, a.tag, cutoff, apps, mail, a.include_system_data, app_data_checked, discovery,
              cutoff_early, a.ownership, flags, vc, answers)
    bad = privacy_problems(d)
    if bad:
        print("privacy check FAILED, nothing written: " + ", ".join(bad[:10]), file=sys.stderr)
        return 2
    # a result for a different set of drives is never overwritten: it moves to previous/ (one --out per machine or
    # drive, or all drives in one run, keeps everything in one place)
    rid = hashlib.sha256("|".join(sorted(str(r) for r in roots)).encode()).hexdigest()[:16]
    d["roots_id"] = rid
    old = out / "measure.json"
    if old.exists():
        try:
            prev_id = json.loads(old.read_text(encoding="utf-8")).get("roots_id")
        except ValueError:
            prev_id = None
        if prev_id != rid:
            keep = out / "previous" / (prev_id or f"older-{int(old.stat().st_mtime)}")
            keep.mkdir(parents=True, exist_ok=True)
            for f in ("measure.json", "report.md"):
                if (out / f).exists():
                    os.replace(out / f, keep / f)
            print(f"an earlier result for other drives was kept in {keep}", file=sys.stderr)
    prev = sorted(p.name for p in (out / "previous").iterdir() if (p / "measure.json").exists()) if (out / "previous").is_dir() else []
    d["previous_results"] = {"count": len(prev), "note": "earlier results for other drives, kept in previous/ (never "
                             "overwritten); scan all drives in one run to get one combined total"} if prev else None
    (out / "measure.json").write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
    (out / "report.md").write_text(report(d), encoding="utf-8")
    print(f"done: {d['totals']['files_scanned']:,} files, verdict: {d['verdict']}", file=sys.stderr)
    print(f"wrote {out / 'measure.json'} and {out / 'report.md'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
