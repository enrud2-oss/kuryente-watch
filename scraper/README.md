# Kuryente Watch: Meralco collector

Collects Meralco's planned maintenance brownouts and saves them to `data/meralco.json`.

## Run

```
pip install beautifulsoup4
python meralco.py               # fetch the live page once
python meralco.py --file x.html # parse a saved copy, no network
python test_meralco.py          # offline checks
python export_site.py           # write ../kuryente-watch/meralco.json for the website
```

The website loads `meralco.json` from its own folder, shows those schedules as "Official notice" in Philippine time, and falls back to sample data if the file is missing.

## What each schedule record holds

| Field | Example |
|---|---|
| `id` | `maintenancesched1214-20-1` (Meralco's own id) |
| `date`, `windows[]` | `2026-12-20`, start and end in Philippine time (+08:00). Handles cross-midnight windows |
| `region`, `city_slugs` | `Laguna and Quezon Province`, `san-pablo, rizal, ...` |
| `areas[]` | the circuit line and Meralco's original street text, kept as published |
| `places` | barangays and towns pulled from that text (best effort, see below) |
| `reason` | why the work is done |
| `first_seen`, `last_seen`, `changes[]`, `status` | tracking across runs. `removed` means it left the page, possibly cancelled |

## Limits

- Place extraction uses rules. It handles `Bgys. A, B and C in Town` well, including `San Lucas I & II`. Areas described only by street ("Portion of J. Rizal Ave. ...") get no barangay. Those need an LLM pass or a street-to-barangay lookup.
- If the page is redesigned, the run exits with code 2 rather than marking every schedule removed.
- Run it a few times a day at most (for example 06:00, 12:00, 18:00). Credit Meralco as the source on the site. Check Meralco's terms of use before going live.

## NGCP grid alerts

`ngcp.ph` sits behind a Cloudflare bot check, so it is not scraped here. Options are to ask NGCP for permission or a feed, use DOE or IEMOP published data, or enter the alert level by hand from NGCP's public announcements.
