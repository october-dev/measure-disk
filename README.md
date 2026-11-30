# measure-disk

An agent skill for Claude Code, Codex, Grok, Hermes and other coding agents that scans a laptop, PC or drive **on your own machine** and writes a manifest of every kind of data on it that AI labs buy: source code and git history, documents, spreadsheets, email archives, chat exports, databases, datasets, design and 3D files, game projects, audio and video. It also tells you which of the 249 tools data buyers ask about (Slack, Jira, HubSpot, QuickBooks, Unity ...) leave traces on the disk, and asks about the rest. It never writes a file name, a path or any content.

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

Full runs are the default. Simple mode (optional): a fast sampled pass, used only when asked to do a quick look; here that is `--max-files N` (1 or more), which stops early and labels the totals `estimated`.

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

### Studio assessment

| | how |
|---|---|
| **Studio data** (`studio`) | build and CI logs, CI configs, Jenkins homes and Horde/UGS traces; crash dumps, crash reports and Sentry/Crashlytics-style exports; profiling captures (`.utrace`, PIX, RenderDoc `.rdc`, Tracy, Superluminal, Unity profiler); QA and certification documents (test plans, TRC/XR/Lotcheck) by file name; Wwise `.wproj`, FMOD `.fspro` and sound banks; localisation (`.po`, XLIFF, Ink, Yarn, Apple strings, string-table CSVs by header); engine content counts (`.uasset`, `.umap`, `.unity`, `.prefab`, `.tscn`); Perforce, SVN and Plastic workspaces |
| **VCS history** (`vcs_cli`, opt-in `--vcs-cli`) | read-only `p4 changes -s submitted`, `svn log --quiet` and `cm find changeset` in each workspace found, if the client is installed. The largest count per tool is kept (workspaces of one server would repeat it). The clients contact their own servers with the user's existing login |
| **Category status** (`category_status`) | all 18 studio data categories, each `inspected`, `exists_inaccessible`, `self_reported`, `confirmed_not_used` or `unknown`; never dropped. Owner answers: `--category KEY=STATUS` or `record_tools.py --category` |
| **Restriction flags** (`restrictions`) | client-owned, platform NDA, third-party middleware, player and staff personal data, secrets: recorded, not ruled on. Ownership defaults to `own`; `--ownership` and `--flag` take the owner's answers |
| **Version history** (`version_history`) | per store: git, Perforce, SVN, Plastic, cloud sync, local files |
| **Labels and cutoffs** (`labels`, `cutoffs`) | every number is verified, estimated (with a method), self-reported, unknown (null, never 0) or not applicable; shares of files before 2025-01-01 (`--cutoff`) and before ChatGPT, 2022-11-30 (`--cutoff-early`) |

### Opt-in: tool discovery from browser history and mail

`--discover-tools` also reads, locally and read-only, the browser history of Chrome, Edge, Brave, Arc, Firefox and Safari (each database is copied to a temporary folder first, since browsers lock it, and deleted afterwards) and the From and Date headers of local mail (Apple Mail, Thunderbird, Outlook for Mac message sources, and `.mbox` / `.eml` files found on the scanned roots; `.pst` and `.ost` are counted but not readable without extra libraries). Visits are matched against each tool's `domains` and mail against its `mail_domains` in [`docs/tools.json`](docs/tools.json). Only the tool name, category, a visit or email count and the first and last year are written, as `browser` or `mail` rows in Tools detected. URLs, hosts, paths, subjects, bodies and addresses are never written, and nothing leaves the machine.

It needs explicit consent, twice: the flag, and a yes. At a terminal the script prints what it will read and write and waits for `yes`. Non-interactive runs (agents) must pass `--discover-tools --yes`, which the agent only does after the user agreed in chat; without it the script refuses. `--discover-declined` records `discover_tools: declined`.

On macOS, Safari history and Apple Mail need **Full Disk Access**: System Settings > Privacy & Security > Full Disk Access, turn on the terminal or agent app, restart it. Turn it off again there to revoke it. Without it those stores are recorded as `not_permitted` and the run carries on.

Browser automation (browser-use, computer use) is not part of measure-disk. It never opens a browser or logs in to an account. At most, a later, user-supervised helper may export data from a tool.

Cloud-only tools leave nothing on disk. The report lists the categories of tools it did **not** see, and the agent asks *"which of these do you also use?"*. The answers are recorded with `scripts/record_tools.py` as `tools_owner_reported` in `measure.json`, kept separate from `tools_detected`.

The report ends with **next steps**: which repos go to `measure-code`, which files and exports go to `measure-data`, which creative files go to `measure-art`, and which apps to export from.

Dependencies, caches, build output, hidden folders and app bundles are skipped. App internals in `~/Library` and `AppData` are skipped unless you pass `--include-system-data`.

