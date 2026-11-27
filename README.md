# measure-disk

An agent skill for Claude Code, Codex, Grok, Hermes and other coding agents that scans a laptop, PC or drive **on your own machine** and writes a manifest of every kind of data on it that AI labs buy: source code and git history, documents, spreadsheets, email archives, chat exports, databases, datasets, design and 3D files, game projects, audio and video. It never writes a file name, a path or any content.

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
| **Work apps and sync** | Slack, Discord, Teams, Zoom, Notion, Linear, Figma, Outlook, Docker, database clients, Unity, Unreal, Blender, Adobe, Dropbox, Google Drive, OneDrive, Box, iCloud. Each one tells you which account to export next |

The report ends with **next steps**: which repos go to `measure-code`, which files and exports go to `measure-data`, which creative files go to `measure-art`, and which apps to export from.

Dependencies, caches, build output, hidden folders and app bundles are skipped. App internals in `~/Library` and `AppData` are skipped unless you pass `--include-system-data`.

## Privacy

- No network calls. Read-only.
- Only file metadata is read: name and extension (in memory, to classify), size and dates. Documents, mail and databases are never opened.
- Never emitted: file or folder names, paths, repository URLs, email addresses or any content.
- Cloud-only placeholders (iCloud, Dropbox, OneDrive, Google Drive) are counted, not read, so nothing is downloaded.
- `--no-apps` skips the installed-app and local-mail checks, for when you scan someone else's drive.

## Test

```bash
bash tests/selftest.sh
```

## License

MIT
