---
name: measure-disk
description: Scan a laptop, PC or drive locally and write a data manifest - source code and git repos (including repos with no remote), documents, spreadsheets, email archives and local mail stores, Slack/Takeout/Discord/Notion exports, databases, datasets, design, 3D, CAD and game files, audio and video - plus game-studio evidence (build and CI logs, crash dumps, profiling captures, QA and certification documents, Wwise/FMOD, localisation, engine content counts, Perforce/SVN/Plastic workspaces with opt-in read-only history counts), a status for every studio data category, restriction flags, version-history availability, pre-2025 and pre-ChatGPT shares and a label on every number, plus which work apps and cloud sync folders are present, which of 249 buyer-requested tools (Slack, Jira, HubSpot, QuickBooks, Unity ...) leave traces on disk, and what to export next. Counts only, into measure.json + report.md. Use when the user asks "what data do we have", "audit this laptop/disk/backup drive", "inventory our data", "is there anything sellable on this machine", or before running measure-code, measure-data or measure-art. Never emits file names, paths or content.
---

# measure-disk

Finds every kind of sellable data **on this machine** and says what to do next. The script walks folders using file metadata (name, extension, size, dates). To recognise tools it also reads, in memory only, the member list of `.zip` files, the header line of `.csv` files and the first 4 KB of a few dump formats; it never reads documents, mail or database contents. It makes no network calls itself; only the opt-in `--vcs-cli` runs the installed version-control clients, which contact their own servers. `<skill-dir>` below is the folder holding this SKILL.md.

## Steps

