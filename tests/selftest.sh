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
    sig = (pathlib.Path(sys.argv[2]) / "scripts" / "studio_signals.py").read_bytes()
    assert sig == (here / "scripts" / "studio_signals.py").read_bytes(), "scripts/studio_signals.py is behind measure-data; run scripts/vendor_tools.py"
assert "connector_prompts" in doc and "studio_category_map" in doc, "vendored list predates the studio fields"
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
assert "## 5. Tools detected" in rep and "| Slack | Messaging | disk | 3 files or folders | - | measure-data \u2192 slack |" in rep, rep
assert "Not detected (cloud-only" in rep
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
# Studio assessment: studio detectors, opt-in VCS counts (stub clients), category status, restrictions, labels,
# both cutoffs and version history.
S="$WORK/studio"
"$PY" - "$S" <<'PYFX'
import os, sys, pathlib
s = pathlib.Path(sys.argv[1])
files = {
    "Build/Logs/zq_build_1042.log": "ok", "Build/Logs/zq_cook_1043.log": "ok", "Ci/Jenkinsfile": "pipeline {}",
    "Crashes/zq_client.dmp": "MDMP", "Crashes/zq_client.crash": "x", "Crashes/zq_crashlytics_export.csv": "id,count\n1,2\n",
    "Profiling/zq_frame.utrace": "x", "Profiling/zq_gpu.rdc": "x", "Profiling/zq_cpu.tracy": "x",
    "QA/zq Test Plan v3.xlsx": "x", "QA/zq Lotcheck notes.pdf": "x",
    "Audio/ZqWwise/ZqWwise.wproj": "<x/>", "Audio/ZqFmod/ZqFmod.fspro": "<x/>", "Audio/zq_music.bank": "x",
    "Loc/zq_strings.po": "msgid", "Loc/zq_dialogue.yarn": "title: start", "Loc/zq_table.csv": "key,en,ja\nzq_hi,Hi,Yo\n",
    "Game/Content/ZqHero.uasset": "x", "Game/Content/ZqLevel.umap": "x", "Game/Zq.uproject": "{}",
    "Depot/.p4config": "P4PORT=zq:1666", "Depot/zq.cpp": "int zq;", "Svn/.svn/wc.db": "x", "Svn/zq.c": "int zq;",
    "Plastic/.plastic/plastic.workspace": "zq", "Keys/.env": "ZQ_KEY=1", "Keys/zq_release.keystore": "x",
}
for rel, text in files.items():
    p = s / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
for i, q in enumerate(sorted(x for x in s.rglob("*") if x.is_file())):   # an ordinary folder, not a bulk copy
    os.utime(q, (1736000000 + i * 86400 * 3,) * 2)
os.utime(s / "QA/zq Test Plan v3.xlsx", (1546300800, 1546300800))   # 2019: before both cutoffs
os.utime(s / "Svn/zq.c", (1704067200, 1704067200))                   # 2024: before 2025, after ChatGPT
PYFX
BIN="$WORK/stubbin"; mkdir -p "$BIN"
printf '#!/bin/sh\nfor i in 3 2 1; do echo "Change $i on 2020/01/0$i by zq@zq-ws '"'"'zq change'"'"'"; done\n' > "$BIN/p4"
printf '#!/bin/sh\necho ------------------------------------------------------------------------\necho "r12 | zq | 2019-01-01"\necho ------------------------------------------------------------------------\necho "r11 | zq | 2018-01-01"\n' > "$BIN/svn"
chmod +x "$BIN/p4" "$BIN/svn"
PATH="$BIN:$PATH" "$PY" "$HERE/scripts/measure_disk.py" "$S" --out "$WORK/sout" --label studio-nas --no-apps --vcs-cli \
  --flag staff_personal_data --ownership unclear --category telemetry=self_reported 2>/dev/null
