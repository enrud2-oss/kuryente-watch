"""Collect Meralco's scheduled service maintenance (planned brownouts).

Source: https://www.meralco.com.ph/residential/outages-center/scheduled-service-maintenance
One polite GET per run. Results are merged into data/meralco.json so a schedule
keeps its first_seen time and changes to it are recorded.

Usage:
  python meralco.py                 # fetch live page
  python meralco.py --file x.html   # parse a saved copy (no network)
"""
import argparse, hashlib, json, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from bs4 import BeautifulSoup

URL = "https://www.meralco.com.ph/residential/outages-center/scheduled-service-maintenance"
UA = "Mozilla/5.0 (compatible; KuryenteWatch/0.1; outage schedule aggregator)"
PHT = timezone(timedelta(hours=8))
OUT = Path(__file__).parent / "data" / "meralco.json"


def fetch(url=URL, tries=2):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if i == tries - 1:
                raise
            print(f"retry after error: {e}", file=sys.stderr)
            time.sleep(10)


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


# ---- time windows -------------------------------------------------------

TIME = r"(\d{1,2})(?::(\d{2}))?\s*([AP]M)?"


def _to24(h, m, ap):
    h, m = int(h), int(m or 0)
    if ap == "PM" and h != 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    return h, m


def parse_window(text, day):
    """'12:01–12:59 AM' or '9:00 AM–3:00 PM' on a date -> (start, end) datetimes in PHT."""
    t = clean(text).upper().replace("NN", "PM").replace("MN", "AM")
    m = re.match(TIME + r"\s*[–\-—TO ]+\s*" + TIME, t)
    if not m:
        return None
    h1, m1, a1, h2, m2, a2 = m.groups()
    a2 = a2 or a1 or "AM"
    if not a1:  # "9:00–1:00 PM": take end's meridiem unless that puts start after end
        a1 = a2
        if _to24(h1, m1, a1) > _to24(h2, m2, a2):
            a1 = "AM" if a2 == "PM" else "PM"
    s = datetime(day.year, day.month, day.day, *_to24(h1, m1, a1), tzinfo=PHT)
    e = datetime(day.year, day.month, day.day, *_to24(h2, m2, a2), tzinfo=PHT)
    if e <= s:  # crosses midnight
        e += timedelta(days=1)
    return s, e


# ---- places -------------------------------------------------------------

ROMAN = re.compile(r"^(?:I{1,3}|IV|V|VI{0,3}|IX|X)$")


def _split_names(s):
    s = re.sub(r"\s+(?:and|&)\s+", ", ", s)
    out = []
    for x in (clean(x) for x in s.split(",")):
        if not x:
            continue
        x = re.sub(r"^(?:and|including|portions? of)\s+", "", x, flags=re.I)
        # "San Lucas I & II" -> "San Lucas I", "San Lucas II"
        if ROMAN.match(x) and out:
            base = re.sub(r"\s+[IVX]+$", "", out[-1])
            x = f"{base} {x}"
        out.append(x)
    return out


def extract_places(paragraph):
    """Best-effort barangay/town extraction from Meralco's prose.
    Handles 'Bgys. A, B and C in Town, Province' and 'Bgy. A in Town'.
    Anything else stays in the raw text; an LLM pass can refine later."""
    p = clean(paragraph)
    out = {"barangays": [], "towns": []}
    for m in re.finditer(r"\bBgys?\.\s+((?:(?!\bBgys?\.|\bto and including\b).)+?)\s+in\s+(?:the\s+)?([A-Z][\w .ñÑ'-]+?)(?:,\s*([A-Z][\w .ñÑ'-]+?))?(?=[.;]|,\s*(?:and\s+)?(?:Bgys?\.|[A-Z][a-z]+ Province)|$)", p):
        names, town = m.group(1), clean(m.group(2))
        for n in _split_names(names):
            if len(n) <= 40:
                out["barangays"].append({"name": n, "town": town})
    for m in re.finditer(r"whole towns? of\s+(.+?)(?:,\s*([A-Z][\w ]+?))?(?=[.;]|$)", p, re.I):
        out["towns"] += _split_names(m.group(1))
    for m in re.finditer(r"in\s+([A-Z][\w .ñÑ'-]+?(?:City|Municipality))(?=[,.;])", p):
        out["towns"].append(clean(m.group(1)))
    out["towns"] = sorted(set(out["towns"]))
    seen, uniq = set(), []
    for b in out["barangays"]:
        k = (b["name"].lower(), b["town"].lower())
        if k not in seen:
            seen.add(k); uniq.append(b)
    out["barangays"] = uniq
    return out


