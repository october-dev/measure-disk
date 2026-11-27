"""Detect buyer tools on disk from the `local_signals` in docs/tools.json (vendored from measure-data).

Matching happens in memory. Callers get back counts per tool, never the names or paths that matched.
Python 3.9+ standard library only.
"""
from __future__ import annotations

import csv
import fnmatch
import io
import json
import os
import re
import zipfile
from collections import Counter
from pathlib import Path

TOOLS_JSON = Path(__file__).resolve().parent.parent / "docs" / "tools.json"
HEAD_BYTES = 4096


def load_tools(path: Path = TOOLS_JSON) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _rx(pattern: str) -> re.Pattern:
    """A `re:` pattern is a regular expression, anything else a shell glob. Always case-insensitive, full match."""
    if pattern.startswith("re:"):
        return re.compile(pattern[3:], re.IGNORECASE)
    return re.compile(fnmatch.translate(pattern), re.IGNORECASE)


def next_step(tool: dict) -> str:
    """What to run after a tool is found, from its measure-data source and export hint."""
    hint, src = tool.get("export", ""), tool.get("source", "")
    if "measure-art" in hint:
        return "measure-art"
    if "measure-code" in hint:
        return "measure-code"
    if src == "export then files":
        return "export, then measure-data → files"
    return "measure-data → " + src