"$PY" "$HERE/scripts/measure_disk.py" "$S" --out "$WORK/snocli" --no-apps 2>/dev/null
if "$PY" "$HERE/scripts/measure_disk.py" "$S" --out "$WORK/sbad" --no-apps --flag nope 2>/dev/null; then echo "bad flag accepted"; exit 1; fi
if "$PY" "$HERE/scripts/measure_disk.py" "$S" --out "$WORK/sbad" --no-apps --category nope=inspected 2>/dev/null; then echo "bad category accepted"; exit 1; fi
"$PY" "$HERE/scripts/record_tools.py" --out "$WORK/sout" PlayFab --category profiling=confirmed_not_used --category audio=confirmed_not_used 2>/dev/null
cp -R "$WORK/out" "$WORK/oldfmt"
"$PY" - "$WORK/oldfmt/measure.json" <<'PYOLD'
import json, sys
d = json.load(open(sys.argv[1]))
for k in ("studio", "vcs_cli", "restrictions", "version_history", "category_status", "category_status_answers", "labels", "cutoffs", "cutoff_early"):
    d.pop(k, None)
json.dump(d, open(sys.argv[1], "w"))
PYOLD
"$PY" "$HERE/scripts/record_tools.py" --out "$WORK/oldfmt" --category builds_ci=exists_inaccessible 2>/dev/null
"$PY" - "$WORK" "$HERE" <<'PYCHK'
import json, sys, pathlib
w, here = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(here / "scripts"))
import measure_disk as md
d = json.loads((w / "sout/measure.json").read_text()); rep = (w / "sout/report.md").read_text()
st = d["studio"]
assert st["build_ci"] == {"build_logs": 2, "ci_configs": 1, "jenkins_homes": 0, "horde_ugs": 0}, st["build_ci"]
assert st["crash_dumps"] == {"dumps": 1, "crash_reports": 1, "crash_exports": 1}, st["crash_dumps"]
assert st["profiling"] == {"captures": 3, "by_format": {"renderdoc": 1, "tracy": 1, "unreal_insights": 1}}, st["profiling"]
assert st["qa_cert_docs"] == 2 and st["certification_docs"] == 1, st
assert st["audio_middleware"] == {"wwise_projects": 1, "fmod_projects": 1, "sound_banks": 1}, st["audio_middleware"]
assert st["localisation"] == {"files": 3, "by_format": {"gettext": 1, "yarn": 1}, "string_tables_by_header": 1}, st["localisation"]
assert st["engine_content"][".uasset"] == 1 and st["engine_content"][".umap"] == 1, st["engine_content"]
assert st["vcs"] == {"perforce_workspaces": 1, "svn_working_copies": 1, "plastic_workspaces": 1, "git_repos": 0}, st["vcs"]
vc = d["vcs_cli"]
assert vc["status"] == "done" and vc["perforce"]["submitted_changes"] == 3 and vc["perforce"]["label"] == "verified", vc
assert vc["svn"]["revisions"] == 2 and vc["svn"]["status"] == "ok", vc
assert vc["plastic"]["status"] in ("cli_missing", "ok", "failed") and vc["plastic"]["workspaces_found"] == 1, vc
assert json.loads((w / "snocli/measure.json").read_text())["vcs_cli"] == {"status": "not_requested"}
assert "not requested (opt-in: --vcs-cli)" in (w / "snocli/report.md").read_text()
# category status: all 18 keys, files on disk are inspected, tool traces exist, owner answers fill the rest
cs = {k: v["status"] for k, v in d["category_status"].items()}
assert list(cs) == list(md.CATEGORY_KEYS) and len(cs) == 18
for k in ("source_control", "builds_ci", "crash_reports", "profiling", "qa_playtest", "audio", "narrative_localisation",
          "engine_content", "servers_storage"):
    assert cs[k] == "inspected", (k, cs)
