"""Offline checks for meralco.py. Run: python test_meralco.py"""
import json, sys, tempfile
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from meralco import parse_windows, extract_places, parse_live, merge, PageNotRecognised

D = date(2026, 12, 20)
HERE = Path(__file__).parent


def w(t):
    return [(s.strftime("%d %H:%M"), e.strftime("%d %H:%M")) for s, e, _ in parse_windows(t, D)]


def names(p):
    return [b["name"] for b in extract_places(p)["barangays"]]


def towns_of(p):
    return sorted({b["town"] for b in extract_places(p)["barangays"]})


checks = [
    # time windows
    (w("12:01–12:59 AM"), [("20 00:01", "20 00:59")]),
    (w("9:00 AM–3:00 PM"), [("20 09:00", "20 15:00")]),
    (w("9:00–1:00 PM"), [("20 09:00", "20 13:00")]),
    (w("11:00 PM–4:00 AM"), [("20 23:00", "21 04:00")]),
    (w("12:00 NN–1:00 PM"), [("20 12:00", "20 13:00")]),
    (w("8:00 A.M.–5:00 P.M."), [("20 08:00", "20 17:00")]),
    (w("12:00 NOON–3:00 PM"), [("20 12:00", "20 15:00")]),
    (w("BETWEEN 9:15AM AND 2:15PM"), [("20 09:15", "20 14:15")]),
    (w("BETWEEN 12:01AM AND 12:59AM AND THEN BETWEEN 7:01AM AND 8:00AM"),
     [("20 00:01", "20 00:59"), ("20 07:01", "20 08:00")]),
    (w("9:00 AM–3:00 PM and 7:00–8:00 PM"), [("20 09:00", "20 15:00"), ("20 19:00", "20 20:00")]),
    (parse_windows("1:00–4:00", D)[0][2], True),  # no AM/PM -> flagged unclear
    # places
    (names("Along A. Mabini St. in Bgys. Dolores and San Lucas I & II in San Pablo City, Laguna."),
     ["Dolores", "San Lucas I", "San Lucas II"]),
    (names("Portion of Road in Bgy. Malabanan Sur to and including Bgy. Manggalang – Bantilan in Sariaya, Quezon Province; Bgys. San Isidro and San Andres in Candelaria, Quezon Province."),
     ["Manggalang – Bantilan", "San Isidro", "San Andres"]),
    (names("Brgys. Pinagsama and Ususan in Taguig City."), ["Pinagsama", "Ususan"]),
    (names("Barangays Bagong Silang (Phase 1 and 2) and Kaligayahan in Quezon City."),
     ["Bagong Silang (Phase 1 & 2)", "Kaligayahan"]),
    (towns_of("Bgys. Pasong Kawayan I and II in Gen. Trias City, Cavite."), ["Gen. Trias City"]),
    (towns_of("Bgys. San Roque and Sta. Cruz in Antipolo City and Bgys. Dalig in Teresa, Rizal."),
     ["Antipolo City", "Teresa"]),
    (extract_places("Portion of EDSA in Quezon City.")["towns"], []),          # not a whole-town outage
    (extract_places("the whole towns of Nagcarlan and Rizal, Laguna.")["towns"], ["Nagcarlan", "Rizal"]),
    (names("Bgys. Masin Sur, Masalukot I - IV and Mayabobo in Candelaria, Quezon Province."),
     ["Masin Sur", "Masalukot I", "Masalukot II", "Masalukot III", "Masalukot IV", "Mayabobo"]),
    (names("Pilipinas Shell Petroleum Import Facility in Bgy. Tabangao Ambulong Proper."), []),
]

fail = 0
for got, want in checks:
    ok = got == want
    fail += not ok
    print("ok  " if ok else "FAIL", got if ok else f"{got} != {want}")

# page-level: a redesign or block page must not wipe the history
for bad in ["<html><body>Access Denied</body></html>",
            "<div data-maintenance-schedule><p data-maintenance-schedule-count>2 maintenance schedules</p></div>"]:
    try:
        parse_live(bad); print("FAIL unrecognised page accepted"); fail += 1
    except PageNotRecognised:
        print("ok   unrecognised page refused")
empty = '<div data-maintenance-schedule><p data-maintenance-schedule-count>0 maintenance schedules</p><div data-maintenance-schedule-empty></div></div>'
items, n, _ = parse_live(empty)
print("ok   genuine empty page accepted" if items == [] and n == 0 else "FAIL empty page"); fail += not (items == [] and n == 0)

raw = HERE / "raw" / "meralco.html"
if raw.exists():
    items, n, upd = parse_live(raw.read_text("utf-8"))
    print(f"saved page: {len(items)} of {n} schedule(s), {upd}")
    fail += not items or n != len(items)
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "m.json"
        merge(items, p); before = p.stat().st_mtime_ns
        merge(items, p); fail += p.stat().st_mtime_ns != before  # unchanged run must not rewrite
        merge([], p, complete=False)
        fail += json.loads(p.read_text("utf-8"))["schedules"][items[0]["id"]]["status"] != "listed"
        print("ok   merge: no rewrite when unchanged, no removals on incomplete page")

print("all passed" if not fail else f"{fail} failed")
raise SystemExit(1 if fail else 0)
