---
name: measure-disk
description: Scan a laptop, PC or drive locally and write a data manifest - source code and git repos (including repos with no remote), documents, spreadsheets, email archives and local mail stores, Slack/Takeout/Discord/Notion exports, databases, datasets, design, 3D, CAD and game files, audio and video - plus which work apps and cloud sync folders are present and what to export next. Counts only, into measure.json + report.md. Use when the user asks "what data do we have", "audit this laptop/disk/backup drive", "inventory our data", "is there anything sellable on this machine", or before running measure-code, measure-data or measure-art. Never emits file names, paths or content.
---

# measure-disk

Finds every kind of sellable data **on this machine** and says what to do next. The script walks folders using file metadata only (extension, size, dates) and never opens a file's content. It makes no network calls. `<skill-dir>` below is the folder holding this SKILL.md.

## Steps

1. **Pick the roots.** Default is the home folder. Ask about other places data lives: external and backup drives (`/Volumes/...`, `D:\`), NAS mounts, old-laptop folders copied over. One run can take several roots. Use one run per **machine or drive** you want to show separately, with `--label`.
2. **Quick look (optional).** For a big drive, run with `--max-files 200000` first to see the shape in a minute or two.
3. **Full run:**
   ```bash
   python3 <skill-dir>/scripts/measure_disk.py [<root> ...] --out <out-dir> --label <label> [--tag company:<name>] [--cutoff 2025-01-01]
   ```
   Add `--no-apps` when the roots are someone else's drive, so the apps and mail on *this* machine are not reported. For large disks, run in the background (`nohup ... > run.log 2>&1 &`); it prints progress every 10 seconds.
4. **Cloud placeholders.** If `cloud_placeholders_not_read` is large, the user's Dropbox, Drive, OneDrive or iCloud files are online-only. Ask them to make the folders available offline and run again.
5. **Review with the user.** Read `report.md` together: the data types table, git repos with no remote, exports found, local mail, and the apps list.
6. **Next steps.** Follow the report's list: `measure-code` on the repos, `measure-data` on mail, exports, documents and databases, `measure-art` on design, 3D and game files, and export data from the listed work apps.

## Hard rules

- Read-only. Never move, rename, open or upload files.
- Never list file or folder names or paths in the chat or the report. If the user asks where the data is, answer with counts and let them name the folders themselves.
- Never read mail, chat or database contents. Count files only.
