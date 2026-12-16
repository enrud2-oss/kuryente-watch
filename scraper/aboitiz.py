"""Collect scheduled power interruptions from Aboitiz-run utilities.

  VECO  Visayan Electric (Cebu)      weekly "Service Interruption: <dates>" posts, fixed fields
  DLP   Davao Light                  one news-style post per interruption
  CLPC  Cotabato Light               same site template as Davao Light

All three sites are on Wix, allow crawling in robots.txt, and are read with a
few polite GETs per run (the listing page plus the newest interruption posts).
Results are merged into data/<utility>.json with meralco.merge().

Usage:
  python aboitiz.py veco|dlp|clpc
  python aboitiz.py veco --file post.html --url https://...   # parse one saved post
"""
import argparse, hashlib, re, sys, time
from datetime import datetime, timedelta
from pathlib import Path
from bs4 import BeautifulSoup
from meralco import fetch, clean, merge, PHT, _norm_time_text, _split_names, PageNotRecognised

HERE = Path(__file__).parent
SITES = {
    "veco": {"name": "Visayan Electric", "u": "VECO", "base": "https://www.visayanelectric.com",
             "post": re.compile(r"/post/service-interruption"), "max_posts": 3},
    "dlp": {"name": "Davao Light", "u": "DLP", "base": "https://www.davaolight.com",
            "post": re.compile(r"/post/[^\"']*power-interruption"), "max_posts": 8},
    "clpc": {"name": "Cotabato Light", "u": "CLPC", "base": "https://www.cotabatolight.com",
             "post": re.compile(r"/post/[^\"']*interruption"), "max_posts": 6},
}
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
MON = {m: i + 1 for i, m in enumerate(MONTHS.split("|"))}
T = r"\d{1,2}(?::\d{2})?\s*(?:AM|PM)"


def post_lines(html):
    s = BeautifulSoup(html, "html.parser")
    for x in s(["script", "style"]):
        x.decompose()
    art = s.select_one("article")
    if not art:
        raise PageNotRecognised("no <article> in post")
    lines = [clean(l.replace("​", "").replace("\xa0", " ")) for l in art.get_text("\n").split("\n")]
    return [l for l in lines if l]


def windows_from(text, year, month, day):
    """'9:00 AM to 5:00 PM' or '9:00 PM of December 16 to 6:00 AM of December 17'
    or 'between 9:00 a.m. and 10:00 a.m.' -> list of (start, end)."""
    t = _norm_time_text(text)
    out = []
    pat = rf"({T})(?:\s+OF\s+({MONTHS.upper()})\s+(\d{{1,2}}))?\s*(?:TO|AND|–|-|UNTIL)\s*({T})(?:\s+OF\s+({MONTHS.upper()})\s+(\d{{1,2}}))?"
    for m in re.finditer(pat, t):
        def at(tt, mon, d, base):
            hm = re.match(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)", tt)
            h, mi, ap = int(hm.group(1)), int(hm.group(2) or 0), hm.group(3)
            h = h % 12 + (12 if ap == "PM" else 0)
            if mon:
                return datetime(year, MON[mon.title()], int(d), h, mi, tzinfo=PHT)
            return datetime(base.year, base.month, base.day, h, mi, tzinfo=PHT)
        base = datetime(year, month, day, tzinfo=PHT)
        s = at(m.group(1), m.group(2), m.group(3), base)
        e = at(m.group(4), m.group(5), m.group(6), base)
        if e <= s:
            e += timedelta(days=1)
        if e - s <= timedelta(hours=36):
            out.append((s, e))
    return out


def brgys_in(text, city):
    """'Portion of Brgy. Binaliw, Pit-os & Pulangbato, Cebu City' -> names."""
    names = []
    for m in re.finditer(r"\b(?:Brgys?|Barangays?)\.?\s+(.+?)(?=,\s*" + re.escape(city) + r"\b|;|\.\s|$|\s+along\b|\s+in\s+)", text):
        for n in _split_names(m.group(1)):
            n = re.sub(r"^(?:Brgys?\.?|Barangays?)\s+", "", n).strip(" .")
            if 1 < len(n) <= 40 and n[0].isupper() and not re.search(r"\b(?:portion|road|street|st\.|avenue|highway|city|areas?)\b", n, re.I):
                names.append(n)
    return list(dict.fromkeys(names))


def city_title(s):
    s = s.title().replace(" Of ", " of ")
    s = re.sub(r"^Municipality of\s+", "", s)
    s = re.sub(r"^City of\s+(.+)$", r"\1 City", s)
    return {"Igacos": "Island Garden City of Samal"}.get(s, s)


# ---- VECO: fixed fields -------------------------------------------------