# ---- page parser --------------------------------------------------------

def parse_live(html):
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for card in soup.select("article.maintenance-activity[data-maintenance-schedule-card]"):
        dates = (card.get("data-filter-dates") or "").split("|")
        day = datetime.strptime(dates[0], "%Y-%m-%d").date() if dates and dates[0] else None
        windows = []
        for t in card.select(".maintenance-activity__time"):
            w = parse_window(t.get_text(), day) if day else None
            windows.append({
                "label": clean(t.get_text()),
                "start": w[0].isoformat() if w else None,
                "end": w[1].isoformat() if w else None,
            })
        areas, places = [], {"barangays": [], "towns": []}
        for a in card.select(".maintenance-activity__area"):
            head = a.select_one(".maintenance-activity__area-heading p")
            circ = a.select_one(".maintenance-activity__circuit")
            paras = [clean(p.get_text()) for p in a.select(".maintenance-activity__paragraphs p")]
            areas.append({"when": clean(head.get_text()) if head else "",
                          "circuit": clean(circ.get_text()) if circ else "",
                          "text": paras})
            for p in paras:
                e = extract_places(p)
                places["barangays"] += e["barangays"]
                places["towns"] += e["towns"]
        places["towns"] = sorted(set(places["towns"]))
        reason = card.select_one(".maintenance-activity__reason p")
        title = card.select_one("h4")
        region = card.select_one(".maintenance-activity__meta")
        rec = {
            "id": card.get("data-source-id") or card.get("id"),
            "utility": "Meralco",
            "type": "maintenance",
            "date": dates[0] if dates else None,
            "region": clean(region.get_text()) if region else "",
            "title": clean(title.get_text()) if title else "",
            "city_slugs": [c for c in (card.get("data-filter-cities") or "").split("|") if c],
            "windows": windows,
            "areas": areas,
            "places": places,
            "reason": clean(reason.get_text()) if reason else "",
            "source_url": URL + "#" + (card.get("id") or ""),
        }
        rec["hash"] = hashlib.sha1(json.dumps(
            {k: rec[k] for k in ("date", "windows", "areas", "reason")}, sort_keys=True
        ).encode()).hexdigest()[:12]
        items.append(rec)
    m = re.search(r"LAST UPDATED:?\s*([A-Z]+ \d{1,2}, \d{4})", clean(soup.get_text(" ")), re.I)
    return items, ("page updated " + m.group(1).title()) if m else ""


# ---- merge with previous runs ------------------------------------------

def merge(items, path=OUT):
    """Fold this run into the history file. The file is rewritten only when a
    schedule is new, changed or removed, so a 15-minute schedule doesn't make
    a commit every run."""
    now = datetime.now(PHT).isoformat(timespec="seconds")
    old = json.loads(path.read_text("utf-8")) if path.exists() else {"schedules": {}}
    db = old["schedules"]
    new = changed = removed = 0
    live = set()
    for r in items:
        live.add(r["id"])
        prev = db.get(r["id"])
        if not prev:
            r.update(first_seen=now, status="listed", changes=[])
            db[r["id"]] = r; new += 1
        elif prev["hash"] != r["hash"] or prev.get("status") != "listed":
            r.update(first_seen=prev["first_seen"], status="listed",
                     changes=prev.get("changes", []) + [{"at": now, "old_hash": prev["hash"]}])
            db[r["id"]] = r; changed += 1
    for k, r in db.items():  # schedules that disappeared before their date may be cancelled
        if k not in live and r.get("status") == "listed":
            r["status"] = "removed"; r["removed_at"] = now; removed += 1
    if new or changed or removed or not path.exists():
        out = {"source": URL, "updated_at": now, "schedules": db}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
    return new, changed, len(live)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="parse a saved HTML file instead of fetching")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    html = Path(a.file).read_text("utf-8") if a.file else fetch()
    items, updated = parse_live(html)
    new, changed, n = merge(items, Path(a.out))
    print(f"{n} schedules listed ({updated or 'no update stamp'}); {new} new, {changed} changed -> {a.out}")
    if n == 0 and "maintenance-schedule" not in html:
        print("warning: page layout not recognised; parser may need updating", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
