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
| `first_seen`, `changes[]`, `status` | tracking across runs. `past` = left the page after it ended; `removed` = left before it ended, possibly cancelled |
| `time_unclear` | no AM/PM or no time could be read; the site says "time not stated" |

## Limits

- Place extraction uses rules. It handles `Bgys. A, B and C in Town` well, including `San Lucas I & II`. Areas described only by street ("Portion of J. Rizal Ave. ...") get no barangay. Those need an LLM pass or a street-to-barangay lookup.
- If the page is redesigned or blocked (0 cards while the page doesn't say it's empty), the run exits with code 2 and the history is left untouched. If fewer cards are parsed than the page's own count, nothing is marked removed.
- The workflow still deploys when collection fails, and the site shows a "may be out of date" banner.
- The workflow runs every 15 minutes: one small page request each time (about 96 a day). Credit Meralco as the source on the site. Check Meralco's terms of use before promoting the site widely.

## NGCP grid alerts

`ngcp.ph` sits behind a Cloudflare bot check, so it is not scraped here. Options are to ask NGCP for permission or a feed, use DOE or IEMOP published data, or enter the alert level by hand from NGCP's public announcements.
