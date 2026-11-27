# Tools data buyers ask about (vendored)

[`tools.json`](tools.json) is a copy of the master list in measure-data: 226 tools in 13 categories, and 45 of them have `local_signals` (file, folder, zip, CSV-header and app-data traces) that measure-disk matches during a scan. The full table, with the measure-data source and an export hint for every tool, is in measure-data's [docs/TOOLS.md](https://github.com/october-dev/measure-data/blob/main/docs/TOOLS.md), which also documents the [`local_signals` format](https://github.com/october-dev/measure-data/blob/main/docs/TOOLS.md#local-signals).

Do not edit `tools.json` here. Change it in measure-data, then refresh this copy:

```bash
python3 scripts/vendor_tools.py <path-to-measure-data>
bash tests/selftest.sh
```

`vendor_tools.py` copies the file byte for byte and writes its hash to [`tools.json.sha256`](tools.json.sha256). The selftest fails if the copy and the checked-in hash disagree, so a hand edit or a half-finished refresh is caught. Current copy: sha256 `7ae1ffa4540a9e30c73584f10b78909ba3a82e7ce793ce1bed95293328c00171`.