def parse_veco(html, url):
    lines = post_lines(html)
    head = lines[0]
    ym = re.search(r"(\d{4})", head)
    year = int(ym.group(1)) if ym else datetime.now(PHT).year
    items, city, date, cur, field = [], None, None, None, None

    def close():
        nonlocal cur
        if cur and cur["windows_raw"]:
            items.append(cur)
        cur = None

    for l in lines[1:]:
        if re.fullmatch(r"[A-Z][A-Z .'-]{3,}", l) and not l.endswith(":"):
            close(); city = city_title(l); field = None; continue
        dm = re.match(rf"({MONTHS})\s+(\d{{1,2}})(?:\s*-\s*\d{{1,2}})?,\s*(\d{{4}})", l)
        if dm:
            close(); date = (int(dm.group(3)), MON[dm.group(1)], int(dm.group(2))); field = None; continue
        if l in ("Time:", "When:"):
            close(); cur = {"city": city, "date": date, "windows_raw": "", "purpose": "", "areas": "", "map": ""}; field = "time"; continue
        if l == "Purpose:":
            field = "purpose"; continue
        if l == "Areas Affected:":
            field = "areas"; continue
        if l.startswith("View the map"):
            field = "map"; continue
        if cur is None or not field:
            continue
        if field == "time":
            cur["windows_raw"] += " " + l
        elif field == "map":
            if l.startswith("http"):
                cur["map"] = l
            field = None
        else:
            cur[field] = clean(cur[field] + " " + l)
    close()
    if not items:
        raise PageNotRecognised("VECO post had no Time/Areas blocks")
    out = []
    for i, it in enumerate(items):
        if not it["date"] or not it["city"]:
            continue
        wins = windows_from(it["windows_raw"], *it["date"])
        names = brgys_in(it["areas"], it["city"])
        out.append(record("VECO", url, i, it["city"], it["date"], wins, names, it["areas"], it["purpose"], it["map"]))
    return out


# ---- Davao Light / Cotabato Light: prose posts ---------------------------

def parse_prose(html, url, u):
    lines = post_lines(html)
    title = lines[0]
    body = " ".join(l for l in lines[1:] if not re.fullmatch(r"\d+ (?:min read|minutes? ago|hours? ago|days? ago)|\w{3} \d{1,2}", l))
    body = re.split(r"\b(?:apologizes for the inconvenience|Safety is paramount|Please contact our)\b", body)[0]
    cities = cities_from_title(title, u)
    sents = re.split(r"(?<=[.;])\s+(?=[A-Z])", body)
    yr = re.search(r"\b(20\d\d)\b", body)
    year = int(yr.group(1)) if yr else datetime.now(PHT).year
    blocks, date = [], None
    for s in sents:
        ds = re.findall(rf"({MONTHS})\s+(\d{{1,2}})", s)
        if ds:
            date = (year, MON[ds[-1][0]], int(ds[-1][1]))
        if date and re.search(T.replace("(?:AM|PM)", "(?:a\\.?m\\.?|p\\.?m\\.?|AM|PM)"), s, re.I) and re.search(r"\b(?:between|from)\b", s, re.I):
            blocks.append({"date": date, "time": s, "areas": []})
            blocks[-1]["areas"].append(s)  # the time sentence often names the area too ("affecting ...")
        elif blocks and re.search(r"\baffected\b|\bcustomers\b|\bportions?\b", s, re.I):
            blocks[-1]["areas"].append(s)
    if not blocks:
        raise PageNotRecognised("no date and time sentence found")
    out = []
    for i, b in enumerate(blocks):
        wins = windows_from(b["time"], *b["date"])
        areas = " ".join(b["areas"])
        city = next((c for c in cities if c.split()[0].lower() in areas.lower()), cities[0])
        names = brgys_in(areas, city)
        purpose = next((s for s in sents if re.search(r"\bnecessary to\b|\bto facilitate\b|\bto give way\b", s)), "")
        out.append(record(u, url, i, city, b["date"], wins, names, areas, purpose, ""))
    return out


SITES_BY_U = {v["u"]: v for v in SITES.values()}
HOME = {"DLP": "Davao City", "CLPC": "Cotabato City"}
CITY_FIX = {"Davao": "Davao City", "Panabo": "Panabo City", "Cotabato": "Cotabato City", "Tagum": "Tagum City",
            "Igacos": "Island Garden City of Samal", "Samal": "Island Garden City of Samal"}