assert cs["telemetry"] == "self_reported" and cs["liveops_backend"] == "self_reported", cs   # --category; PlayFab named by the owner
assert cs["communication"] == "unknown" and cs["player_support_community"] == "unknown", cs
assert d["category_status_answers"] == {"telemetry": "self_reported", "profiling": "confirmed_not_used", "audio": "confirmed_not_used"}
assert all(v["label"] in md.LABEL_VALUES for v in d["category_status"].values())
# restrictions: found on disk (estimated) or reported (self_reported); ownership recorded
r = d["restrictions"]
assert r["ownership"] == "unclear" and r["ownership_basis"] == "self_reported"
assert r["flags"]["secrets"] == {"value": True, "label": "estimated", "method": r["flags"]["secrets"]["method"], "count": 2}, r
assert r["flags"]["platform_nda"]["value"] is True and r["flags"]["third_party_middleware"]["count"] == 3, r
assert r["flags"]["staff_personal_data"] == {"value": True, "label": "self_reported"}
assert r["flags"]["player_personal_data"] == {"value": None, "label": "unknown"}
# labels and both cutoffs
lb, co = d["labels"], d["cutoffs"]
assert lb["totals.files_scanned"]["label"] == "verified" and lb["span"]["label"] == "estimated" and lb["vcs_cli"]["label"] == "verified"
assert all(v["label"] in md.LABEL_VALUES and (v["label"] != "estimated" or v.get("method")) for v in lb.values()), lb
assert d["cutoff_early"] == "2022-11-30" and co["pre_chatgpt"]["date"] == "2022-11-30" and co["pre_2025"]["date"] == "2025-01-01"
assert co["pre_2025"]["count"] == 2 and co["pre_chatgpt"]["count"] == 1 and co["pre_chatgpt"]["label"] == "estimated", co
assert json.loads((w / "snocli/measure.json").read_text())["labels"]["vcs_cli"]["label"] == "not_applicable"
# version history per store
vh = d["version_history"]
assert vh["perforce"]["status"] == vh["svn"]["status"] == vh["plastic"]["status"] == "retained_not_exported", vh
assert vh["git"]["status"] == "not_applicable" and vh["local_files"]["status"] == "not_retained"
for sec in ("## 9. Studio data", "## 10. Category status", "## 11. Restrictions and version history", "pre-ChatGPT"):
    assert sec in rep, sec
assert "| perforce history (submitted changes) | 3 |" in rep and "| svn history (revisions) | 2 |" in rep, rep
o = json.loads((w / "oldfmt/measure.json").read_text())
assert o["category_status"]["builds_ci"]["status"] == "exists_inaccessible" and o["cutoffs"]["pre_chatgpt"]["label"] == "unknown"
text = "".join((w / m / f).read_text() for m in ("sout", "snocli", "oldfmt") for f in ("measure.json", "report.md"))
for leak in ("zq", "Zq", "ZQ", "Test Plan", "Lotcheck", "1666", "wc.db", str(w)):
    assert leak not in text, leak
print("selftest: studio assessment (detectors, VCS counts, categories, restrictions, labels, cutoffs, version history) OK")
PYCHK
# Opt-in discovery: synthetic browser history and mail stores under a fake home folder.
H="$WORK/home"
cat > "$R/ZqDocs/zqfounder.mbox" <<'MBOX'
From billing@hubspot.com Mon Jan  6 10:00:00 2020
From: HubSpot Billing <billing@hubspot.com>
To: zq@zq.example
Subject: zq secret subject
Date: Mon, 06 Jan 2020 10:00:00 +0000

zq secret body
MBOX
"$PY" - "$H" <<'EOF'
import datetime as dt, os, sqlite3, sys, pathlib
h = pathlib.Path(sys.argv[1]); sup = h / "Library" / "Application Support"
def chrome(path, visits):
    path.parent.mkdir(parents=True); con = sqlite3.connect(path)
    con.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, visit_count INTEGER)")
    con.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
    for i, (url, years) in enumerate(visits, 1):
        con.execute("INSERT INTO urls VALUES (?, ?, ?)", (i, url, len(years)))
        for y in years:
            us = int((dt.datetime(y, 6, 1) - dt.datetime(1601, 1, 1)).total_seconds() * 1e6)
            con.execute("INSERT INTO visits (url, visit_time) VALUES (?, ?)", (i, us))
    con.commit(); con.close()
