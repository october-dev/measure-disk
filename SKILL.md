---
name: measure-disk
description: Scan a laptop, PC or drive locally and write a data manifest - source code and git repos (including repos with no remote), documents, spreadsheets, email archives and local mail stores, Slack/Takeout/Discord/Notion exports, databases, datasets, design, 3D, CAD and game files, audio and video - plus which work apps and cloud sync folders are present, which of 226 buyer-requested tools (Slack, Jira, HubSpot, QuickBooks, Unity ...) leave traces on disk, and what to export next. Counts only, into measure.json + report.md. Use when the user asks "what data do we have", "audit this laptop/disk/backup drive", "inventory our data", "is there anything sellable on this machine", or before running measure-code, measure-data or measure-art. Never emits file names, paths or content.
---

# measure-disk

Finds every kind of sellable data **on this machine** and says what to do next. The script walks folders using file metadata (name, extension, size, dates). To recognise tools it also reads, in memory only, the member list of `.zip` files, the header line of `.csv` files and the first 4 KB of a few dump formats; it never reads documents, mail or database contents. It makes no network calls. `<skill-dir>` below is the folder holding this SKILL.md.

## Steps

1. **Pick the roots.** Default is the home folder. Ask about other places data lives: external and backup drives (`/Volumes/...`, `D:\`), NAS mounts, old-laptop folders copied over. One run can take several roots. Use one run per **machine or drive** you want to show separately, with `--label`.
2. **Quick look (optional).** For a big drive, run with `--max-files 200000` first to see the shape in a minute or two.
3. **Full run:**
   ```bash
   python3 <skill-dir>/scripts/measure_disk.py [<root> ...] --out <out-dir> --label <label> [--tag company:<name>] [--cutoff 2025-01-01]
   ```
   Add `--no-apps` when the roots are someone else's drive, so the apps and mail on *this* machine are not reported. For large disks, run in the background (`nohup ... > run.log 2>&1 &`); it prints progress every 10 seconds.
4. **Cloud placeholders.** If `cloud_placeholders_not_read` is large, the user's Dropbox, Drive, OneDrive or iCloud files are online-only. Ask them to make the folders available offline and run again.
5. **Review with the user.** Read `report.md` together: the data types table, git repos with no remote, exports found, local mail, the apps list and **Tools detected** (tool, category, evidence count and next step, matched from the `local_signals` in [`docs/tools.json`](docs/tools.json)).
6. **Ask about the tools not detected.** Cloud-only tools (most CRMs, finance, analytics and support tools) leave nothing on disk, so the scan cannot see them. Take `tools_not_detected_by_category` from `measure.json` and show the user the categories with a few example tools each (not all rows unless they ask), then ask: *"Which of these do you also use?"* Record the answer, using tool names exactly as in the list:
   ```bash
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> "HubSpot" "Stripe" [--unlisted 2]
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> --none       # uses none of them
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> --declined   # did not want to answer
   ```
   This writes `tools_owner_reported` (source `owner`) into `measure.json`, separate from `tools_detected` (source `disk`), and re-renders the report. Tools the user names that are not on the list are passed as a count with `--unlisted`, never by name. If a name is refused, the script suggests the closest list names; confirm with the user.
7. **Next steps.** Follow the report's list: `measure-code` on the repos, `measure-data` on mail, exports, documents and databases, `measure-art` on design, 3D and game files, export data from the listed work apps, and follow the next step of every detected or owner-reported tool (for example `measure-data → slack`).

## Hard rules

- Read-only. Never move, rename, open or upload files.
- Never list file or folder names or paths in the chat or the report. If the user asks where the data is, answer with counts and let them name the folders themselves.
- Never read mail, chat or database contents. Count files only.
- Tool evidence is a count. Never tell the user which file or folder matched a tool; if they ask, let them look themselves.
- Record owner-reported tools only from the public list. Do not write internal or unlisted tool names into any output.
