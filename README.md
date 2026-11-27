# measure-disk

An agent skill for Claude Code, Codex, Grok, Hermes and other coding agents that scans a laptop, PC or drive **on your own machine** and writes a manifest of every kind of data on it that AI labs buy: source code and git history, documents, spreadsheets, email archives, chat exports, databases, datasets, design and 3D files, game projects, audio and video. It also tells you which of the 226 tools data buyers ask about (Slack, Jira, HubSpot, QuickBooks, Unity ...) leave traces on the disk, and asks about the rest. It never writes a file name, a path or any content.

It is for teams that don't know what data they have. Run it on the founder's laptop, the old office PC or the backup drive in a drawer, and in a few minutes you get a list of what's there and what to measure next.

Part of the October measurement skills: [measure-code](https://github.com/october-dev/measure-code) · [measure-data](https://github.com/october-dev/measure-data) · [measure-art](https://github.com/october-dev/measure-art) · **measure-disk**

## Install

Requires Python 3.9+. No pip packages. Works on macOS, Windows and Linux.

This is a plain agent skill: [`SKILL.md`](SKILL.md) holds the instructions and `scripts/` holds the tools, so any coding agent that can read files and run Python can use it.

- **Claude Code**: clone it into your skills folder and it is picked up as the `measure-disk` skill:
  ```bash
  git clone https://github.com/october-dev/measure-disk ~/.claude/skills/measure-disk
  ```
- **Codex**: clone it into the Codex skills folder:
  ```bash
  git clone https://github.com/october-dev/measure-disk ~/.codex/skills/measure-disk
  ```
  Or clone it anywhere and point Codex at `SKILL.md`. When Codex works inside the repo, it reads `AGENTS.md`, which points to `SKILL.md`.
- **Grok, Hermes and other agents**: clone it anywhere and tell the agent: *"Read `<path>/SKILL.md` and follow it."*

The commands below use `$SKILL` for the folder you cloned into, for example `SKILL=~/.claude/skills/measure-disk`.

## Use

In your coding agent (Claude Code, Codex, Grok, Hermes ...):

> Use measure-disk on this laptop and on /Volumes/OldBackup, label it founder-laptop

Or run it directly. With no folders it scans your home folder:

```bash
python3 $SKILL/scripts/measure_disk.py --out ./measure-out/disk --label founder-laptop
python3 $SKILL/scripts/measure_disk.py /Volumes/OldBackup --out ./measure-out/backup --no-apps
```

Want a quick look first? Add `--max-files 200000`.

Output:

```
measure-out/disk/
├── measure.json   # schema october.measure/v1, kind "disk"
└── report.md      # the data manifest, with next steps
```

## What it finds

| | how |
|---|---|
| **Data by type** | 17 types (code, documents, spreadsheets, presentations, email archives, databases, datasets, notebooks, design, 3D and CAD, game assets, images, video, audio, logs, archives, disk images), each with files, bytes, years, size bands and the share older than a cutoff |
| **Git repositories** | count, size of history, how many have no remote (code that may exist nowhere else), first and last activity by year |
| **Projects** | JavaScript, Python, Rust, Go, Java/Android, iOS/Xcode, .NET, Flutter, Unity, Unreal and Godot projects, from their marker files |
| **Exports** | Slack workspace exports, Google Takeout, Discord data packages, WhatsApp, Telegram and ChatGPT exports, and folders that look like Notion exports |
| **Local mail** | message files in Apple Mail, Outlook and Thunderbird stores (counted, never opened) |
| **Tools detected** | the `local_signals` of the buyer tool list: export folders and zips (Slack, Discord, ChatGPT, Notion, Jira, Confluence), CSV headers (HubSpot, Salesforce, Shopify, Stripe, PayPal, Mailchimp, Jira, Asana), file types (QuickBooks `.qbw/.qbb`, `.mbox/.pst/.ost`, SQL dumps, `.fig`, `.blend`, Power BI, Tableau), Unity, Unreal and Godot projects, Perforce and SVN metadata, and desktop-app data folders that hold message or meeting caches (Slack, Discord, Teams, Zoom, Telegram, WhatsApp). Each tool gets a category, an evidence count and its next step, e.g. `measure-data → slack` |
| **Work apps and sync** | Slack, Discord, Teams, Zoom, Notion, Linear, Figma, Outlook, Docker, database clients, Unity, Unreal, Blender, Adobe, Dropbox, Google Drive, OneDrive, Box, iCloud. Each one tells you which account to export next |

### Opt-in: tool discovery from browser history and mail

`--discover-tools` also reads, locally and read-only, the browser history of Chrome, Edge, Brave, Arc, Firefox and Safari (each database is copied to a temporary folder first, since browsers lock it, and deleted afterwards) and the From and Date headers of local mail (Apple Mail, Thunderbird, Outlook for Mac message sources, and `.mbox` / `.eml` files found on the scanned roots; `.pst` and `.ost` are counted but not readable without extra libraries). Visits are matched against each tool's `domains` and mail against its `mail_domains` in [`docs/tools.json`](docs/tools.json). Only the tool name, category, a visit or email count and the first and last year are written, as `browser` or `mail` rows in Tools detected. URLs, hosts, paths, subjects, bodies and addresses are never written, and nothing leaves the machine.

It needs explicit consent, twice: the flag, and a yes. At a terminal the script prints what it will read and write and waits for `yes`. Non-interactive runs (agents) must pass `--discover-tools --yes`, which the agent only does after the user agreed in chat; without it the script refuses. `--discover-declined` records `discover_tools: declined`.

On macOS, Safari history and Apple Mail need **Full Disk Access**: System Settings > Privacy & Security > Full Disk Access, turn on the terminal or agent app, restart it. Turn it off again there to revoke it. Without it those stores are recorded as `not_permitted` and the run carries on.

Browser automation (browser-use, computer use) is not part of measure-disk. It never opens a browser or logs in to an account. At most, a later, user-supervised helper may export data from a tool.

Cloud-only tools leave nothing on disk. The report lists the categories of tools it did **not** see, and the agent asks *"which of these do you also use?"*. The answers are recorded with `scripts/record_tools.py` as `tools_owner_reported` in `measure.json`, kept separate from `tools_detected`.

The report ends with **next steps**: which repos go to `measure-code`, which files and exports go to `measure-data`, which creative files go to `measure-art`, and which apps to export from.

Dependencies, caches, build output, hidden folders and app bundles are skipped. App internals in `~/Library` and `AppData` are skipped unless you pass `--include-system-data`.

## The tool list

[`docs/tools.json`](docs/tools.json) is a vendored copy of the master list in [measure-data](https://github.com/october-dev/measure-data/blob/main/docs/TOOLS.md) (226 tools, 13 categories, 45 with `local_signals`). Change the list there, then refresh the copy with `python3 scripts/vendor_tools.py <path-to-measure-data>`, which also updates the checked-in hash in `docs/tools.json.sha256`. The selftest fails when the copy and the hash disagree. See [`docs/TOOLS.md`](docs/TOOLS.md).

## Privacy

- No network calls. Read-only. Browser history and mail headers are read only with `--discover-tools` and an explicit yes.
- File metadata is read: name and extension (in memory, to classify), size and dates. To recognise tools it also reads, in memory, the member list of `.zip` files, the header line of `.csv` files and the first 4 KB of `.sql`, `.dump`, `.backup` and `.xml` files. `--no-peek` turns that off and matches names only. Mail, chat and database contents are never read.
- Never emitted: file or folder names, paths, repository URLs, email addresses or any content. Tools are reported as a list name, a category and a count.
- `--app-data-dir DIR` checks a copied user profile's app-data folder instead of this machine's; `--no-tools` skips tool detection.
- Cloud-only placeholders (iCloud, Dropbox, OneDrive, Google Drive) are counted, not read, so nothing is downloaded.
- `--no-apps` skips the installed-app and local-mail checks, for when you scan someone else's drive.

## Test

```bash
bash tests/selftest.sh
PY=/usr/bin/python3 bash tests/selftest.sh
MEASURE_DATA_DIR=../measure-data bash tests/selftest.sh   # also compare with a measure-data checkout
```

It checks the vendored tool list against its hash, runs opt-in discovery on synthetic Chrome, Firefox and Safari history and Thunderbird, Apple Mail and mbox mail (including a store that is not permitted and the consent refusal), builds a synthetic laptop (code, documents, an mbox, a Slack export folder and zip, a Unity project, a HubSpot CSV, a QuickBooks file, a Postgres dump and fake app-data folders), checks the counts and detected tools, records owner-reported tools, and checks that no name, path or content leaks into the output.

## License

MIT
