#!/usr/bin/env python3
"""Refresh the vendored tool list from a measure-data checkout.

Usage:
  vendor_tools.py <path-to-measure-data>

Copies measure-data/docs/tools.json to docs/tools.json byte for byte, writes its SHA-256 to
docs/tools.json.sha256 and updates the counts in docs/TOOLS.md. It also copies measure-data's
scripts/studio_signals.py (the studio file detectors) to scripts/studio_signals.py. Commit them together.
tests/selftest.sh fails if docs/tools.json and the checked-in hash disagree.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    src = Path(argv[0]).expanduser() / "docs" / "tools.json"
    raw = src.read_bytes()
    doc = json.loads(raw)
    (HERE / "docs" / "tools.json").write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    (HERE / "docs" / "tools.json.sha256").write_text(digest + "  tools.json\n", encoding="utf-8")
    sig = Path(argv[0]).expanduser() / "scripts" / "studio_signals.py"
    if sig.exists():
        (HERE / "scripts" / "studio_signals.py").write_bytes(sig.read_bytes())
    md = HERE / "docs" / "TOOLS.md"
    n, ns = len(doc["tools"]), sum(1 for t in doc["tools"] if t.get("local_signals"))
    text = md.read_text(encoding="utf-8")
    text = re.sub(r"\d+ tools in \d+ categories", f"{n} tools in {len(doc['categories'])} categories", text)
    text = re.sub(r"\d+ of them have `local_signals`", f"{ns} of them have `local_signals`", text)
    text = re.sub(r"sha256 `[0-9a-f]{64}`", f"sha256 `{digest}`", text)
    md.write_text(text, encoding="utf-8")
    print(f"vendored {n} tools ({ns} with local_signals), sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
