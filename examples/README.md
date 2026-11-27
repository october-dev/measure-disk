# Examples

`measure.json` and `report.md` come from the synthetic laptop that `tests/selftest.sh` builds: a few repos and documents, an mbox, a Slack export folder and a Slack export zip, a Unity project, a HubSpot CSV, a QuickBooks company file, a Postgres dump and fake Slack, Teams and Zoom app-data folders. The owner was then asked about the tools not detected and named HubSpot, Stripe, Google Analytics and one tool that is not on the list:

```bash
python3 scripts/record_tools.py --out examples HubSpot Stripe "Google Analytics" --unlisted 1
```

No real data was read. The volume size is a placeholder.
