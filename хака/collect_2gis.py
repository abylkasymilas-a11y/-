"""
2GIS Places API арқылы Қызылордадағы бизнестерді жинап, businesses.csv файлына сақтайды.

Іске қосу (PowerShell):
    py -m pip install requests
    $env:DGIS_KEY="сенің_кілтің"
    py collect_2gis.py

Жаңалықтар:
  - Байланыс үзілсе, 3 рет қайталап көреді.
  - Табылған нәтиже cache.json файлына сақталады. Қайта іске қосқанда
    дайын аймақ/салаларды қайта сұрамайды (demo лимитті үнемдейді).
  - Қате болған жұптар "ҚАТЕ" деп белгіленеді, 0 деп жазылмайды.
  - businesses.csv Excel-де ашық болса, businesses_new.csv-ге сақтайды.
"""
import csv
import json
import math
import os
import sys
import time

import requests

API_KEY = os.getenv("DGIS_KEY")
URL = "https://catalog.api.2gis.com/3.0/items"
CACHE_FILE = "cache.json"

from catalog import SECTORS, ZONES as _ZONES, is_relevant_business

# Аймақтар мен салалар catalog.py файлынан алынады.
# Жаңа сала қосу: catalog.py-ға S(...) жолын қос, содан кейін осы скриптті іске қос
# (cache.json бар болғандықтан, тек жаңа салалар сұралады).
ZONES = {z["name"]: (z["lon"], z["lat"]) for z in _ZONES}
ZONE_RADIUS = {z["name"]: (z.get("radius") or 1500) for z in _ZONES}
CATEGORIES_ALL = {s["category"]: s["query_ru"] for s in SECTORS}

# Лимитті үнемдеу үшін бағыт бойынша жинауға болады, мысалы:  py collect_2gis.py food kids
# Бағыттар: food, kids, beauty, auto, repair, leisure, trade, build. Ештеңе жазбасаң, бәрі жиналады.
from catalog import group_of

_only = set(sys.argv[1:])
CATEGORIES = {c: q for c, q in CATEGORIES_ALL.items() if not _only or group_of(c) in _only}

MAX_PAGES = 5
PAGE_SIZE = 10


def get_json(params):
    """Сұрауды 3 рет қайталайды. Сәтсіз болса None қайтарады."""
    for attempt in range(3):
        try:
            r = requests.get(URL, params=params, timeout=20)
            return r.json()
        except Exception:
            # қатені толық шығармаймыз: URL ішінде API кілті бар
            print(f"  байланыс қатесі ({attempt + 1}/3), күте тұрамын...")
            time.sleep(3 * (attempt + 1))
    return None


def fetch(query, lon, lat, radius):
    """(нысандар тізімі, сәтті ме) қайтарады."""
    items = []
    for page in range(1, MAX_PAGES + 1):
        params = {
            "q": query,
            "point": f"{lon},{lat}",
            "radius": radius,
            "page": page,
            "page_size": PAGE_SIZE,
            "fields": "items.point,items.address_name",
            "key": API_KEY,
        }
        data = get_json(params)
        if data is None:
            return items, False

        code = (data.get("meta") or {}).get("code")
        if code not in (200, 404, None):
            msg = (data.get("meta") or {}).get("error", {}).get("message", "")
            print(f"  2GIS қатесі: код {code} {msg}")
            return items, False

        result = data.get("result")
        if not result or not result.get("items"):
            break
        items.extend(result["items"])
        if len(result["items"]) < PAGE_SIZE:
            break
        time.sleep(0.3)
    return items, True


def load_cache():
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(cache):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)


def distance_to_zone(point, zone):
    """Координаттан аймақ орталығына дейінгі жуық қашықтық (салыстыру үшін)."""
    lon, lat = point.get("lon"), point.get("lat")
    zlon, zlat = ZONES[zone]
    if lon is None or lat is None:
        return float("inf")
    return math.hypot((lon - zlon) * math.cos(math.radians(zlat)), lat - zlat)


def main():
    if not API_KEY:
        raise SystemExit("DGIS_KEY табылмады. Кілтті орта айнымалысына жаз.")

    cache = load_cache()
    failed = []

    for zone, (lon, lat) in ZONES.items():
        for category, query in CATEGORIES.items():
            key = f"{zone}|{category}"
            if key in cache:
                print(f"{zone} | {category}: кэштен ({len(cache[key])})")
                continue
            found, ok = fetch(query, lon, lat, ZONE_RADIUS[zone])
            if not ok:
                print(f"{zone} | {category}: ҚАТЕ, кейін қайта іске қос")
                failed.append(key)
                continue
            if len(found) >= MAX_PAGES * PAGE_SIZE:
                print(f"  !!! {zone} | {category}: шекке жетті ({len(found)}), нақты сан көбірек")
            cache[key] = found
            save_cache(cache)
            print(f"{zone} | {category}: {len(found)} нысан")

    rows, seen = [], {}
    for zone in ZONES:
        for category in CATEGORIES_ALL:
            for it in cache.get(f"{zone}|{category}", []):
                if not is_relevant_business(category, it.get("name"), it.get("address_name", "")):
                    continue
                point = it.get("point") or {}
                k = (it.get("id"), category)
                row = {
                    "zone": zone,
                    "category": category,
                    "id": it.get("id"),
                    "name": it.get("name"),
                    "address": it.get("address_name", ""),
                    "lon": point.get("lon"),
                    "lat": point.get("lat"),
                }
                if k in seen:
                    old_i = seen[k]
                    if distance_to_zone(point, zone) < distance_to_zone(
                        {"lon": rows[old_i]["lon"], "lat": rows[old_i]["lat"]}, rows[old_i]["zone"]
                    ):
                        rows[old_i] = row
                else:
                    seen[k] = len(rows)
                    rows.append(row)

    fields = ["zone", "category", "id", "name", "address", "lon", "lat"]
    out = "businesses.csv"
    try:
        f = open(out, "w", newline="", encoding="utf-8-sig")
    except PermissionError:
        out = "businesses_new.csv"
        print("\nbusinesses.csv ашық тұр (Excel?). businesses_new.csv-ге сақтаймын.")
        print("Excel-ді жауып, businesses_new.csv атын businesses.csv деп өзгерт.")
        f = open(out, "w", newline="", encoding="utf-8-sig")
    with f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    print(f"\nДайын: {len(rows)} жол {out} файлына сақталды.")
    if failed:
        print(f"ҚАТЕ болған жұптар: {len(failed)}. Интернетті тексеріп, скриптті қайта іске қос.")


if __name__ == "__main__":
    main()
