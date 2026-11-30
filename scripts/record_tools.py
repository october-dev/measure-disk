#!/usr/bin/env python3
"""Record which tools the owner says the company uses, as `tools_owner_reported` in measure.json.

Usage:
  record_tools.py --out DIR "HubSpot" "Stripe" ...   names from docs/tools.json (case-insensitive)
  record_tools.py --out DIR --none                   asked; the owner uses none of the listed tools
  record_tools.py --out DIR --declined               asked; the owner chose not to answer
  [--unlisted N]                                     number of other tools named that are not on the list

Owner-reported tools are kept apart from the ones detected on disk. Only names from the public tool list
are stored; tools that are not on the list are counted, never named. The report is re-rendered.
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure_disk  # noqa: E402
import tool_signals  # noqa: E402


def main(argv=None) -> int:
    for _stream in (sys.stdout, sys.stderr):  # a Windows console in cp1252 must never crash a run on a character
        try:
            _stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("tools", nargs="*", help="tool names exactly as in docs/TOOLS.md (case-insensitive)")
    ap.add_argument("--out", required=True, help="the measure-disk output folder holding measure.json")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--none", action="store_true", help="the owner uses none of the listed tools")
    g.add_argument("--declined", action="store_true", help="the owner chose not to answer")
    ap.add_argument("--unlisted", type=int, default=0, help="how many other tools were named that are not on the list")
    ap.add_argument("--category", action="append", default=[],
                    help="owner answer for a studio category, KEY=STATUS (repeatable), e.g. profiling=confirmed_not_used")
    a = ap.parse_args(argv)

    out = Path(a.out).expanduser()
    mj = out / "measure.json"
    d = json.loads(mj.read_text(encoding="utf-8"))
    doc = tool_signals.load_tools()
    if doc is None:
        print("docs/tools.json not found", file=sys.stderr)
        return 2
    by_low = {t["tool"].lower(): t for t in doc["tools"]}
    if (a.none or a.declined) and a.tools:
        print("pass tool names or --none / --declined, not both", file=sys.stderr)
        return 2
    try:
        answers = measure_disk.parse_categories(a.category)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if not (a.tools or a.none or a.declined or answers):
        print("nothing to record: pass tool names, --none, --declined or --category", file=sys.stderr)
        return 2
    if answers and not (a.tools or a.none or a.declined):
        d.setdefault("category_status_answers", {}).update(answers)
        measure_disk.studio_assessment(d, doc)
        mj.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
        (out / "report.md").write_text(measure_disk.report(d), encoding="utf-8")
        print(f"recorded {len(answers)} category answer(s)", file=sys.stderr)
        return 0
    unknown = [n for n in a.tools if n.strip().lower() not in by_low]
    if unknown:
        for n in unknown:
            close = difflib.get_close_matches(n.lower(), list(by_low), n=3, cutoff=0.6)
            hint = ("; did you mean: " + ", ".join(by_low[c]["tool"] for c in close)) if close else \
                "; if it is not on the list, leave it out and pass --unlisted instead"
            print(f"not on the tool list: {n!r}{hint}", file=sys.stderr)
        return 2
    detected = {t["tool"] for t in d.get("tools_detected", [])}
    seen, tools = set(), []
    for n in a.tools:
        t = by_low[n.strip().lower()]
        if t["tool"] in seen:
            continue
        seen.add(t["tool"])
        tools.append({"tool": t["tool"], "category": t["category"], "next_step": tool_signals.next_step(t),
                      "source": "owner", "also_detected": t["tool"] in detected})
    status = "declined" if a.declined else "answered"
    d["tools_owner_reported"] = {"status": status, "tools": tools if status == "answered" else [],
                                 "unlisted_count": max(a.unlisted, 0) if status == "answered" else 0}
    d.setdefault("category_status_answers", {}).update(answers)
    measure_disk.studio_assessment(d, doc)
    mj.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
    (out / "report.md").write_text(measure_disk.report(d), encoding="utf-8")
    print(f"recorded {status}: {len(d['tools_owner_reported']['tools'])} listed tool(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
