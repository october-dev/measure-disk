#!/usr/bin/env bash
# Builds a synthetic laptop, measures it and checks the output. No real data is read.
set -euo pipefail
PY="${PY:-python3}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
# The vendored tool list must match the checked-in hash of measure-data's master docs/tools.json.
# To refresh: python3 scripts/vendor_tools.py <path-to-measure-data>  (see docs/TOOLS.md).
"$PY" - "$HERE" "${MEASURE_DATA_DIR:-}" <<'EOF'
import hashlib, json, sys, pathlib
here = pathlib.Path(sys.argv[1])
raw = (here / "docs" / "tools.json").read_bytes()
want = (here / "docs" / "tools.json.sha256").read_text().split()[0]
got = hashlib.sha256(raw).hexdigest()
assert got == want, "docs/tools.json differs from the checked-in master hash; run scripts/vendor_tools.py <measure-data>"
assert want in (here / "docs" / "TOOLS.md").read_text(), "docs/TOOLS.md names a different hash"
doc = json.loads(raw)
assert all("local_signals" in t for t in doc["tools"]), "vendored list has no local_signals"
if sys.argv[2]:
    master = (pathlib.Path(sys.argv[2]) / "docs" / "tools.json").read_bytes()
    assert master == raw, "vendored docs/tools.json is behind measure-data; run scripts/vendor_tools.py"
print("selftest: vendored tool list matches master hash (%d tools)" % len(doc["tools"]))
EOF
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
R="$WORK/disk"
mkdir -p "$R/ZqCode/zqapp/src" "$R/ZqCode/zqapp/node_modules/zqdep" "$R/ZqCode/zqtool" \
         "$R/ZqDocs" "$R/ZqExports/zqslack/general" "$R/ZqExports/Takeout" "$R/ZqDesign" \
         "$R/ZqGame/ProjectSettings" "$R/ZqGame/Assets" "$R/.zqhidden"
# a git repo with a remote and one without
"$PY" - "$R" <<'EOF'
import os, sys
r = sys.argv[1]
for repo, remote in (("ZqCode/zqapp", True), ("ZqCode/zqtool", False)):
    g = os.path.join(r, repo, ".git")
    os.makedirs(os.path.join(g, "objects", "pack")); os.makedirs(os.path.join(g, "refs")); os.makedirs(os.path.join(g, "logs"))
    open(os.path.join(g, "HEAD"), "w").write("ref: refs/heads/main\n")
    open(os.path.join(g, "config"), "w").write('[core]\n' + ('[remote "origin"]\n\turl = git@zq.example:zq/zq.git\n' if remote else ''))
    open(os.path.join(g, "objects", "pack", "zq.pack"), "wb").write(b"x" * 4096)
    open(os.path.join(g, "logs", "HEAD"), "w").write(
        "0000 1111 Zq Dev <zq@zq.example> 1546300800 +0000\tclone: zq\n1111 2222 Zq Dev <zq@zq.example> 1577836800 +0000\tcommit: zq\n")
EOF
printf '{"name":"zqapp"}' > "$R/ZqCode/zqapp/package.json"
printf 'export const zq = 1\n' > "$R/ZqCode/zqapp/src/zqindex.ts"
printf 'def zq(): pass\n' > "$R/ZqCode/zqtool/zqmain.py"
printf 'zq dependency\n' > "$R/ZqCode/zqapp/node_modules/zqdep/zqdep.js"   # skipped
printf 'zq secret\n' > "$R/.zqhidden/zqsecret.txt"                         # skipped
printf 'zq doc' > "$R/ZqDocs/zqplan.docx"
printf 'zq pdf' > "$R/ZqDocs/zqcontract.pdf"
printf 'a,b\n1,2\n' > "$R/ZqDocs/zqrevenue.xlsx"
printf 'a,b\n1,2\n' > "$R/ZqDocs/zqplayers.csv"
printf 'From zq\n' > "$R/ZqDocs/zqfounder.mbox"
printf 'SQLite format 3' > "$R/ZqDocs/zqgame.sqlite"
printf '[]' > "$R/ZqExports/zqslack/channels.json"
printf '[]' > "$R/ZqExports/zqslack/users.json"
printf '[]' > "$R/ZqExports/zqslack/general/2020-01-01.json"
printf '<html>' > "$R/ZqExports/Takeout/archive_browser.html"
printf '8BPS' > "$R/ZqDesign/zqposter.psd"
printf 'BLENDER' > "$R/ZqDesign/zqhero.blend"
printf 'm_EditorVersion: 2022.3.10f1\n' > "$R/ZqGame/ProjectSettings/ProjectVersion.txt"
printf '%%YAML' > "$R/ZqGame/Assets/ZqMain.unity"
# old file dates for the cutoff check
touch -t 201901010000 "$R/ZqDocs/zqplan.docx" "$R/ZqDocs/zqrevenue.xlsx"
# tool traces: a Slack export zip, a HubSpot CSV, a QuickBooks company file, a Postgres dump, desktop-app data
"$PY" - "$R/ZqExports/zqslack-export.zip" <<'EOF'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    z.writestr("channels.json", "[]"); z.writestr("users.json", "[]")
    z.writestr("general/2020-01-01.json", '[{"text": "zq hello team"}]')