class ToolDetector:
    """Compiled local_signals. Feed it folders and files during a walk; read `evidence` at the end."""

    def __init__(self, doc: dict, peek: bool = True):
        self.doc = doc
        self.peek = peek
        self.tools = {t["tool"]: t for t in doc["tools"]}
        self.evidence = Counter()
        self.file_exact, self.file_suffix, self.file_rx = {}, {}, []
        self.folder_rx, self.folder_contains, self.zip_contains = [], [], []
        self.csv_header, self.file_head, self.app_data = [], [], []
        for t in doc["tools"]:
            name, sig = t["tool"], t.get("local_signals") or {}
            for p in sig.get("files", []):
                body = p[1:]
                if p.startswith("*.") and not any(c in body for c in "*?[") :
                    self.file_suffix.setdefault(body.lower(), set()).add(name)
                elif not p.startswith("re:") and not any(c in p for c in "*?["):
                    self.file_exact.setdefault(p.lower(), set()).add(name)
                else:
                    self.file_rx.append((_rx(p), name))
            self.folder_rx += [(_rx(p), name) for p in sig.get("folders", [])]
            self.folder_contains += [([_rx(p) for p in grp], name) for grp in sig.get("folder_contains", [])]
            self.zip_contains += [([_rx(p) for p in grp], name) for grp in sig.get("zip_contains", [])]
            self.csv_header += [({c.strip().lower() for c in grp}, name) for grp in sig.get("csv_header", [])]
            self.file_head += [(_rx(h["files"]), h["contains"].encode("utf-8"), name) for h in sig.get("file_head", [])]
            self.app_data += [([_rx(seg) for seg in p.split("/")], name) for p in sig.get("app_data", [])]
        self.head_rx = [rx for rx, _c, _n in self.file_head]

    # --- per folder --------------------------------------------------------------------
    def folder(self, dirname: str, entry_names) -> None:
        """A folder being walked: its own name and the names of its direct entries."""
        for rx, name in self.folder_rx:
            if rx.match(dirname):
                self.evidence[name] += 1
        if self.folder_contains:
            names = list(entry_names)
            hit = set()
            for group, name in self.folder_contains:
                if name not in hit and all(any(rx.match(n) for n in names) for rx in group):
                    hit.add(name)
            for name in hit:
                self.evidence[name] += 1

    def hidden_folder(self, dirname: str) -> None:
        """A folder that is not walked (hidden or skipped): only its name is matched."""
        for rx, name in self.folder_rx:
            if rx.match(dirname):
                self.evidence[name] += 1

    # --- per file ----------------------------------------------------------------------
    def file(self, filename: str, path: str, placeholder: bool = False) -> None:
        low = filename.lower()
        hit = set(self.file_exact.get(low, ()))
        i = low.find(".", 1)
        while i != -1:
            hit |= self.file_suffix.get(low[i:], set())
            i = low.find(".", i + 1)
        for rx, name in self.file_rx:
            if rx.match(filename):
                hit.add(name)
        if self.peek and not placeholder:
            if low.endswith(".zip") and self.zip_contains:
                hit |= self._zip(path)
            if low.endswith(".csv") and self.csv_header:
                hit |= self._csv(path)
            if any(rx.match(filename) for rx in self.head_rx):
                hit |= self._head(filename, path)
        for name in hit:
            self.evidence[name] += 1

    def _zip(self, path: str) -> set:
        try:
            with zipfile.ZipFile(path) as z:
                members = z.namelist()   # central directory only; nothing is decompressed
        except (OSError, zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError):
            return set()
        hit = set()
        for group, name in self.zip_contains:
            if name in hit:
                continue
            if all(any(rx.match(m) or rx.match(m.rsplit("/", 1)[-1]) or _suffix_match(rx, m) for m in members)
                   for rx in group):
                hit.add(name)
        return hit

    def _csv(self, path: str) -> set:
        try:
            with open(path, "rb") as fh:
                raw = fh.read(HEAD_BYTES)
        except OSError:
            return set()
        line = raw.decode("utf-8-sig", errors="ignore").splitlines()[:1]
        if not line:
            return set()
        try:
            cols = {c.strip().lower() for c in next(csv.reader(io.StringIO(line[0])))}
        except (csv.Error, StopIteration):
            return set()
        return {name for need, name in self.csv_header if need <= cols}

    def _head(self, filename: str, path: str) -> set:
        try:
            with open(path, "rb") as fh:
                raw = fh.read(HEAD_BYTES)
        except OSError:
            return set()
        return {name for rx, needle, name in self.file_head if rx.match(filename) and needle in raw}

    # --- app data ----------------------------------------------------------------------
    def scan_app_data(self, roots) -> Counter:
        """Match app_data patterns under app-data roots. Returns evidence counts (also added to `evidence`)."""
        found = Counter()
        for root in roots:
            root = Path(root)
            if not root.is_dir():
                continue
            for segs, name in self.app_data:
                found[name] += _count_nested(root, segs)
        found = +found
        self.evidence.update(found)
        return found

    def app_data_child(self, parent: str, child: str) -> None:
        """During the walk: a folder directly inside an app-data-looking folder (copied user profiles)."""
        for segs, name in self.app_data:
            if len(segs) == 1 and segs[0].match(child):
                self.evidence[name] += 1

    # --- results -----------------------------------------------------------------------
    def results(self) -> list:
        out = []
        for name, n in sorted(self.evidence.items(), key=lambda kv: (-kv[1], kv[0].lower())):
            t = self.tools[name]
            out.append({"tool": name, "category": t["category"], "evidence": n, "next_step": next_step(t),
                        "source": "disk"})
        return out


def _suffix_match(rx: re.Pattern, member: str) -> bool:
    parts = member.split("/")
    return any(rx.match("/".join(parts[i:])) for i in range(1, len(parts)))


def _count_nested(root: Path, segs) -> int:
    level = [root]
    for rx in segs:
        nxt = []
        for d in level:
            try:
                nxt += [Path(e.path) for e in os.scandir(d) if e.is_dir(follow_symlinks=False) and rx.match(e.name)]
            except OSError:
                continue
        level = nxt
        if not level:
            return 0
    return len(level)


def not_detected(doc: dict, detected_names) -> dict:
    """Tools on the list that were not seen, grouped by category (list order)."""
    seen = set(detected_names)
    out = {c: [] for c in doc["categories"]}
    for t in doc["tools"]:
        if t["tool"] not in seen:
            out[t["category"]].append(t["tool"])
    return {c: v for c, v in out.items() if v}