def cities_from_title(title, u):
    """'... in the Cities of Davao and Panabo' -> ['Davao City', 'Panabo City']"""
    m = re.search(r"\bin\s+(?:the\s+)?(?:cities\s+of\s+|city\s+of\s+)?(.+)$", title, re.I)
    if not m:
        return [HOME[u]]
    parts = [p.strip() for p in re.split(r",|\band\b", m.group(1)) if p.strip()]
    out = []
    for p in parts:
        t = p.title().replace(" Del ", " del ")
        out.append(CITY_FIX.get(t, t))
    # "Lanang, Davao City": keep the city, the district is in the text anyway
    cities = [c for c in out if re.search(r"City|Samal|del Norte|del Sur", c)] or out
    return list(dict.fromkeys(cities)) or [HOME[u]]


def record(u, url, i, city, date, wins, names, areas, purpose, map_url):
    y, m, d = date
    rec = {
        "id": f"{u.lower()}-{url.rstrip('/').rsplit('/', 1)[-1][:60]}-{i}",
        "utility": SITES_BY_U[u]["name"],
        "type": "maintenance",
        "date": f"{y:04d}-{m:02d}-{d:02d}",
        "dates": [f"{y:04d}-{m:02d}-{d:02d}"],
        "title": clean(purpose)[:200],
        "cities": [city],
        "windows": [{"label": "", "start": s.isoformat(), "end": e.isoformat()} for s, e in wins],
        "time_unclear": not wins,
        "areas": [{"when": "", "circuit": "", "windows": [], "text": [clean(areas)]}],
        "places": {"barangays": [{"name": n, "town": city} for n in names], "towns": []},
        "reason": clean(purpose)[:300],
        "source_url": url,
        "map_url": map_url,
    }
    rec["hash"] = hashlib.sha1(repr((rec["dates"], rec["windows"], rec["areas"], rec["reason"], rec["places"])).encode()).hexdigest()[:12]
    return rec


def feed_links(site):
    """Newest post links from the Wix blog feed (one small request)."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(fetch(site["base"] + "/blog-feed.xml").encode("utf-8"))
    return [clean(it.findtext("link")) for it in root.iter("item") if it.findtext("link")]


def listing_links(site):
    listing = fetch(site["base"] + "/customer-services/service-advisory")
    return list(dict.fromkeys(re.findall(r'href="(' + re.escape(site["base"]) + r'/post/[^"]+)"', listing)))


def collect(key, full=False, known=()):
    """full=False: read only interruption posts we haven't seen yet (every 15 min).
    full=True: re-read the newest ones too, to catch edits (once an hour)."""
    site = SITES[key]
    try:
        links = feed_links(site)
    except Exception as e:  # feed down or changed: the advisory page lists the same posts
        print(f"feed failed ({e}); using the advisory page", file=sys.stderr)
        links = listing_links(site)
    if not links:
        raise PageNotRecognised("no posts at all in the feed or advisory page (redesign or block?)")
    # no interruption post right now is normal (Cotabato Light often has none)
    links = [l for l in links if site["post"].search(l)][: site["max_posts"]]
    todo = links if full else [l for l in links if l not in known]
    items = []
    for url in todo:
        time.sleep(2)
        html = fetch(url)
        try:
            items += parse_veco(html, url) if key == "veco" else parse_prose(html, url, site["u"])
        except PageNotRecognised as e:
            print(f"skip {url}: {e}", file=sys.stderr)
    return items, len(links), len(todo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site", choices=SITES)
    ap.add_argument("--file"); ap.add_argument("--url", default="https://example/post/x")
    ap.add_argument("--full", action="store_true", help="re-read recent posts even if already seen")
    a = ap.parse_args()
    site = SITES[a.site]
    try:
        if a.file:
            html = Path(a.file).read_text("utf-8", "replace")
            items = parse_veco(html, a.url) if a.site == "veco" else parse_prose(html, a.url, site["u"])
            for r in items:
                print(r["date"], [w["start"][11:16] + "-" + w["end"][11:16] for w in r["windows"]], r["cities"],
                      [b["name"] for b in r["places"]["barangays"]], "|", r["areas"][0]["text"][0][:90])
            return
        out = HERE / "data" / f"{a.site}.json"
        known = set()
        if out.exists():
            import json
            known = {r.get("source_url") for r in json.loads(out.read_text("utf-8"))["schedules"].values()}
        items, n_posts, n_read = collect(a.site, a.full, known)
    except PageNotRecognised as e:
        print(f"error: {e}; history left unchanged", file=sys.stderr); sys.exit(2)
    except Exception as e:
        print(f"error: could not fetch {site['name']}: {e}", file=sys.stderr); sys.exit(1)
    # posts drop off the advisory page over time: never mark missing ones removed
    new, changed, removed = merge(items, HERE / "data" / f"{a.site}.json", complete=False)
    print(f"{site['name']}: {n_posts} interruption posts in feed, {n_read} read{' (full refresh)' if a.full else ''}; {len(items)} interruptions parsed; {new} new, {changed} changed")


if __name__ == "__main__":
    main()