chrome(sup / "Google/Chrome/Default/History", [
    ("https://app.hubspot.com/contacts/zq-portal/123", [2021, 2022, 2023]),
    ("https://dashboard.stripe.com/zq-acct/payments", [2024, 2024]),
    ("https://zq-secret.example/path?q=zq", [2020] * 5),
    ("https://slack.com.zq.example/", [2020]), ("https://evil-slack.com/", [2020])])
chrome(sup / "Google/Chrome/Profile 1/History", [("https://zqteam.slack.com/archives/C1", [2022])])
ff = sup / "Firefox/Profiles/zq.default/places.sqlite"; ff.parent.mkdir(parents=True)
con = sqlite3.connect(ff)
con.execute("CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, rev_host TEXT)")
con.execute("CREATE TABLE moz_historyvisits (id INTEGER PRIMARY KEY, place_id INTEGER, visit_date INTEGER)")
con.execute("INSERT INTO moz_places VALUES (1, 'https://mixpanel.com/project/zq', 'moc.lenapxim.')")
for _ in range(2):
    con.execute("INSERT INTO moz_historyvisits (place_id, visit_date) VALUES (1, ?)",
                (int(dt.datetime(2020, 3, 1, tzinfo=dt.timezone.utc).timestamp() * 1e6),))
con.commit(); con.close()
saf = h / "Library/Safari/History.db"; saf.parent.mkdir(parents=True); saf.write_bytes(b"SQLite format 3\0")
os.chmod(saf, 0)   # stands in for a store macOS will not open without Full Disk Access
tb = h / "Library/Thunderbird/Profiles/zq.default/Mail/Local Folders"; tb.mkdir(parents=True)
(tb / "Inbox").write_text(
    "From - Tue Jan 01 00:00:00 2019\nFrom: GitHub <notifications@github.com>\nSubject: zq secret subject\n"
    "Date: Tue, 01 Jan 2019 00:00:00 +0000\n\nzq secret body\nFrom the team\n\n"
    "From - Wed Jan 02 00:00:00 2019\nFrom: Zq Founder <zq@zq.example>\nSubject: zq secret subject\n\nbody\n\n"
    "From - Thu Mar 03 00:00:00 2022\nFrom: Slack <no-reply@slack.com>\nDate: Thu, 03 Mar 2022 00:00:00 +0000\n\nbody\n")
(tb / "Inbox.msf").write_text("// index")
am = h / "Library/Mail/V10/zq-account/INBOX.mbox/Messages"; am.mkdir(parents=True)
msg = b"From: Stripe <receipts@stripe.com>\nDate: Sun, 05 Mar 2023 00:00:00 +0000\nSubject: zq secret subject\n\nzq\n"
(am / "1.emlx").write_bytes(str(len(msg)).encode() + b"\n" + msg)
EOF
D="$HERE/scripts/measure_disk.py"
"$PY" "$D" "$R" --out "$WORK/disc" --no-apps --discover-tools --yes --discover-home "$H" --discover-layout darwin 2>/dev/null
if "$PY" "$D" "$R" --out "$WORK/refused" --no-apps --discover-tools </dev/null 2>/dev/null; then
  echo "discovery ran without consent"; exit 1
fi
test ! -e "$WORK/refused/measure.json"
"$PY" "$D" "$R" --out "$WORK/discdeclined" --no-apps --discover-declined 2>/dev/null
"$PY" - "$WORK" "$HERE" <<'EOF'
import io, json, os, sys, pathlib
w, here = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(here / "scripts"))
import discover_tools as dt_
class Tty(io.StringIO):
    def isatty(self): return True
