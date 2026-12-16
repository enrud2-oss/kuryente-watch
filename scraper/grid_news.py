"""Grid alerts (yellow / red) for Luzon, Visayas and Mindanao, from news headlines.

NGCP, the grid operator, is the official source, but its site sits behind a bot
challenge, so we don't read it. Instead we read the public RSS feeds of GMA News
and Philstar and look for headlines such as "Visayas grid on yellow alert" from
the last 24 hours. The site shows these as news reports with a link, not as
NGCP's official status.

Writes ../kuryente-watch/grid.json
"""
import json, re, sys, xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from meralco import fetch, clean, PHT

FEEDS = [
    ("GMA News", "https://data.gmanetwork.com/gno/rss/news/feed.xml"),
    ("Philstar", "https://www.philstar.com/rss/nation"),
]
OUT = Path(__file__).parent.parent / "kuryente-watch" / "grid.json"
REGIONS = ["Luzon", "Visayas", "Mindanao"]
ALERT = re.compile(r"\b(yellow|red)\s+alert\b", re.I)
LIFTED = re.compile(r"\b(lift(?:s|ed)?|end(?:s|ed)?|back to normal|normal(?:ized)?|no longer)\b", re.I)


def classify(title, summary=""):
    """-> {region: 'yellow'|'red'} for a headline about grid alerts, else {}."""
    text = f"{title} {summary}"
    if not re.search(r"\b(grids?|NGCP|power supply|power reserves?)\b", text, re.I):
        return {}
    m = ALERT.search(title) or ALERT.search(summary)
    if not m or LIFTED.search(title):
        return {}
    level = m.group(1).lower()
    hits = {r: level for r in REGIONS if re.search(rf"\b{r}\b", title, re.I)}
    if not hits:
        hits = {r: level for r in REGIONS if re.search(rf"\b{r}\b", summary, re.I)}
    return hits


def read_feed(name, url, since):
    out = []
    root = ET.fromstring(fetch(url).encode("utf-8"))
    for it in root.iter("item"):
        title = clean(it.findtext("title"))
        link = clean(it.findtext("link"))
        desc = clean(re.sub(r"<[^>]+>", " ", it.findtext("description") or ""))
        try:
            when = parsedate_to_datetime(it.findtext("pubDate")).astimezone(PHT)
        except Exception:
            continue
        if when < since:
            continue
        for region, level in classify(title, desc).items():
            out.append({"region": region, "level": level, "title": title[:200], "url": link,
                        "source": name, "at": when.isoformat(timespec="minutes")})
    return out


def main():
    now = datetime.now(PHT)
    since = now - timedelta(hours=24)
    reports, ok = [], []
    for name, url in FEEDS:
        try:
            reports += read_feed(name, url, since); ok.append(name)
        except Exception as e:
            print(f"warning: {name} feed failed: {e}", file=sys.stderr)
    regions = {}
    for r in sorted(reports, key=lambda r: r["at"], reverse=True):
        regions.setdefault(r["region"], r)  # newest report per region
    OUT.write_text(json.dumps({
        "checked_at": now.isoformat(timespec="seconds") if ok else None,
        "sources": ok,
        "window_hours": 24,
        "regions": {r: regions.get(r) for r in REGIONS},
    }, ensure_ascii=False, indent=1), "utf-8")
    print(f"grid news: {len(reports)} alert headline(s) from {', '.join(ok) or 'no feeds'} -> {OUT}")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
