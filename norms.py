"""
Ресми нормалар. Әр норманың қайдан алынғаны көрсетілген.
"Болжам" деп белгіленген сандар ресми емес, жоба болжамы: оларды нақты деректермен тексеру керек.
"""

# 1) Азық-түлікті рационалды тұтыну нормасы: кг/жыл бір адамға.
#    Дереккөз: ҚР Ұлттық экономика министрінің 2016 жылғы 9 желтоқсандағы бұйрығымен бекітілген
#    ғылыми негізделген физиологиялық тұтыну нормалары (орташа жан басына).
FOOD_NORMS_KG_YEAR = {
    "bread": 109,   # нан өнімдері (ұн, жарма, бұршақ дақылдары)
    "veg": 149,     # көкөніс және бақша өнімдері
    "fruit": 132,   # жеміс-жидек
    "meat": 78.4,   # ет және ет өнімдері
    "fish": 14,     # балық және балық өнімдері
    "milk": 301,    # сүт және сүт өнімдері
    "sugar": 33,    # қант және кондитерлік бұйымдар
}

# 2) Сауда алаңымен қамтамасыз ету: 1000 адамға ең аз сауда алаңы, шаршы метр.
#    Дереккөз: ҚР Сауда және интеграция министрінің 2021 жылғы 30 желтоқсандағы бұйрығы
#    (2022 жылғы 21 қаңтардан күшінде). Қызылорда облысы және ҚР бойынша орташа.
RETAIL_AREA_M2_PER_1000 = {"kyzylorda_region": 542, "kz_average": 621}

# Қай салаларда ресми норма қолданылады.
#   channel_share: қажеттіліктің шағын дүкендерден алынатын үлесі: бастапқы болжам
#                  (қалғаны базар, супермаркет, өз шаруашылығы, жеткізу арқылы)
#   kg_per_visit:  бір келуде орта есеппен неше кг сатып алынады: БОЛЖАМ
NORM_SECTORS = {
    "азық-түлік дүкені": {
        "items": ["bread", "veg", "fruit", "meat", "fish", "milk", "sugar"],
        "channel_share": 0.15,
        "kg_per_visit": 4.0,
    },
    "көкөніс дүкені": {
        "items": ["veg", "fruit"],
        "channel_share": 0.10,
        "kg_per_visit": 2.5,
    },
}


def norm_market(category, population):
    """Ресми норма бойынша аймақтағы айлық клиент келуі. Норма жоқ салада None қайтарады."""
    cfg = NORM_SECTORS.get(category)
    if not cfg or not population:
        return None
    kg_year = sum(FOOD_NORMS_KG_YEAR[i] for i in cfg["items"])
    need_kg_month = population * kg_year / 12
    via_stores = need_kg_month * cfg["channel_share"]
    return {
        "kg_per_capita_year": round(kg_year, 1),
        "need_tons_month": round(need_kg_month / 1000),
        "channel_share": cfg["channel_share"],
        "kg_per_visit": cfg["kg_per_visit"],
        "visits_per_month": via_stores / cfg["kg_per_visit"],
    }


def retail_area_norm_m2(population):
    """Қала халқына ресми норма бойынша керек ең аз сауда алаңы (Қызылорда облысы нормасы)."""
    return population * RETAIL_AREA_M2_PER_1000["kyzylorda_region"] / 1000