err = io.StringIO()
assert dt_.ask_consent(Tty("yes\n"), err) is True and dt_.ask_consent(Tty("no\n"), io.StringIO()) is False
assert dt_.ask_consent(io.StringIO("yes\n"), io.StringIO()) is False          # no terminal, no consent
p = err.getvalue()
assert "browser history" in p and "From and Date headers" in p and "nothing leaves" in p and "Full Disk Access" in p
d = json.loads((w / "disc/measure.json").read_text()); rep = (w / "disc/report.md").read_text()
rows = d["tools_detected"]
br = {t["tool"]: t for t in rows if t["source"] == "browser"}
ml = {t["tool"]: t for t in rows if t["source"] == "mail"}
assert set(br) == {"HubSpot", "Stripe", "Slack", "Mixpanel"}, br
assert (br["HubSpot"]["visits"], br["HubSpot"]["first_year"], br["HubSpot"]["last_year"]) == (3, 2021, 2023)
assert (br["Stripe"]["visits"], br["Stripe"]["first_year"]) == (2, 2024) and br["Slack"]["visits"] == 1
assert (br["Mixpanel"]["visits"], br["Mixpanel"]["first_year"]) == (2, 2020)
assert set(ml) == {"GitHub", "Slack", "Stripe", "HubSpot"}, ml
assert (ml["GitHub"]["emails"], ml["GitHub"]["first_year"]) == (1, 2019) and ml["Slack"]["last_year"] == 2022
assert ml["Stripe"]["first_year"] == 2023 and ml["HubSpot"]["first_year"] == 2020
for t in br.values():
    assert set(t) == {"tool", "category", "source", "visits", "first_year", "last_year", "next_step"}, t
for t in ml.values():
    assert set(t) == {"tool", "category", "source", "emails", "first_year", "last_year", "next_step"}, t
assert any(t["source"] == "disk" and t["tool"] == "Slack" for t in rows)
det = d["discover_tools_detail"]
assert det["browsers"]["Chrome"] == "read" and det["browsers"]["Firefox"] == "read", det
assert det["browsers"]["Edge"] == "not_found", det
assert det["mail"]["Apple Mail"] == "read" and det["mail"]["Thunderbird"] == "read", det
assert det["mail"]["mail files on the scanned roots"]["mbox_read"] == 1, det
if os.geteuid() != 0:
    assert det["browsers"]["Safari"] == "not_permitted" and d["discover_tools"] == "partly_not_permitted", det
assert "| HubSpot | CRM | browser | 3 visits | 2021-2023 |" in rep and "| GitHub | Code management | mail | 1 email | 2019 |" in rep, rep
assert "Stripe" not in d["tools_not_detected_by_category"].get("Finance", [])
assert json.loads((w / "discdeclined/measure.json").read_text())["discover_tools"] == "declined"
assert json.loads((w / "out/measure.json").read_text())["discover_tools"] == "not_asked"
assert "declined browser-history" in (w / "discdeclined/report.md").read_text()
text = "".join((w / m / f).read_text() for m in ("disc", "discdeclined") for f in ("measure.json", "report.md"))
for leak in ("zq", "Zq", "example", "hubspot.com", "stripe.com", "slack.com", "mixpanel.com", "github.com", "@",
             "secret subject", "secret body", "zq-secret", "contacts", "payments", "/archives/", "http", "Inbox", "History.db", "places.sqlite",
             "Profile 1", str(w)):
    assert leak not in text, leak
print("selftest: tool discovery (browser history, mail headers, consent) OK")
EOF
# REGEN_EXAMPLES=1 rebuilds examples/ from the discovery run above (synthetic data only; volume size and timing fixed).
if [ -n "${REGEN_EXAMPLES:-}" ]; then
  cp "$WORK/disc/measure.json" "$HERE/examples/measure.json"
  "$PY" - "$HERE/examples/measure.json" <<'PYREGEN'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["volumes"] = [{"capacity_bytes": 500000000000, "used_bytes": 250000000000}]
d["totals"]["seconds"] = 0.0
d["measured_at"] = "2026-11-27T19:20:59Z"
d["machine"]["os"] = "Darwin"
json.dump(d, open(p, "w"), indent=2); open(p, "a").write("\n")
PYREGEN
  "$PY" "$HERE/scripts/record_tools.py" --out "$HERE/examples" HubSpot Stripe "Google Analytics" --unlisted 1 \
    --category telemetry=self_reported --category player_support_community=confirmed_not_used 2>/dev/null
  echo "selftest: examples regenerated"
