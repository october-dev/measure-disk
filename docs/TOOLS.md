# Tools data buyers ask about (vendored)

[`tools.json`](tools.json) is a copy of the master list in measure-data: 249 tools in 13 categories, and 51 of them have `local_signals` (file, folder, zip, CSV-header and app-data traces) that measure-disk matches during a scan, plus `domains` and `mail_domains` (web-app hosts and mail sender domains) used by the opt-in `--discover-tools`, and `studio_category_map`, which turns detected and owner-reported tools into studio category statuses. The full table, with the measure-data source and an export hint for every tool, is in measure-data's [docs/TOOLS.md](https://github.com/october-dev/measure-data/blob/main/docs/TOOLS.md), which also documents the [`local_signals` format](https://github.com/october-dev/measure-data/blob/main/docs/TOOLS.md#local-signals).

Do not edit `tools.json` here. Change it in measure-data, then refresh this copy:

```bash
python3 scripts/vendor_tools.py <path-to-measure-data>
bash tests/selftest.sh
```

`vendor_tools.py` also copies measure-data's `scripts/studio_signals.py` (the studio file detectors). It copies the file byte for byte and writes its hash to [`tools.json.sha256`](tools.json.sha256). The selftest fails if the copy and the checked-in hash disagree, so a hand edit or a half-finished refresh is caught. Current copy: sha256 `8a80191d458116afaa2287299bb8cf45bba22862e2a1d1719e407026569110f9`.
