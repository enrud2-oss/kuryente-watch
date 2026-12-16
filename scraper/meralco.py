"""Collect Meralco's scheduled service maintenance (planned brownouts).

Source: https://www.meralco.com.ph/residential/outages-center/scheduled-service-maintenance
One polite GET per run. Results are merged into data/meralco.json so a schedule
keeps its first_seen time and changes to it are recorded.

Exit codes: 0 ok, 2 page not recognised (nothing written), 1 network error.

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


class PageNotRecognised(Exception):
    pass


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

def _norm_time_text(t):
    t = clean(t).upper()
    t = re.sub(r"\bA\.\s?M\.?", "AM", t)
    t = re.sub(r"\bP\.\s?M\.?", "PM", t)
    t = re.sub(r"\b(12(?::00)?)\s*(?:NN|NOON)\b", r"\1 PM", t)
    t = re.sub(r"\b(12(?::00)?)\s*(?:MN|MIDNIGHT)\b", r"\1 AM", t)
    t = re.sub(r"\bNOON\b", "12:00 PM", t)
    t = re.sub(r"\bMIDNIGHT\b", "12:00 AM", t)
    t = re.sub(r"(\d)(AM|PM)\b", r"\1 \2", t)
    return t


TIME = r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?"
RANGE = re.compile(TIME + r"\s*(?:–|—|-|\bTO\b|\bAND\b|\bUNTIL\b)\s*" + TIME)


def _to24(h, m, ap):
    h, m = int(h), int(m or 0)
    if ap == "PM" and h != 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    return h, m


def parse_windows(text, day):
    """All time ranges in a label -> list of (start, end, unclear) in PHT.
    'unclear' is True when neither side said AM or PM."""
    out = []
    for m in RANGE.finditer(_norm_time_text(text)):
        h1, m1, a1, h2, m2, a2 = m.groups()
        if int(h1) > 23 or int(h2) > 23:
            continue
        unclear = not a1 and not a2
        a2 = a2 or a1 or "AM"
        if not a1:  # "9:00–1:00 PM": take end's meridiem unless that puts start after end
            a1 = a2
            if _to24(h1, m1, a1) > _to24(h2, m2, a2):
                a1 = "AM" if a2 == "PM" else "PM"
        s = datetime(day.year, day.month, day.day, *_to24(h1, m1, a1), tzinfo=PHT)
        e = datetime(day.year, day.month, day.day, *_to24(h2, m2, a2), tzinfo=PHT)
        if e <= s:  # crosses midnight
            e += timedelta(days=1)
        out.append((s, e, unclear))
    return out


def parse_window(text, day):
    w = parse_windows(text, day)
    return (w[0][0], w[0][1]) if w else None


# ---- places -------------------------------------------------------------

RN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
ROMAN = re.compile(r"^(?:I{1,3}|IV|V|VI{0,3}|IX|X)$")
BGY = r"\b(?:Bgys?|Brgys?)\.|\bBarangays?\b"
# town names may start with abbreviations: Gen. Trias, Sto. Tomas, Sta. Rosa, Pres. ...
ABBR = r"(?:(?:Gen|Sto|Sta|Sn|Mt|Pres|Brgy|Sr|Dr)\.\s+)"
TOWN = ABBR + r"?[A-Z][\w ñÑ'’-]*?"
STOP = r"(?=\s*(?:[.;]|,\s*(?:and\s+)?(?:" + BGY + r"|[A-Z][a-z]+ Province)|\s+and\s+(?:" + BGY + r"))|$)"


def _split_names(s):
    # keep "(Phase 1 and 2)" together
    s = re.sub(r"\(([^)]*)\)", lambda m: "(" + m.group(1).replace(",", "‚").replace(" and ", " & ") + ")", s)
    s = re.sub(r"\s+(?:and|&)\s+(?![^()]*\))", ", ", s)
    out = []
    for x in (clean(x) for x in s.split(",")):
        if not x:
            continue
        x = re.sub(r"^(?:and|including|portions? of)\s+", "", x, flags=re.I).replace("‚", ",")
        rng = re.match(r"^(.*?)\s+([IVX]+)\s*[-–]\s*([IVX]+)$", x)
        if rng and rng.group(2) in RN and rng.group(3) in RN:  # "Masalukot I - IV" -> I, II, III, IV
            out += [f"{rng.group(1)} {RN[i]}" for i in range(RN.index(rng.group(2)), RN.index(rng.group(3)) + 1)]
            continue
        if ROMAN.match(x) and out:  # "San Lucas I & II" -> "San Lucas I", "San Lucas II"
            x = re.sub(r"\s+[IVX]+$", "", out[-1]) + " " + x
        out.append(x)
    return out


def extract_places(paragraph):
    """Best-effort barangay/town extraction from Meralco's prose.
    Handles 'Bgys./Brgys./Barangays A, B and C in Town, Province' and
    'whole town(s) of X'. Street-only text stays in the raw text."""
    p = clean(paragraph)
    out = {"barangays": [], "towns": []}
    pat = r"(?:" + BGY + r")\s+((?:(?!" + BGY + r"|\bto and including\b).)+?)\s+in\s+(?:the\s+)?(" + TOWN + r")(?:,\s*(" + TOWN + r"))?" + STOP
    for m in re.finditer(pat, p):
        town = clean(m.group(2))
        for n in _split_names(m.group(1)):
            if 0 < len(n) <= 40:
                out["barangays"].append({"name": n, "town": town})
    for m in re.finditer(r"whole (?:towns?|municipalit(?:y|ies)) of\s+(.+?)(?:,\s*[A-Z][\w ]+?)?(?=[.;]|$)", p, re.I):
        out["towns"] += _split_names(m.group(1))
    out["towns"] = sorted(set(out["towns"]))
    seen, uniq = set(), []
    for b in out["barangays"]:
        k = (b["name"].lower(), b["town"].lower())
        if k not in seen:
            seen.add(k); uniq.append(b)
    out["barangays"] = uniq
    return out


def city_from_slug(s):
    return " ".join(w.capitalize() for w in s.split("-"))


# ---- page parser --------------------------------------------------------

def parse_live(html):
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one("[data-maintenance-schedule]")
    count_el = soup.select_one("[data-maintenance-schedule-count]")
    if not root or not count_el:
        raise PageNotRecognised("schedule list or count not found (redesign or block page?)")
    m = re.search(r"(\d+)", count_el.get_text())
    expected = int(m.group(1)) if m else None
    items = []
    for card in soup.select("article[data-maintenance-schedule-card]"):
        dates = [d for d in (card.get("data-filter-dates") or "").split("|") if d]
        day = datetime.strptime(dates[0], "%Y-%m-%d").date() if dates else None
        # each interval links to the area section it applies to
        win_by_area, windows, unclear = {}, [], False
        for li in card.select(".maintenance-activity__interval"):
            t = li.select_one(".maintenance-activity__time")
            link = li.select_one("a[href^='#']")
            label = clean(t.get_text()) if t else ""
            for s, e, u in (parse_windows(label, day) if day else []):
                w = {"label": label, "start": s.isoformat(), "end": e.isoformat()}
                unclear |= u
                windows.append(w)
                if link:
                    win_by_area.setdefault(link["href"][1:], []).append(w)
        areas, places = [], {"barangays": [], "towns": []}
        for a in card.select(".maintenance-activity__area"):
            head = a.select_one(".maintenance-activity__area-heading p")
            circ = a.select_one(".maintenance-activity__circuit")
            paras = [clean(p.get_text()) for p in a.select(".maintenance-activity__paragraphs p")]
            aw = win_by_area.get(a.get("id"), [])
            if not aw and head and day and not windows:  # fall back to "BETWEEN 9:15AM AND 2:15PM"
                aw = [{"label": clean(head.get_text()), "start": s.isoformat(), "end": e.isoformat()}
                      for s, e, _ in parse_windows(head.get_text(), day)]
                windows += aw
            areas.append({"when": clean(head.get_text()) if head else "",
                          "circuit": clean(circ.get_text()) if circ else "",
                          "windows": aw, "text": paras})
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
            "dates": dates,
            "region": clean(region.get_text()) if region else "",
            "title": clean(title.get_text()) if title else "",
            "cities": [city_from_slug(c) for c in (card.get("data-filter-cities") or "").split("|") if c],
            "windows": windows,
            "time_unclear": unclear or not windows,
            "areas": areas,
            "places": places,
            "reason": clean(reason.get_text()) if reason else "",
            "source_url": URL + "#" + (card.get("id") or ""),
        }
        rec["hash"] = hashlib.sha1(json.dumps(
            {k: rec[k] for k in ("dates", "windows", "areas", "reason", "places")}, sort_keys=True
        ).encode()).hexdigest()[:12]
        items.append(rec)
    if not items:
        empty = soup.select_one("[data-maintenance-schedule-empty]")
        if not (expected == 0 or (empty is not None and not empty.has_attr("hidden"))):
            raise PageNotRecognised("0 schedules parsed but the page does not say it is empty")
    m = re.search(r"LAST UPDATED:?\s*([A-Z]+ \d{1,2}, \d{4})", clean(soup.get_text(" ")), re.I)
    return items, expected, ("page updated " + m.group(1).title()) if m else ""


# ---- merge with previous runs ------------------------------------------

def merge(items, path=OUT, complete=True):
    """Fold this run into the history file. Rewritten only when a schedule is
    new, changed or removed, so a 15-minute schedule doesn't commit every run.
    complete=False (page showed fewer cards than its count) skips removals."""
    now = datetime.now(PHT)
    stamp = now.isoformat(timespec="seconds")
    old = json.loads(path.read_text("utf-8")) if path.exists() else {"schedules": {}}
    db = old["schedules"]
    new = changed = removed = 0
    live = set()
    for r in items:
        live.add(r["id"])
        prev = db.get(r["id"])
        if not prev:
            r.update(first_seen=stamp, status="listed", changes=[])
            db[r["id"]] = r; new += 1
        elif prev["hash"] != r["hash"] or prev.get("status") != "listed":
            r.update(first_seen=prev["first_seen"], status="listed",
                     changes=prev.get("changes", []) + [{"at": stamp, "old_hash": prev["hash"]}])
            db[r["id"]] = r; changed += 1
    if complete:
        for k, r in db.items():
            if k not in live and r.get("status") == "listed":
                ends = [w["end"] for w in r.get("windows", []) if w.get("end")]
                # gone after it ended = normal clean-up; gone before = possibly cancelled
                done = bool(ends) and max(datetime.fromisoformat(e) for e in ends) <= now
                r["status"] = "past" if done else "removed"
                r["removed_at"] = stamp; removed += 1
    if new or changed or removed or not path.exists():
        out = {"source": URL, "updated_at": stamp, "schedules": db}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
    return new, changed, removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="parse a saved HTML file instead of fetching")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    try:
        html = Path(a.file).read_text("utf-8") if a.file else fetch()
    except Exception as e:
        print(f"error: could not fetch Meralco page: {e}", file=sys.stderr)
        sys.exit(1)
    try:
        items, expected, updated = parse_live(html)
    except PageNotRecognised as e:
        print(f"error: {e}; history left unchanged", file=sys.stderr)
        sys.exit(2)
    complete = expected is None or expected == len(items)
    if not complete:
        print(f"warning: page says {expected} schedules but {len(items)} were parsed; not marking any as removed", file=sys.stderr)
    new, changed, removed = merge(items, Path(a.out), complete)
    print(f"{len(items)} schedules listed ({updated or 'no update stamp'}); {new} new, {changed} changed, {removed} gone -> {a.out}")


if __name__ == "__main__":
    main()
