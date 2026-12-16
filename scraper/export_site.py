"""Write the slim file the website reads: ../kuryente-watch/meralco.json

Keeps schedules still listed on Meralco's page that have not ended yet.
Run after meralco.py:
  python meralco.py && python export_site.py
  python export_site.py --collect-failed   # Meralco couldn't be read this run
"""
import argparse, json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE / "data" / "meralco.json"
DST = HERE.parent / "kuryente-watch" / "meralco.json"
PHT = timezone(timedelta(hours=8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--collect-failed", action="store_true")
    a = ap.parse_args()
    db = json.loads(SRC.read_text("utf-8")) if SRC.exists() else {"source": "", "schedules": {}}
    now = datetime.now(PHT)
    out = []
    for r in db["schedules"].values():
        if r.get("status") != "listed":
            continue
        wins = [w for w in r.get("windows", []) if w.get("start") and w.get("end")]
        if wins and max(datetime.fromisoformat(w["end"]) for w in wins) < now:
            continue
        if not wins and (not r.get("date") or date.fromisoformat(r["date"]) < now.date()):
            continue
        out.append({
            "id": r["id"],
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
        })
    out.sort(key=lambda r: (r["windows"][0]["start"] if r["windows"] else r["date"] or ""))
    stamp = now.isoformat(timespec="seconds")
    DST.write_text(json.dumps({
        "utility": "Meralco",
        "source": db.get("source", ""),
        # checked_at = last time Meralco was read successfully; null when this run failed
        "checked_at": None if a.collect_failed else stamp,
        "check_failed_at": stamp if a.collect_failed else None,
        "updated_at": db.get("updated_at") or db.get("fetched_at"),
        "schedules": out,
    }, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(out)} upcoming schedule(s){' (collection failed this run)' if a.collect_failed else ''} -> {DST}")


if __name__ == "__main__":
    main()