## The tool list

[`docs/tools.json`](docs/tools.json) is a vendored copy of the master list in [measure-data](https://github.com/october-dev/measure-data/blob/main/docs/TOOLS.md) (249 tools, 13 categories, 51 with `local_signals`, plus `connector_prompts` and `studio_category_map`). Change the list there, then refresh the copy with `python3 scripts/vendor_tools.py <path-to-measure-data>`, which also updates the checked-in hash in `docs/tools.json.sha256` and copies measure-data's studio file detectors (`scripts/studio_signals.py`). The selftest fails when the copy and the hash disagree. See [`docs/TOOLS.md`](docs/TOOLS.md).

## Folders, dates and owner answers (0.5.2)

- An output folder inside a scanned root is never counted (`totals.output_folder_excluded`).
- A folder that can't be read (no permissions) is counted in `totals.unreadable_dirs`, the run carries on, and the totals are labelled estimated (a floor).
- A file with an unset or impossible time (1970, the far future) is undated (`totals.undated_files`, per category `undated_files`) and left out of the cutoffs, instead of counting as "before 2025".
- A category the owner calls inspected, but this scan did not measure, is labelled `self_reported`.
- A scan of other drives into the same `--out` keeps the earlier result in `previous/` and says so (`previous_results`, and a line in the report). Results are not merged across runs: scan every drive in one run (several roots) for one combined total.

## Counting once (0.5.1)

A root inside another root is scanned once, a folder reached twice (bind mounts, overlapping roots) is skipped the second time, and a file with several hard links counts once. Sparse and compressed files count by the space they take (`apparent_bytes` keeps the listed sizes). A result for a different set of drives is never overwritten: it moves to `<out>/previous/`. When a bulk copy reset the dates, the cutoff shares are null with label `unknown`, never 0. `--label` and `--tag` refuse URLs, rooted file paths and person names.

## Dates and history (0.5.0)

- A git repository that is a shallow clone (`git clone --depth`) is counted in `git.shallow`, and its version history is labelled estimated, not "full history, verified".
- When half or more of the dated files fall in minute bursts (a bulk copy that reset modification times), `dates.bulk_copy_suspected` is true and the cutoffs carry a note.
- The output check refuses an email address, an absolute path (Unix or Windows) or a secret anywhere, `--label` and `--tag` included.

## Privacy

- No network calls, except the opt-in `--vcs-cli`, whose `p4`, `svn` and `cm` clients query their own servers read-only. Read-only. Browser history and mail headers are read only with `--discover-tools` and an explicit yes.
- File metadata is read: name and extension (in memory, to classify), size and dates. To recognise tools it also reads, in memory, the member list of `.zip` files, the header line of `.csv` files and the first 4 KB of `.sql`, `.dump`, `.backup` and `.xml` files. `--no-peek` turns that off and matches names only. Mail, chat and database contents are never read.
- Never emitted: file or folder names, paths, repository URLs, email addresses or any content. Tools are reported as a list name, a category and a count.
- `--app-data-dir DIR` checks a copied user profile's app-data folder instead of this machine's; `--no-tools` skips tool detection.
- Cloud-only placeholders (iCloud, Dropbox, OneDrive, Google Drive) are counted, not read, so nothing is downloaded. They are recognised by the file system's own marks (Windows RECALL_ON_DATA_ACCESS / RECALL_ON_OPEN / OFFLINE attributes, macOS dataless files); a sparse file on macOS is not a placeholder and counts the bytes it holds. `--max-files` takes 1 or more.
- `--no-apps` skips the installed-app and local-mail checks, for when you scan someone else's drive.

## Test

```bash
bash tests/selftest.sh
PY=/usr/bin/python3 bash tests/selftest.sh
MEASURE_DATA_DIR=../measure-data bash tests/selftest.sh   # also compare with a measure-data checkout
```

It checks the vendored tool list against its hash, builds a synthetic studio disk (build logs, crash dumps, profiling captures, QA and cert docs, Wwise and FMOD projects, localisation files, engine content, Perforce, SVN and Plastic workspaces, credential-like files) and checks the studio counts, the opt-in VCS counts against stub `p4` and `svn` clients, category status, restriction flags, labels, both cutoffs and version history, runs opt-in discovery on synthetic Chrome, Firefox and Safari history and Thunderbird, Apple Mail and mbox mail (including a store that is not permitted and the consent refusal), builds a synthetic laptop (code, documents, an mbox, a Slack export folder and zip, a Unity project, a HubSpot CSV, a QuickBooks file, a Postgres dump and fake app-data folders), checks the counts and detected tools, records owner-reported tools, and checks that no name, path or content leaks into the output.

## License

MIT