fi
# 0.5.0: shallow clones, bulk-copied modification times, privacy of label and tags
X="$WORK/fix05"; mkdir -p "$X/src" "$X/disk/old"
( cd "$X/src" && git init -q -b main && for i in 1 2 3; do echo "$i" > f$i.txt; git add -A; git -c user.name=a -c user.email=a@b commit -qm "c$i"; done )
git clone -q --depth 1 "file://$X/src" "$X/disk/shallow"
for i in $(seq 1 20); do echo "doc $i" > "$X/disk/old/note$i.txt"; done
"$PY" - "$X/disk/old" <<'PYT'
import os, sys, time
t = time.mktime((2018, 5, 1, 10, 0, 0, 0, 0, -1))
for f in os.listdir(sys.argv[1])[:5]:
    os.utime(os.path.join(sys.argv[1], f), (t, t))
PYT
"$PY" "$HERE/scripts/measure_disk.py" "$X/disk" --out "$X/o" --no-apps 2>/dev/null
if "$PY" "$HERE/scripts/measure_disk.py" "$X/disk" --out "$X/o-bad" --no-apps --label "jo@example.org" 2>/dev/null; then echo "email label accepted"; exit 1; fi
if "$PY" "$HERE/scripts/measure_disk.py" "$X/disk" --out "$X/o-bad" --no-apps --tag 'D:\Users\jo\disk' 2>/dev/null; then echo "Windows path tag accepted"; exit 1; fi
"$PY" - "$X/o/measure.json" <<'PYC'
import json, sys
d = json.load(open(sys.argv[1]))
vh = d["version_history"]["git"]
assert d["git"]["shallow"] == 1 and vh["label"] != "verified" and vh["status"] == "retained_not_exported", vh
assert d["dates"]["bulk_copy_suspected"] is True and "bulk copy" in d["cutoffs"]["pre_2025"].get("note", ""), (d["dates"], d["cutoffs"])
print("selftest: 0.5.0 shallow clones, bulk copies and privacy OK")
PYC
# 0.5.1: overlapping roots, hard links, sparse files, earlier results kept, labels and tags
D="$WORK/fix051"; mkdir -p "$D/root/inner" "$D/other"
"$PY" - "$D" <<'PYF'
import os, sys, pathlib
d = pathlib.Path(sys.argv[1])
(d / "root/inner/a.csv").write_bytes(b"x" * 5000)
os.link(d / "root/inner/a.csv", d / "root/b.csv")                      # the same file under two names
with open(d / "root/sparse.sqlite", "wb") as f:                          # 64 MB listed, almost nothing on disk
    f.seek(64 * 2**20); f.write(b"\0")
(d / "other/c.csv").write_bytes(b"y" * 100)
PYF
"$PY" "$HERE/scripts/measure_disk.py" "$D/root" "$D/root/inner" --out "$D/o" --no-apps --no-tools 2>/dev/null
"$PY" "$HERE/scripts/measure_disk.py" "$D/other" --out "$D/o" --no-apps --no-tools 2>/dev/null
for bad in "src:/home/jane/disk" "https://example.com/x" "owner:Jane Roe"; do
  if "$PY" "$HERE/scripts/measure_disk.py" "$D/other" --out "$D/bad" --no-apps --no-tools --tag "$bad" 2>/dev/null; then echo "tag accepted: $bad"; exit 1; fi
done
if "$PY" "$HERE/scripts/measure_disk.py" "$D/other" --out "$D/bad" --no-apps --no-tools --label "rahul-laptop" 2>/dev/null; then echo "label with a name accepted"; exit 1; fi
"$PY" - "$D" <<'PYC'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
prev = list((d / "o/previous").glob("*/measure.json"))
assert len(prev) == 1, "the first run's result (other drives) must be kept, not overwritten"
r = json.loads(prev[0].read_text())
t = r["totals"]
assert t["roots"] == 1, ("a root inside another is scanned once", t)
assert t["files_scanned"] == 2 and t["hardlinked_files_counted_once"] == 1, t
assert t["apparent_bytes"] >= 64 * 2**20 and t["bytes_scanned"] < 2**20, ("sparse file counted by what it holds", t)
assert t["sparse_or_compressed_files"] >= 1, t
now = json.loads((d / "o/measure.json").read_text())
assert now["totals"]["files_scanned"] == 1 and now["roots_id"] != r["roots_id"]
print("selftest: 0.5.1 overlapping roots, hard links, sparse files, earlier results kept, labels OK")
PYC

