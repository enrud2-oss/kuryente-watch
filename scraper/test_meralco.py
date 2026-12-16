"""Offline checks for meralco.py. Run: python test_meralco.py"""
from datetime import date
from pathlib import Path
from meralco import parse_window, extract_places, parse_live

D = date(2026, 12, 20)


def w(t):
    s, e = parse_window(t, D)
    return s.strftime("%d %H:%M"), e.strftime("%d %H:%M")


def names(p):
    return [b["name"] for b in extract_places(p)["barangays"]]


checks = [
    (w("12:01–12:59 AM"), ("20 00:01", "20 00:59")),
    (w("7:01–8:00 AM"), ("20 07:01", "20 08:00")),
    (w("9:00 AM–3:00 PM"), ("20 09:00", "20 15:00")),
    (w("9:00–1:00 PM"), ("20 09:00", "20 13:00")),
    (w("11:00 PM–4:00 AM"), ("20 23:00", "21 04:00")),
    (w("12:00 NN–1:00 PM"), ("20 12:00", "20 13:00")),
    (names("Along A. Mabini St. in Bgys. Dolores and San Lucas I & II in San Pablo City, Laguna."),
     ["Dolores", "San Lucas I", "San Lucas II"]),
    (names("Portion of Road from Maharlika Highway in Bgy. Malabanan Sur to and including Bgy. Manggalang – Bantilan in Sariaya, Quezon Province; Bgys. San Isidro and San Andres in Candelaria, Quezon Province."),
     ["Manggalang – Bantilan", "San Isidro", "San Andres"]),
    (names("Pilipinas Shell Petroleum Import Facility in Bgy. Tabangao Ambulong Proper."), []),
    (names("Bgys. Masalukot I - IV, Mayabobo and Poblacion in Candelaria, Quezon Province."),
     ["Masalukot I - IV", "Mayabobo", "Poblacion"]),
]

fail = 0
for got, want in checks:
    ok = got == want
    fail += not ok
    print("ok  " if ok else "FAIL", got if ok else f"{got} != {want}")

raw = Path(__file__).parent / "raw" / "meralco.html"
if raw.exists():
    items, upd = parse_live(raw.read_text("utf-8"))
    print(f"saved page: {len(items)} schedule(s), {upd}")
    fail += not items

print("all passed" if not fail else f"{fail} failed")
raise SystemExit(1 if fail else 0)