EOF
printf 'Record ID,First Name,Last Name,Email,Contact owner\n1,Zq,Founder,zq@zq.example,Zq\n' > "$R/ZqDocs/zqcontacts.csv"
printf 'QBW' > "$R/ZqDocs/zqbooks.qbw"
printf -- '--\n-- PostgreSQL database dump\n--\nCREATE TABLE zq_players (id int);\n' > "$R/ZqDocs/zqplayers_db.sql"
A="$WORK/appdata"
mkdir -p "$A/Slack/IndexedDB" "$A/Microsoft/Teams" "$A/ZqOtherApp" "$A/zoom.us/data"
OUT="$WORK/out"
"$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$OUT" --label demo-laptop --no-apps --cutoff 2025-01-01 \
  --app-data-dir "$A" 2>/dev/null
"$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$WORK/quick" --no-apps --max-files 3 2>/dev/null
"$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$WORK/nopeek" --no-apps --no-peek 2>/dev/null
"$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$WORK/notools" --no-apps --no-tools 2>/dev/null
"$PY" - "$OUT/measure.json" "$OUT/report.md" "$WORK/quick/measure.json" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1])); c = d["categories"]; t = d["totals"]
assert d["kind"] == "disk" and d["schema"] == "october.measure/v1"
assert d["git"]["repos"] == 2 and d["git"]["with_remote"] == 1 and d["git"]["without_remote"] == 1, d["git"]
assert d["git"]["reflog_entries"] == 4 and d["git"]["bytes"] > 8000, d["git"]
assert d["git"]["first_activity_by_year"] == {"2019": 2}, d["git"]
assert c["source_code"]["files"] == 3, c["source_code"]          # .ts .py .sql; node_modules and hidden folders skipped
assert c["documents"]["files"] == 3 and c["spreadsheets"]["files"] == 1, c
assert c["email_archives"]["files"] == 1 and c["databases"]["files"] == 1, c
assert c["design_and_art"]["files"] == 1 and c["3d_and_cad"]["files"] == 1 and c["game_assets"]["files"] == 1, c
assert c["documents"]["pre_cutoff_files"] == 1 and c["spreadsheets"]["pre_cutoff_files"] == 1, c
assert d["exports_found"] == {"Slack workspace export": 1, "Google Takeout": 1}, d["exports_found"]
assert d["projects"].get("JavaScript / TypeScript") == 1 and d["projects"].get("Unity game") == 1, d["projects"]
assert d["apps_and_sync"] == {} and d["local_mail"] == {}
assert any(s["tool"] == "measure-code" for s in d["next_steps"]) and any(s["tool"] == "measure-art" for s in d["next_steps"])
assert d["verdict"] in ("worth a closer look", "some data", "little sellable data found")
q = json.load(open(sys.argv[3]))
assert q["totals"]["truncated_at_max_files"] is True and q["totals"]["files_scanned"] == 3
text = open(sys.argv[1]).read() + open(sys.argv[2]).read() + open(sys.argv[3]).read()
for leak in ("zq", "Zq", "Takeout/", "example", "general"):
    assert leak not in text, leak