# 0.5.2: the output folder inside a root, a folder with no permissions, 1970 times, owner-only "inspected".
Q="$WORK/fix052"; mkdir -p "$Q/root/docs" "$Q/root/locked" "$Q/root/out"
for i in 1 2 3 4 5 6; do printf "doc $i\n" > "$Q/root/docs/d$i.md"; done
printf "x\n" > "$Q/root/locked/secret.md"; printf "old\n" > "$Q/root/docs/epoch.md"
"$PY" -c "import os,sys; [os.utime(os.path.join(sys.argv[1], f), (1_600_000_000 + i * 864000,) * 2) for i, f in enumerate(sorted(os.listdir(sys.argv[1])))]; os.utime(os.path.join(sys.argv[1], 'epoch.md'), (0, 0))" "$Q/root/docs"
printf "prior output\n" > "$Q/root/out/stale-note.md"
chmod 000 "$Q/root/locked"
"$PY" "$HERE/scripts/measure_disk.py" "$Q/root" --out "$Q/root/out" --label q --no-apps --no-tools \
  --category audio=inspected 2>/dev/null
chmod 755 "$Q/root/locked"
"$PY" - "$Q" <<'PYQ'
import json, pathlib, sys, os
q = pathlib.Path(sys.argv[1])
d = json.loads((q / "root/out/measure.json").read_text())
t = d["totals"]
assert t["output_folder_excluded"] is True and t["files_scanned"] == 7, ("the output folder is not counted", t)
if os.geteuid() != 0:
    assert t["unreadable_dirs"] == 1 and d["labels"]["totals.files_scanned"]["label"] == "estimated", t
assert t["undated_files"] == 1, ("a 1970 time is undated", t)
docs = d["categories"]["documents"]
assert docs["pre_cutoff_files"] == 6 and docs.get("undated_files") == 1, docs
cs = d["category_status"]
assert cs["audio"]["status"] == "inspected" and cs["audio"]["label"] == "self_reported", ("owner-only inspected", cs["audio"])
print("selftest: 0.5.2 output folder excluded, unreadable folders, undated files, owner-only inspected OK")
PYQ
# 0.5.3: --max-files below 1 is refused; a sparse file on macOS is not a cloud placeholder; report.md is UTF-8 on an
# ascii console; product-style labels pass
rc=0; "$PY" "$HERE/scripts/measure_disk.py" "$R" --out "$WORK/mf0" --no-apps --max-files 0 >/dev/null 2>&1 || rc=$?
[ $rc -eq 2 ] || { echo "FAIL - --max-files 0 must be refused"; exit 1; }
SP="$WORK/sparse"; mkdir -p "$SP"; "$PY" -c 'import sys; f=open(sys.argv[1],"wb"); f.truncate(50*1024*1024); f.close()' "$SP/big.img"
printf 'café ünïcode\n' > "$SP/notes-é.txt"
PYTHONIOENCODING=ascii "$PY" "$HERE/scripts/measure_disk.py" "$SP" --out "$WORK/sp-out" --no-apps --label zara-fashion-game > "$WORK/sp.log" 2>&1 || { cat "$WORK/sp.log"; exit 1; }
"$PY" - "$WORK/sp-out/measure.json" <<'PYQ'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
t = d["totals"]
if sys.platform == "darwin":
    assert t["cloud_placeholders_not_read"] == 0, ("a sparse file is not a cloud placeholder", t["cloud_placeholders_not_read"])
assert t["bytes_scanned"] < 10 * 1024 * 1024, ("a sparse file counts what it holds", t["bytes_scanned"])
assert d["label"] == "zara-fashion-game"
print("selftest: 0.5.3 max-files, sparse files, ascii console, product labels OK")
PYQ
echo "selftest: passed"