1. **Pick the roots.** Default is the home folder. Ask about other places data lives: external and backup drives (`/Volumes/...`, `D:\`), NAS mounts, old-laptop folders copied over. One run can take several roots. Use one run per **machine or drive** you want to show separately, with `--label`.
2. **Full run** (always, unless the user explicitly asks for a quick look):
   ```bash
   python3 <skill-dir>/scripts/measure_disk.py [<root> ...] --out <out-dir> --label <label> [--tag company:<name>] \
       [--cutoff 2025-01-01] [--cutoff-early 2022-11-30] [--ownership own|client_owned|unclear] [--flag <name>] \
       [--vcs-cli] [--discover-tools --yes | --discover-declined]
   ```
   Simple mode (optional): a fast sampled pass, used only when asked to do a quick look. Here that is `--max-files N`, which stops early and labels the totals `estimated`. Do not choose it on your own.
   - **Restrictions (record, don't rule).** Ownership defaults to `own`. Ask whether the disk holds client-owned work, platform-holder NDA material, third-party middleware or bought assets, player or staff personal data, or secrets, and pass `--ownership` and `--flag client_owned|platform_nda|third_party_middleware|player_personal_data|staff_personal_data|secrets` (or `NAME=no`) as the user says. Credential-like file names, certification documents and middleware projects set flags on their own, labelled `estimated`.
   - **Version-control history (opt-in).** If the report shows Perforce, SVN or Plastic workspaces, ask before passing `--vcs-cli`: it runs `p4 changes -s submitted`, `svn log --quiet` and `cm find changeset` read-only in each workspace, which contacts that server with the user's existing login. Only counts are written.
   Add `--no-apps` when the roots are someone else's drive, so the apps and mail on *this* machine are not reported. For large disks, run in the background (`nohup ... > run.log 2>&1 &`); it prints progress every 10 seconds.
   **Optional: tool discovery from browser history and mail.** Before the full run, ask the user in chat, in plain words, for example: *"I can also check your browser history and the sender lines of your local mail to see which work tools you use, like HubSpot or Stripe. Only tool names and counts are written down, and nothing leaves this computer. OK?"* Only after a clear yes, add `--discover-tools --yes` to the command (your shell is not interactive, so the script's own yes prompt cannot reach the user; `--yes` records that they agreed in chat). If they say no or are unsure, do not pass it; add `--discover-declined` so `measure.json` records `discover_tools: declined`. Without `--yes` and without a terminal, the script refuses to run discovery.
   - On macOS, Safari history and Apple Mail are protected. macOS may show a prompt, or the script records `not_permitted` for that store and carries on. To allow it, the user opens System Settings > Privacy & Security > Full Disk Access and turns on the app the agent runs in (Terminal, iTerm, or the agent's desktop app), then restarts that app. To revoke it, turn the switch off or remove the app from the list. Do not push the user to grant it; Chrome, Edge, Brave, Arc, Firefox and Thunderbird usually work without it.
   - Browser automation (browser-use, computer use or similar) is **not** part of this skill. Never open the user's browser or log in to their accounts to find tools. At most, a later, separate helper may export data from a tool while the user watches and approves each step.
3. **Cloud placeholders.** If `cloud_placeholders_not_read` is large, the user's Dropbox, Drive, OneDrive or iCloud files are online-only. Ask them to make the folders available offline and run again.
4. **Review with the user.** Read `report.md` together: the data types table, the studio data, the category status, restrictions and version history, git repos with no remote, exports found, local mail, the apps list and **Tools detected** (tool, category, how it was found, evidence count, years and next step). `disk` rows come from the `local_signals` in [`docs/tools.json`](docs/tools.json); `browser` and `mail` rows, if the user agreed to discovery, from its `domains` and `mail_domains` (visits or emails per tool, first and last year).
5. **Ask about the tools not detected.** Cloud-only tools (most CRMs, finance, analytics and support tools) leave nothing on disk, so the scan cannot see them. Take `tools_not_detected_by_category` from `measure.json` and show the user the categories with a few example tools each (not all rows unless they ask), then ask: *"Which of these do you also use?"* Record the answer, using tool names exactly as in the list:
   ```bash
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> "HubSpot" "Stripe" [--unlisted 2]
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> --none       # uses none of them
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> --declined   # did not want to answer
   ```
   Then go through the 18 studio categories in the report that are still `unknown` and record the answers (`inspected` only comes from measurements):
   ```bash
   python3 <skill-dir>/scripts/record_tools.py --out <out-dir> --category profiling=confirmed_not_used --category telemetry=self_reported
   ```
   Statuses: `inspected`, `exists_inaccessible`, `self_reported`, `confirmed_not_used`, `unknown`. A category is never dropped. Detected tools mark their category `exists_inaccessible` (the tool exists, its data was not measured here) and owner-reported tools `self_reported`, through `studio_category_map` in the tool list.
   This writes `tools_owner_reported` (source `owner`) into `measure.json`, separate from `tools_detected` (source `disk`), and re-renders the report. Tools the user names that are not on the list are passed as a count with `--unlisted`, never by name. If a name is refused, the script suggests the closest list names; confirm with the user.
6. **Next steps.** Follow the report's list: `measure-code` (0.8.2 or later) on the repos, which first fetches every branch from the repo's own remote and counts all branches, so a repo found on a disk that also lives on a host is measured at its latest (a shallow clone found here holds only part of its history, and the report says so); `measure-data` on mail, exports, documents and databases, `measure-art` on design, 3D and game files, export data from the listed work apps, and follow the next step of every detected or owner-reported tool (for example `measure-data → slack`).

## Hard rules

- Read-only. Never move, rename, open or upload files.
- Never list file or folder names or paths in the chat or the report. If the user asks where the data is, answer with counts and let them name the folders themselves.
- Never read mail, chat or database contents. Count files only. The one exception is opt-in discovery, which reads browser-history hosts and mail From/Date headers after the user said yes, and writes only tool names, counts and years.
- Never quote a URL, web address, sender address or subject to the user, even from discovery.
- Tool evidence is a count. Never tell the user which file or folder matched a tool; if they ask, let them look themselves.
- Record owner-reported tools only from the public list. Do not write internal or unlisted tool names into any output.
