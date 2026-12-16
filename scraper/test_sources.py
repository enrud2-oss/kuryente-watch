"""Offline checks for aboitiz.py and grid_news.py. Run: python test_sources.py"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from aboitiz import windows_from, brgys_in, city_title, cities_from_title, parse_veco
from grid_news import classify

HERE = Path(__file__).parent


def w(text, y=2026, m=12, d=16):
    return [(s.strftime("%d %H:%M"), e.strftime("%d %H:%M")) for s, e in windows_from(text, y, m, d)]


checks = [
    (w("9:00 AM to 5:00 PM (8hrs)"), [("16 09:00", "16 17:00")]),
    (w("9:00 PM of December 16 to 6:00 AM of December 17 (9hrs)"), [("16 21:00", "17 06:00")]),
    (w("at any time between 9:00 a.m. and 10:00 a.m. on Thursday"), [("16 09:00", "16 10:00")]),
    (w("from 1:00 a.m. to 9:00 a.m. on Sunday"), [("16 01:00", "16 09:00")]),
    (w("10:00 PM to 5:00 AM"), [("16 22:00", "17 05:00")]),
    (brgys_in("Portion of Brgy. Binaliw, Pit-os & Pulangbato, Cebu City, along A. Minoza Street.", "Cebu City"),
     ["Binaliw", "Pit-os", "Pulangbato"]),
    (brgys_in("Portion of Brgy. Lanipga & Panas, Consolacion, along the road.", "Consolacion"), ["Lanipga", "Panas"]),
    (brgys_in("Portion of Cebu Business Park, Cebu City, along Siquijor Road.", "Cebu City"), []),
    (city_title("MUNICIPALITY OF CONSOLACION"), "Consolacion"),
    (city_title("CITY OF NAGA"), "Naga City"),
    (cities_from_title("Switching power interruptions on December 13 and 14 in the Cities of Davao and Panabo", "DLP"),
     ["Davao City", "Panabo City"]),
    (cities_from_title("30-minute switching power interruption on December 17 in IGACOS", "DLP"), ["Island Garden City of Samal"]),
    (classify("Visayas grid placed on yellow alert anew"), {"Visayas": "yellow"}),
    (classify("NGCP raises red alert over Luzon grid"), {"Luzon": "red"}),
    (classify("Yellow alert raised on Luzon, Visayas grids"), {"Luzon": "yellow", "Visayas": "yellow"}),
    (classify("Luzon grid yellow alert lifted"), {}),
    (classify("Red alert: PAGASA warns of heavy rain in Mindanao"), {}),
]
fail = 0
for got, want in checks:
    ok = got == want
    fail += not ok
    print("ok  " if ok else "FAIL", got if ok else f"{got} != {want}")

raw = HERE / "raw" / "veco_post.html"
if raw.exists():
    items = parse_veco(raw.read_text("utf-8", "replace"), "https://x/post/a")
    print(f"saved VECO post: {len(items)} interruptions")
    fail += len(items) < 10

print("all passed" if not fail else f"{fail} failed")
raise SystemExit(1 if fail else 0)
