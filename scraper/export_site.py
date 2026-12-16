"""Write the slim file the website reads: ../kuryente-watch/meralco.json

Keeps only schedules still listed on Meralco's page that have not ended yet.
Run after meralco.py:  python meralco.py && python export_site.py
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE / "data" / "meralco.json"
DST = HERE.parent / "kuryente-watch" / "meralco.json"
PHT = timezone(timedelta(hours=8))


def main():
    db = json.loads(SRC.read_text("utf-8"))
    now = datetime.now(PHT)
    out = []
    for r in db["schedules"].values():
        wins = [w for w in r["windows"] if w["start"] and w["end"]]
        if r.get("status") != "listed" or not wins:
            continue
        if max(datetime.fromisoformat(w["end"]) for w in wins) < now:
            continue
        out.append({
            "id": r["id"],
            "title": r["title"],
            "windows": [{"start": w["start"], "end": w["end"]} for w in wins],
            "barangays": r["places"]["barangays"],
            "towns": r["places"]["towns"],
            "street_text": [t for a in r["areas"] for t in a["text"]],
            "reason": r["reason"],
            "source_url": r["source_url"],
        })
    out.sort(key=lambda r: r["windows"][0]["start"])
    DST.write_text(json.dumps({
        "utility": "Meralco",
        "source": db["source"],
        "checked_at": now.isoformat(timespec="seconds"),  # time of this run
        "updated_at": db.get("updated_at") or db.get("fetched_at"),  # last real change
        "schedules": out,
    }, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(out)} upcoming schedule(s) -> {DST}")


if __name__ == "__main__":
    main()