print("selftest: data types OK")
EOF
# Tool detection on the synthetic disk, then owner-reported tools.
cp -R "$OUT" "$WORK/declined"
"$PY" "$HERE/scripts/record_tools.py" --out "$OUT" HubSpot stripe "Google Analytics" --unlisted 1 2>/dev/null
if "$PY" "$HERE/scripts/record_tools.py" --out "$WORK/declined" "ZqInternalTool" 2>/dev/null; then
  echo "unlisted tool name accepted"; exit 1
fi
"$PY" "$HERE/scripts/record_tools.py" --out "$WORK/declined" --declined 2>/dev/null
"$PY" - "$WORK" <<'EOF'
import json, sys, pathlib
w = pathlib.Path(sys.argv[1])
d = json.loads((w / "out/measure.json").read_text()); rep = (w / "out/report.md").read_text()
det = {t["tool"]: t for t in d["tools_detected"]}
ev = {k: v["evidence"] for k, v in det.items()}
assert d["tools_detection"]["status"] == "done" and d["tools_detection"]["app_data_checked"] is True
assert d["tools_detection"]["tools_with_local_signals"] >= 40
assert ev["Slack"] == 3, ev                                # export folder + export zip + app data folder
assert ev["Email archives (generic mbox / eml)"] == 1, ev  # the mbox
assert ev["Unity"] == 1 and ev["Blender"] == 1, ev         # Assets + ProjectSettings; the .blend
assert ev["Code repositories (generic, any git host)"] == 2, ev
assert ev["HubSpot"] == 1 and ev["QuickBooks Desktop"] == 1 and ev["PostgreSQL"] == 1, ev
assert ev["Microsoft Teams"] == 1 and ev["Zoom"] == 1, ev
assert "Discord" not in ev and "Salesforce" not in ev and "Jira" not in ev, ev
assert det["Slack"]["next_step"] == "measure-data \u2192 slack" and det["Slack"]["category"] == "Messaging"
assert det["Unity"]["next_step"] == "measure-art" and det["HubSpot"]["next_step"].startswith("export")
assert all(t["source"] == "disk" and set(t) == {"tool", "category", "evidence", "next_step", "source"}
           for t in d["tools_detected"])
nd = d["tools_not_detected_by_category"]
assert "Slack" not in nd["Messaging"] and "Stripe" in nd["Finance"]
assert "## 5. Tools detected" in rep and "| Slack | Messaging | 3 | measure-data \u2192 slack |" in rep, rep
assert "Not seen on disk" in rep
o = d["tools_owner_reported"]
assert o["status"] == "answered" and o["unlisted_count"] == 1, o
assert [t["tool"] for t in o["tools"]] == ["HubSpot", "Stripe", "Google Analytics"], o
assert all(t["source"] == "owner" for t in o["tools"])
assert o["tools"][0]["also_detected"] is True and o["tools"][1]["also_detected"] is False
assert "## 6. Tools the owner reported" in rep and "| Stripe | Finance |" in rep and "not on the list" in rep
assert "Stripe" not in det, "owner-reported tools stay out of tools_detected"
dc = json.loads((w / "declined/measure.json").read_text())
assert dc["tools_owner_reported"]["status"] == "declined" and dc["tools_owner_reported"]["tools"] == []
assert "chose not to answer" in (w / "declined/report.md").read_text()
q = json.loads((w / "quick/measure.json").read_text())
assert q["tools_owner_reported"]["status"] == "not_asked" and q["tools_detection"]["app_data_checked"] is False
np_ = {t["tool"]: t["evidence"] for t in json.loads((w / "nopeek/measure.json").read_text())["tools_detected"]}
assert np_["Slack"] == 1 and "HubSpot" not in np_ and "PostgreSQL" not in np_, np_   # names only
assert json.loads((w / "notools/measure.json").read_text())["tools_detected"] == []
# no-leak check across every output
text = "".join((w / m / f).read_text() for m in ("out", "quick", "nopeek", "notools", "declined")
               for f in ("measure.json", "report.md"))
for leak in ("zq", "Zq", "ZQ", "general", "hello team", "example", "IndexedDB", "appdata", "ZqOtherApp",
             "ZqInternalTool", "Record ID", "Contact owner", "channels.json", "PostgreSQL database dump", str(w)):
    assert leak not in text, leak
print("selftest: tool detection and owner-reported tools OK")
EOF
echo "selftest: passed"
