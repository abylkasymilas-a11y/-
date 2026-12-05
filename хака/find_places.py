"""
Халық көп жүретін орындардың (Арбат, алаң, базар, вокзал...) координатасын 2GIS арқылы табады
және hotspots.json файлына сақтайды. Бұл ~8 сұраныс жұмсайды.

Іске қосу (PowerShell):
    $env:DGIS_KEY="2GIS кілтің"
    py find_places.py

Әр орын үшін 2GIS таныстырған нұсқалар шығады:
    Enter басу = 1-нұсқа дұрыс,  нөмір жазу = басқа нұсқа,  0 = бұл орынды өткізіп жіберу.
Қаланы өзің білесің, сондықтан дұрыс емес нұсқаны таңдамай, өзің шеш.
Орындардың тізімі (қосу, өшіру, баға беру) catalog.py ішіндегі HOTSPOTS-та.
"""
import json
import os

import requests

from catalog import HOTSPOTS

KEY = os.getenv("DGIS_KEY")
URL = "https://catalog.api.2gis.com/3.0/items"
CITY_POINT = "65.50,44.84"  # Қызылорда шамамен орталығы
CITY_RADIUS = 20000         # метр
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hotspots.json")


def search(query):
    params = {
        "q": query,
        "point": CITY_POINT,
        "radius": CITY_RADIUS,
        "page_size": 5,
        "fields": "items.point,items.address_name",
        "key": KEY,
    }
    try:
        data = requests.get(URL, params=params, timeout=20).json()
    except Exception:
        print("  байланыс қатесі (интернетті тексеріңіз)")
        return None
    code = (data.get("meta") or {}).get("code")
    if code not in (200, 404, None):
        msg = (data.get("meta") or {}).get("error", {}).get("message", "")
        print(f"  2GIS қатесі: код {code} {msg}")
        return None
    return [it for it in (data.get("result") or {}).get("items", []) if it.get("point")]


def main():
    if not KEY:
        raise SystemExit("DGIS_KEY табылмады. Алдымен: $env:DGIS_KEY=\"кілтің\"")

    saved = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}

    for h in HOTSPOTS:
        if h["key"] in saved:
            print(f"{h['name']}: бұрын таңдалған ({saved[h['key']].get('found', '')}), өткіздім")
            continue
        print(f"\n=== {h['name']} (іздеу: {h['query']}) ===")
        items = search(h["query"])
        if items is None:
            print("  өткіздім, кейін қайта іске қос")
            continue
        if not items:
            print("  2GIS ештеңе таппады. catalog.py-да query сөзін өзгертіп көр.")
            continue
        for n, it in enumerate(items, 1):
            addr = it.get("address_name", "")
            print(f"  {n}. {it.get('name', '')} | {addr}")
        ans = input("  Қайсысы дұрыс? (Enter = 1, 0 = өткізу): ").strip()
        if ans == "0":
            continue
        idx = int(ans) - 1 if ans.isdigit() and 1 <= int(ans) <= len(items) else 0
        it = items[idx]
        saved[h["key"]] = {
            "lon": it["point"]["lon"],
            "lat": it["point"]["lat"],
            "found": f"{it.get('name', '')} | {it.get('address_name', '')}",
        }
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(saved, f, ensure_ascii=False, indent=1)

    print(f"\nДайын: {len(saved)} орын hotspots.json файлына сақталды.")
    print("Келесі қадам: py collect_2gis.py food    (немесе бағытты өзгерт, немесе бос қалдыр = бәрі)")
    print("Содан кейін: py create_db.py  және  py -m streamlit run app.py")


if __name__ == "__main__":
    main()
