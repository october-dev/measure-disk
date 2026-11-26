#!/usr/bin/env bash
# Builds a synthetic laptop, measures it and checks the output. No real data is read.
set -euo pipefail
PY="${PY:-python3}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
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
OUT="$WORK/out"
"$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$OUT" --label demo-laptop --no-apps --cutoff 2025-01-01
"$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$WORK/quick" --no-apps --max-files 3
"$PY" - "$OUT/measure.json" "$OUT/report.md" "$WORK/quick/measure.json" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1])); c = d["categories"]; t = d["totals"]
assert d["kind"] == "disk" and d["schema"] == "october.measure/v1"
assert d["git"]["repos"] == 2 and d["git"]["with_remote"] == 1 and d["git"]["without_remote"] == 1, d["git"]
assert d["git"]["reflog_entries"] == 4 and d["git"]["bytes"] > 8000, d["git"]
assert d["git"]["first_activity_by_year"] == {"2019": 2}, d["git"]
assert c["source_code"]["files"] == 2, c["source_code"]          # node_modules and hidden folders skipped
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
print("selftest: passed")
EOF
