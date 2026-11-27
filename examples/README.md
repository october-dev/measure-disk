# Examples

`measure.json` and `report.md` come from the synthetic laptop that `tests/selftest.sh` builds, scanned with `--discover-tools --yes` against a synthetic home folder (Chrome and Firefox history, Thunderbird and Apple Mail, and a Safari history file that is not permitted, so `discover_tools` is `partly_not_permitted`). The laptop holds a few repos and documents, an mbox, a Slack export folder and a Slack export zip, a Unity project, a HubSpot CSV, a QuickBooks company file, a Postgres dump (app-data folders were not checked in this run). The owner was then asked about the tools not detected and named HubSpot, Stripe, Google Analytics and one tool that is not on the list:

```bash
python3 scripts/record_tools.py --out examples HubSpot Stripe "Google Analytics" --unlisted 1 \
    --category telemetry=self_reported --category player_support_community=confirmed_not_used
```

`REGEN_EXAMPLES=1 bash tests/selftest.sh` rebuilds both files this way.

No real data was read. The volume size is a placeholder.
