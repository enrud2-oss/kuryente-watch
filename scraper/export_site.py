"""Write the slim file the website reads: ../kuryente-watch/outages.json

Combines every utility's history file (data/<key>.json) and keeps schedules
that are still listed and have not ended yet.

  python export_site.py                        # every collector succeeded
  python export_site.py --failed veco,dlp      # these couldn't be read this run
  python export_site.py --skipped veco,dlp     # not collected this run (hourly sources)
"""
import argparse, json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
DST = HERE.parent / "kuryente-watch" / "outages.json"
PHT = timezone(timedelta(hours=8))
# key: (code used on the site, display name, region, official page)
UTILS = {
    "meralco": ("MER", "Meralco", "Luzon", "https://www.meralco.com.ph/residential/outages-center/scheduled-service-maintenance"),
    "veco": ("VECO", "Visayan Electric", "Visayas", "https://www.visayanelectric.com/customer-services/service-advisory"),
    "dlp": ("DLP", "Davao Light", "Mindanao", "https://www.davaolight.com/customer-services/service-advisory"),
    "clpc": ("CLPC", "Cotabato Light", "Mindanao", "https://www.cotabatolight.com/customer-services/service-advisory"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--failed", default="")
    ap.add_argument("--skipped", default="")
    a = ap.parse_args()
    failed = {k for k in a.failed.split(",") if k}
    skipped = {k for k in a.skipped.split(",") if k}
    now = datetime.now(PHT)
    stamp = now.isoformat(timespec="seconds")
    prev = json.loads(DST.read_text("utf-8")) if DST.exists() else {}
    sources, out = {}, []
    for key, (code, name, region, page) in UTILS.items():
        src = HERE / "data" / f"{key}.json"
        db = json.loads(src.read_text("utf-8")) if src.exists() else {"schedules": {}}
        last = ((prev.get("sources") or {}).get(code) or {}).get("checked_at")
        sources[code] = {
            "name": name, "region": region, "page": page,
            # last time this utility was read successfully
            "checked_at": last if (key in failed or key in skipped) else stamp,
            "failed": key in failed,
        }
        for r in db["schedules"].values():
            if r.get("status") != "listed":
                continue
            wins = [w for w in r.get("windows", []) if w.get("start") and w.get("end")]
            if wins and max(datetime.fromisoformat(w["end"]) for w in wins) < now:
                continue
            if not wins and (not r.get("date") or date.fromisoformat(r["date"]) < now.date()):
                continue
            out.append({
                "id": r["id"], "utility": code,
                "title": r.get("title", ""),
                "date": r.get("date"),
                "windows": [{"start": w["start"], "end": w["end"]} for w in wins],
                "time_unclear": bool(r.get("time_unclear")) or not wins,
                "barangays": r["places"]["barangays"],
                "towns": r["places"]["towns"],
                "cities": r.get("cities", []),
                "street_text": [t for ar in r.get("areas", []) for t in ar.get("text", [])],
                "reason": r.get("reason", ""),
                "source_url": r.get("source_url", ""),
                "map_url": r.get("map_url", ""),
            })
    out.sort(key=lambda r: (r["windows"][0]["start"] if r["windows"] else r["date"] or ""))
    DST.write_text(json.dumps({"generated_at": stamp, "sources": sources, "schedules": out},
                              ensure_ascii=False, indent=1), "utf-8")
    by = {}
    for r in out:
        by[r["utility"]] = by.get(r["utility"], 0) + 1
    print(f"{len(out)} upcoming schedule(s) {by}; failed: {sorted(failed) or 'none'} -> {DST}")


if __name__ == "__main__":
    main()
