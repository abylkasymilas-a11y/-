"""
Есептеу модулі. kyzylorda.db дерекқорынан оқып, екі режимді есептейді:

  recommend(budget)                       -> 1-режим: бюджетке қандай сала ашу керек
  evaluate(category, zone, budget)        -> 2-режим: идея жақсы ма

Іске қосып көру:   py engine.py

Сандарды осы код есептейді. ИИ тек дайын нәтижені түсіндіреді.
Салалар мен аймақтар catalog.py ішінде жазылады (create_db.py дерекқорға салады).
Барлық сандар ҮЛГІ, нақты деректермен ауыстыр.
"""
import json
import math
import sqlite3

from catalog import CITY_DEMOGRAPHICS, DEMAND, DEMAND_AUDIENCE, LICENSED, LOCAL_DAILY_BENCHMARKS, MONTHLY_MEMBERSHIP_BENCHMARKS, NICHE, SECTORS, ZONES, is_relevant_business
from norms import norm_market

DB = "kyzylorda.db"
CAP = 50           # 2GIS demo шегі: 50 болса, нақты сан көбірек
CALENDAR_DAYS = 30  # айлық орташа есепке алынған күнтізбелік күн саны
POI_RADIUS = 1500  # метр, аймақ орталығынан
TAX_SHARE = 0.04     # ҮЛГІ: салық шамамен, ресми сайттан тексер
UTILITIES_SHARE = 0.03  # ҮЛГІ: коммуналдық төлемдер
MARKETING_SHARE = 0.02  # ҮЛГІ: жарнама және SMM
OTHER_SHARE = 0.03      # ҮЛГІ: ұсақ/күтпеген шығындар
PAYROLL_LOAD = 1.10  # ҮЛГІ: жалақыға жұмыс беруші жарналары қосылады, ресми сайттан тексер
RAMP_MONTHS = 2      # ашылған соң алғашқы айларда клиент аз болады, өзін ақтау мерзіміне қосылады
CAP_MULT = 1.2       # клиент саны саланың шегінен (clients_max) 20%-дан артық болмайды
MONTHLY_VISIT_CAP = {"маникюр": 115}  # бір жаңа маникюр студиясына арналған сақ болжам
WEEKDAY_NAMES = ["Дүйсенбі", "Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма", "Сенбі", "Жексенбі"]
WEEKDAY_NAMES_RU = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
# Апта күндеріндегі ағым — бастапқы үлгі, кәсіп иесі өз дерегімен өзгерте алады.
WEEKLY_FACTORS = {
    "маникюр": [0.85, 0.68, 0.65, 0.85, 1.10, 1.45, 1.42],
    "шаштараз": [0.88, 0.82, 0.86, 0.95, 1.12, 1.30, 1.20],
    "сән салоны": [0.82, 0.78, 0.82, 0.92, 1.12, 1.38, 1.34],
    "автожуу": [0.88, 0.92, 0.95, 1.00, 1.08, 1.18, 0.99],
    "шаурма": [0.88, 0.88, 0.92, 1.00, 1.12, 1.28, 1.20],
    "наубайхана": [1.12, 1.10, 1.08, 1.00, 0.96, 0.92, 0.82],
    "кондитерлік": [0.86, 0.88, 0.92, 1.00, 1.12, 1.28, 1.26],
    "кофейня": [0.95, 0.92, 0.95, 1.00, 1.10, 1.15, 0.93],
    "кафе": [0.92, 0.92, 0.95, 1.00, 1.12, 1.20, 0.99],
    "спорт секциясы": [0.82, 0.95, 1.05, 1.05, 1.10, 1.20, 0.83],
    "робототехника": [0.78, 0.92, 1.05, 1.08, 1.12, 1.25, 0.83],
    "тіл мектебі": [0.82, 0.92, 1.04, 1.08, 1.12, 1.18, 0.84],
    "би студиясы": [0.78, 0.88, 1.00, 1.08, 1.12, 1.32, 1.10],
}

# Салмақтар (қосындысы 1). Презентацияда ашық көрсет.
# Салыстыру ұпайы: сұраныс 30%, клиент ағыны 15%, пайда үлесі 20%, жылдық қайтарым 35%.
# Бюджет баллды көтермейді: ол тек "ақша жете ме" деген шектеу.
W = {"demand": 0.30, "traffic": 0.15, "margin": 0.20, "roi": 0.35}
# Бюджетке қарай бизнес форматы таңдалады: ақшаң жетсе, үлкенірек формат (көбірек клиент, қызметкер, жалдау).
# Форматтың құны: шағын = саланың ең аз құны, орташа = ортасы, үлкен = ең көбі.
FORMATS = {
    "small": dict(scale=0.6, rent=0.7, staff=0.6),
    "medium": dict(scale=1.0, rent=1.0, staff=1.0),
    "large": dict(scale=1.6, rent=1.4, staff=1.6),
}
CAP_UPLIFT = 1.5  # 2GIS шегіне (50) жеткенде нақты бәсекелес саны көбірек: есепте 50 x 1,5 = 75 алынады
ROI_FULL = 1.0    # бюджеттің жылдық 100%-ы пайда болса, "бюджетті пайдалану" толық балл
SPOT_STEP = 500    # метр: карталағы үміткер нүктелер торының қадамы
SPOT_MAX = 1200    # метр: аймақ орталығынан ең алыс нүкте (2GIS деректі осы радиуста жиналған)
SPOT_R = 400       # метр: жергілікті бәсекелес/белсенділік санайтын радиус
SPOT_GAP = 700     # метр: таңдалған нүктелердің ең аз ара қашықтығы

# Маусым коэффициенттері — Қызылорда климатына арналған бастапқы жоспарлау сценарийі.
SEASON_FACTORS = {"winter": ("Қыс", 1.00), "spring": ("Көктем", 1.00),
                  "summer": ("Жаз", 1.00), "autumn": ("Күз", 1.00)}
SECTOR_SEASONS = {
    "автожуу": {"winter": 0.72, "spring": 1.20, "summer": 1.08, "autumn": 1.00},
    "шиномонтаж": {"winter": 0.80, "spring": 1.50, "summer": 0.65, "autumn": 1.60},
    "автосервис": {"winter": 0.95, "spring": 1.10, "summer": 0.95, "autumn": 1.20},
    "кофейня": {"winter": 0.92, "spring": 1.00, "summer": 1.12, "autumn": 0.96},
    "кафе": {"winter": 0.92, "spring": 1.00, "summer": 1.12, "autumn": 0.96},
    "шаурма": {"winter": 0.92, "spring": 1.00, "summer": 1.08, "autumn": 1.00},
    "наубайхана": {"winter": 1.06, "spring": 1.00, "summer": 0.94, "autumn": 1.00},
    "кондитерлік": {"winter": 0.96, "spring": 1.00, "summer": 1.04, "autumn": 1.00},
    "балмұздақ": {"winter": 0.15, "spring": 0.70, "summer": 1.50, "autumn": 0.60},
    "көкөніс дүкені": {"winter": 0.75, "spring": 0.90, "summer": 1.20, "autumn": 1.15},
    "курьерлік жеткізу": {"winter": 1.18, "spring": 1.00, "summer": 0.88, "autumn": 1.00},
    "спорт секциясы": {"winter": 1.08, "spring": 1.00, "summer": 0.62, "autumn": 1.18},
    "балалар орталығы": {"winter": 1.06, "spring": 1.00, "summer": 0.68, "autumn": 1.16},
    "робототехника": {"winter": 1.08, "spring": 1.00, "summer": 0.62, "autumn": 1.18},
}

POI_WEIGHTS = {"stop": 1, "school": 2, "university": 5, "dorm": 4, "office": 2, "market": 4}


def clip(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def dist_m(lon1, lat1, lon2, lat2):
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class Market:
    """Дерекқорды бір рет оқып, қала деңгейіндегі көрсеткіштерді дайындайды."""

    def __init__(self, db=DB):
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        self.zones = {r["name"]: dict(r) for r in con.execute("SELECT * FROM zones ORDER BY id")}
        # Ескі DB-дегі халық/атауларды ағымдағы каталогпен жаңартамыз.
        zone_catalog = {z["name"]: z for z in ZONES}
        legacy_zone_aliases = {
            "Аймақ 2": "Солтүстік-батыс бөлік",
            "Аймақ 3": "Оңтүстік-шығыс бөлік",
            "Аймақ 4": "Оңтүстік-батыс бөлік",
            "Солтүстік-батыс сектор (шартты)": "Солтүстік-батыс бөлік",
            "Оңтүстік-шығыс сектор (шартты)": "Оңтүстік-шығыс бөлік",
            "Оңтүстік-батыс сектор (шартты)": "Оңтүстік-батыс бөлік",
        }
        for zone_name, row in self.zones.items():
            catalog_name = legacy_zone_aliases.get(zone_name, zone_name)
            if catalog_name in zone_catalog:
                row.update(zone_catalog[catalog_name])
        # салалар category бойынша
        self.sectors = {r["category"]: dict(r) for r in con.execute("SELECT * FROM sectors ORDER BY id")}
        # Каталог — атаулар мен бастапқы жорамалдардың негізгі көзі; ескі DB атаулары интерфейске шықпасын.
        sector_catalog = {s["category"]: s for s in SECTORS}
        for category, row in self.sectors.items():
            if category in sector_catalog:
                row.update(sector_catalog[category])
        self.raw_counts = {}
        for r in con.execute("SELECT zone, category, COUNT(*) n FROM businesses GROUP BY zone, category"):
            self.raw_counts[(r["zone"], r["category"])] = r["n"]
        poi = [dict(r) for r in con.execute("SELECT kind, lon, lat FROM poi")]
        raw_points = [
            dict(r)
            for r in con.execute(
                "SELECT zone, category, lon, lat, name, address FROM businesses WHERE lon IS NOT NULL AND lat IS NOT NULL"
            )
        ]
        self.biz_points = [
            p for p in raw_points
            if is_relevant_business(p["category"], p.get("name"), p.get("address"))
        ]
        self.counts = {}
        for p in self.biz_points:
            key = (p["zone"], p["category"])
            self.counts[key] = self.counts.get(key, 0) + 1
        con.close()

        # Әр аймақтағы ең жиі кездесетін көше атауы (2GIS мекенжайынан): аймақты танып білу үшін бағдар
        from collections import Counter
        self.zone_hint = {}
        for zn in self.zones:
            streets = Counter()
            for p in self.biz_points:
                if p["zone"] == zn and p.get("address"):
                    st = p["address"].split(",")[0].strip()
                    if 3 <= len(st) <= 40 and not st[0].isdigit():
                        streets[st] += 1
            self.zone_hint[zn] = streets.most_common(1)[0][0] if streets else ""

        self.total_pop = sum(z["population"] or 0 for z in self.zones.values())
        self.has_poi = len(poi) > 0

        # Әр сала бойынша қаладағы барлық бизнес және тығыздық (10 мың адамға)
        self.total_by_cat = {c: 0 for c in self.sectors}
        for (z, c), n in self.counts.items():
            if c in self.total_by_cat:
                self.total_by_cat[c] += n
        self.city_density = {
            c: (n / self.total_pop * 10000 if self.total_pop else 0) for c, n in self.total_by_cat.items()
        }

        # Аймақтағы барлық бизнес саны (белсенділік белгісі)
        biz_total = {z: sum(n for (zz, c), n in self.counts.items() if zz == z) for z in self.zones}
        mx = max(biz_total.values()) if biz_total else 1
        self.biz_norm = {z: (v / mx if mx else 0) for z, v in biz_total.items()}

        self.poi_norm = {}
        if self.has_poi:
            raw = {}
            for zn, z in self.zones.items():
                s = 0
                for p in poi:
                    if p["lon"] is None or p["lat"] is None:
                        continue
                    if dist_m(z["lon"], z["lat"], p["lon"], p["lat"]) <= POI_RADIUS:
                        s += POI_WEIGHTS.get(p["kind"], 1)
                raw[zn] = s
            m = max(raw.values()) or 1
            self.poi_norm = {z: v / m for z, v in raw.items()}

    def examples(self, category, zone_name, n=6):
        """Осы аймақта сол саладағы бар бизнестердің атауы мен мекенжайы (идея беру үшін)."""
        out = []
        for p in self.biz_points:
            if p["zone"] == zone_name and p["category"] == category and p.get("name"):
                out.append(f"{p['name']} ({p['address']})" if p.get("address") else p["name"])
                if len(out) >= n:
                    break
        return out

    def rent(self, category, zone_name):
        """Саланың базалық жалдауы × аймақ коэффициенті."""
        return self.sectors[category]["rent_month"] * (self.zones[zone_name]["rent_factor"] or 1.0)


def pick_format(s, budget):
    """Бюджетке сыятын ең үлкен формат: (формат, құны теңгемен). Ақша жетпесе (None, ең аз құн)."""
    cmin, cmax = s["start_cost_min"] * 1e6, s["start_cost_max"] * 1e6
    mid = (cmin + cmax) / 2
    if budget >= cmax:
        return "large", cmax
    if budget >= mid:
        return "medium", mid
    if budget >= cmin:
        return "small", cmin
    return None, cmin


def _fin(s, clients, rent, staff=None, calendar_days=CALENDAR_DAYS, monthly_fee=None):
    revenue = clients * (s["avg_check"] if monthly_fee is None else monthly_fee)
    if monthly_fee is None:
        revenue *= calendar_days
    parts = {
        "product": revenue * s["var_share"],
        "tax": revenue * TAX_SHARE,
        "utilities": revenue * UTILITIES_SHARE,
        "marketing": revenue * MARKETING_SHARE,
        "other": revenue * OTHER_SHARE,
        "rent": rent,
        "payroll": (s["staff"] if staff is None else staff) * s["salary_month"] * PAYROLL_LOAD,
    }
    expenses = sum(parts.values())
    return revenue, expenses, revenue - expenses, parts


def analyze(m, category, zone_name, budget):
    s = m.sectors[category]
    z = m.zones[zone_name]
    warnings = []
    fmt_key, fmt_cost = pick_format(s, budget)
    F = FORMATS[fmt_key or "small"]
    # Шағын форматта да штат санын төменге дөңгелектемеу керек:
    # мысалы, 2 жуушыны 0.6 коэффициентімен 1 адамға түсіру қызмет қуатын бұрмалайды.
    staff_f = max(1, math.ceil(s["staff"] * F["staff"]))

    # 1) Нарық олқылығы
    comp = m.counts.get((zone_name, category), 0)
    comp_eff = comp * CAP_UPLIFT if comp >= CAP else comp  # шекке жетсе, нақты сан көбірек
    if comp >= CAP:
        warnings.append({"code": "capped", "cap": CAP, "est": int(CAP * CAP_UPLIFT)})
    if m.raw_counts.get((zone_name, category), 0) >= CAP:
        warnings.append({"code": "search_capped"})
    if m.total_by_cat[category] == 0:
        warnings.append({"code": "no_data"})
    # Нарық сыйымдылығы: аймақта айына қанша клиент келуі мүмкін және бір кәсіпке қаншасы тиеді.
    # "Бәсекелес жоқ" сұраныс бар дегенді білдірмейді, сондықтан сұранысты бөлек есептейміз.
    pop = z["population"] or 0
    share, freq = DEMAND.get(category, (0.05, 1))
    audience_key = DEMAND_AUDIENCE.get(category, "all")
    audience_share = CITY_DEMOGRAPHICS.get(audience_key, 1.0)
    eligible_population = pop * audience_share
    norm_reference = norm_market(category, pop)
    membership = MONTHLY_MEMBERSHIP_BENCHMARKS.get(category)
    local_range = (s["clients_min"], s["clients_max"]) if category in LOCAL_DAILY_BENCHMARKS else None
    if membership:
        students_midpoint = sum(membership["students"]) / 2
        zone_populations = [zone.get("population", 0) or 0 for zone in m.zones.values()]
        average_zone_population = sum(zone_populations) / len(zone_populations) if zone_populations else pop
        zone_weight = pop / average_zone_population if average_zone_population else 1.0
        market_visits = students_midpoint * zone_weight * (comp_eff + 1)
        norm = None
        demand_method = "local_monthly_students"
        local_range = None
    elif local_range:
        # Жергілікті күндік бағдарды шартты аймақ халқының орташа қалалық үлесіне
        # келтіріп салыстырамыз. Бұл аудан бойынша ресми клиент санағы емес.
        local_midpoint = sum(local_range) / 2
        zone_populations = [zone.get("population", 0) or 0 for zone in m.zones.values()]
        average_zone_population = sum(zone_populations) / len(zone_populations) if zone_populations else pop
        zone_weight = pop / average_zone_population if average_zone_population else 1.0
        market_visits = local_midpoint * CALENDAR_DAYS * zone_weight * (comp_eff + 1)
        norm = None  # ресми тұтыну нормасы жергілікті келу аралығын алмастырмайды
        demand_method = "local_daily"
    elif norm_reference:
        norm = norm_reference
        market_visits = norm["visits_per_month"]
        share = norm["channel_share"]
        freq = 1
        demand_method = "official_norm_plus_assumptions"
    else:
        norm = None
        market_visits = eligible_population * share * freq
        demand_method = "demographic_model"
    # Жергілікті күндік бағдар шағын нүктенің өзіне берілген; шағын формат оны
    # автоматты түрде қысқартпайды. Үлкен формат қана қуатты арттыра алады.
    client_scale = max(1.0, F["scale"]) if local_range else F["scale"]
    service_cap = (membership["students"][1] * CAP_MULT if membership else
                   s["clients_max"] * CALENDAR_DAYS * client_scale * CAP_MULT)
    if not membership and s.get("max_clients_per_staff_day"):
        service_cap = min(
            service_cap,
            s["max_clients_per_staff_day"] * staff_f * CALENDAR_DAYS,
        )
    market_potential = market_visits
    theoretical_per_business = market_potential / (comp_eff + 1)
    per_business = theoretical_per_business
    # Сұраныс үлестері тек бастапқы болжам. Бір кәсіптің сатылым болжамы қызмет қуатынан аспайды.
    per_business = min(per_business, service_cap, MONTHLY_VISIT_CAP.get(category, service_cap))
    serviceable_visits = per_business * (comp_eff + 1)
    needed = (sum(membership["students"]) / 2 if membership else
              (s["clients_min"] + s["clients_max"]) / 2 * CALENDAR_DAYS * F["scale"])
    demand_ratio = per_business / needed if needed else 0
    # ratio 1/16 -> 0, 1 -> 0,5, 4 -> 0,75, 16 және жоғары -> 1 (логарифмдік шкала, тез қанығып кетпейді)
    demand = clip((math.log2(demand_ratio) + 4) / 8) if demand_ratio > 0 else 0.0
    if demand_ratio < 1:
        warnings.append({"code": "demand_low"})
    if category in NICHE:
        warnings.append({"code": "niche_check"})

    # 2) Проходимость
    if m.has_poi:
        traffic = 0.6 * m.poi_norm.get(zone_name, 0) + 0.4 * m.biz_norm.get(zone_name, 0)
        traffic_src = "poi_biz"
    else:
        traffic = m.biz_norm.get(zone_name, 0)
        traffic_src = "biz_only"
        warnings.append({"code": "traffic_biz_only"})

    # Халық көп жүретін орындарда (Арбат, алаң, базар) қолмен берілген рейтинг ескеріледі
    rating = z.get("traffic")
    if rating is not None:
        traffic = 0.4 * traffic + 0.6 * rating
        traffic_src = "rating_biz"
        warnings = [w for w in warnings if w["code"] != "traffic_biz_only"]

    # 3) Қаржы (диапазон), жалдау аймаққа қарай өзгереді
    rent = m.rent(category, zone_name) * F["rent"]
    factor = (0.5 + traffic) * (0.6 + 0.8 * demand)
    cap = s["clients_max"] * client_scale * CAP_MULT
    if s.get("max_clients_per_staff_day"):
        cap = min(cap, s["max_clients_per_staff_day"] * staff_f)
    cap_d = per_business / CALENDAR_DAYS  # күнтізбелік күннің орташа сұранысы
    if membership:
        c_lo = min(membership["students"][0] * factor, per_business, service_cap)
        c_hi = min(membership["students"][1] * factor, per_business, service_cap)
        r_lo, e_lo, p_lo, parts_lo = _fin(s, c_lo, rent, staff_f, monthly_fee=membership["fee"][0])
        r_hi, e_hi, p_hi, parts_hi = _fin(s, c_hi, rent, staff_f, monthly_fee=membership["fee"][1])
        r_mid, _, p_mid, _ = _fin(s, (c_lo + c_hi) / 2, rent, staff_f, monthly_fee=sum(membership["fee"]) / 2)
    elif local_range:
        # Жергілікті бақылау аралығы күндік көрсеткіштің бастапқы шегі; оны трафик көбейтпейді.
        c_lo = min(s["clients_min"] * client_scale, cap, cap_d)
        c_hi = min(s["clients_max"] * client_scale, cap, cap_d)
        r_lo, e_lo, p_lo, parts_lo = _fin(s, c_lo, rent, staff_f)
        r_hi, e_hi, p_hi, parts_hi = _fin(s, c_hi, rent, staff_f)
        r_mid, _, p_mid, _ = _fin(s, (c_lo + c_hi) / 2, rent, staff_f)
    else:
        c_lo = min(s["clients_min"] * client_scale * factor, cap, cap_d)
        c_hi = min(s["clients_max"] * client_scale * factor, cap, cap_d)
        r_lo, e_lo, p_lo, parts_lo = _fin(s, c_lo, rent, staff_f)
        r_hi, e_hi, p_hi, parts_hi = _fin(s, c_hi, rent, staff_f)
        r_mid, _, p_mid, _ = _fin(s, (c_lo + c_hi) / 2, rent, staff_f)
    margin = p_mid / r_mid if r_mid else 0
    margin_score = clip(margin / 0.5)  # 50% маржа = толық балл (шағын бизнесте сирек)

    # 4) Бюджет: формат таңдалды. Бюджетті қаншалықты тиімді пайдаланатынын бағалаймыз
    affordable = fmt_key is not None
    if not affordable:
        warnings.append({"code": "budget_short", "min": s["start_cost_min"]})
    elif fmt_key == "small" and budget < s["start_cost_max"] * 1e6:
        # Ең төменгі сметаға ғана жеткен бюджетте күтпеген шығынға қор қалмауы мүмкін.
        warnings.append({"code": "budget_tight", "min": s["start_cost_min"], "max": s["start_cost_max"]})
    budget_use = clip(fmt_cost / budget) if budget > 0 else 0.0   # бюджеттің қанша бөлігі жұмсалады
    roi_score = clip(p_mid * 12 / budget / ROI_FULL) if budget > 0 else 0.0  # бюджеттен жылдық пайда
    if not affordable:
        roi_score = 0.0

    # Орталық аймақ әрқашан "ең көп" болмас үшін, ағын балы 0,3-1 аралығында
    traffic_score = 0.3 + 0.7 * traffic
    base = (
        W["demand"] * demand + W["traffic"] * traffic_score + W["margin"] * margin_score + W["roi"] * roi_score
    )
    score = 100 * base
    if p_hi <= 0:
        score = 0
    elif p_lo <= 0:
        score *= 0.5
    budget_fit = budget_use

    cost_fmt = fmt_cost
    payback = None
    if p_lo > 0:
        # + RAMP_MONTHS: ашылған соң алғашқы айларда клиент аз
        payback = [
            round(cost_fmt / p_hi + RAMP_MONTHS, 1),
            round(cost_fmt / p_lo + RAMP_MONTHS, 1),
        ]
        if payback[0] < 4:
            warnings.append({"code": "too_optimistic"})
    elif p_hi > 0:
        warnings.append({"code": "profit_uncertain"})
    else:
        warnings.append({"code": "no_profit"})
    if margin > 0.40:
        warnings.append({"code": "margin_high"})
    if category in LICENSED:
        warnings.append({"code": "license"})
    if not s["verified"]:
        warnings.append({"code": "local_basis" if local_range or membership else "unverified"})

    confidence = "local" if local_range or membership else ("low" if (not s["verified"] or comp >= CAP or not m.has_poi) else "medium")
    rnd = lambda x: int(round(x, -3))
    round5 = lambda x: int(round(x / 5) * 5)
    sector_factors = SECTOR_SEASONS.get(category, {})
    seasonal_cashflow = []
    for season_key, (season_name, default_factor) in SEASON_FACTORS.items():
        season_factor = sector_factors.get(season_key, default_factor)
        season_lo = min(c_lo * season_factor, service_cap if membership else cap)
        season_hi = min(c_hi * season_factor, service_cap if membership else cap)
        if membership:
            rev_lo, exp_lo, profit_lo, season_parts_lo = _fin(s, season_lo, rent, staff_f, monthly_fee=membership["fee"][0])
            rev_hi, exp_hi, profit_hi, season_parts_hi = _fin(s, season_hi, rent, staff_f, monthly_fee=membership["fee"][1])
        else:
            rev_lo, exp_lo, profit_lo, season_parts_lo = _fin(s, season_lo, rent, staff_f)
            rev_hi, exp_hi, profit_hi, season_parts_hi = _fin(s, season_hi, rent, staff_f)
        rev_lo_display, rev_hi_display = rnd(rev_lo), rnd(rev_hi)
        exp_lo_display = sum(rnd(value) for value in season_parts_lo.values())
        exp_hi_display = sum(rnd(value) for value in season_parts_hi.values())
        seasonal_cashflow.append({"season": season_name, "factor": season_factor,
                                  "revenue": [rev_lo_display, rev_hi_display],
                                  "expenses": [exp_lo_display, exp_hi_display],
                                  "profit": [rev_lo_display - exp_lo_display, rev_hi_display - exp_hi_display]})
    fixed_monthly = rent + parts_lo["payroll"]
    contribution = max(0.01, 1 - s["var_share"] - TAX_SHARE - UTILITIES_SHARE - MARKETING_SHARE - OTHER_SHARE)
    break_even_clients_day = (
        fixed_monthly / (sum(membership["fee"]) / 2 * contribution) if membership
        else fixed_monthly / (s["avg_check"] * CALENDAR_DAYS * contribution) if s["avg_check"] else 0
    )
    weekly_factors = WEEKLY_FACTORS.get(category, [0.95, 0.95, 0.98, 1.00, 1.08, 1.10, 0.94])
    weekly_avg = sum(weekly_factors) / len(weekly_factors)
    weekly_factors = [factor / weekly_avg for factor in weekly_factors]
    displayed_expense_parts = {
        key: [rnd(parts_lo[key]), rnd(parts_hi[key])] for key in parts_lo
    }
    displayed_revenue = [rnd(r_lo), rnd(r_hi)]
    displayed_expenses = [
        sum(parts[index] for parts in displayed_expense_parts.values())
        for index in (0, 1)
    ]
    displayed_profit = [
        displayed_revenue[index] - displayed_expenses[index] for index in (0, 1)
    ]
    return {
        "sector": category,
        "sector_kk": s["name"],
        "sector_ru": s["name_ru"] or s["name"],
        "zone": zone_name,
        "zone_kk": z["name"] or zone_name,
        "zone_ru": z["name_ru"] or zone_name,
        "score_percent": round(score),
        "affordable": affordable,
        "confidence": confidence,
        "components": {
            "demand": round(demand, 2),
            "traffic": round(traffic, 2),
            "budget_fit": round(budget_fit, 2),
            "margin": round(margin_score, 2),
        },
        "market": {
            "visits_per_month": int(round(market_potential, -1)),
            "per_business": round5(per_business),
            "theoretical_per_business": round5(theoretical_per_business),
            "serviceable_visits_per_month": int(round(serviceable_visits, -1)),
            "needed": int(round(needed, -1)),
            "ratio": round(demand_ratio, 2),
            "share": share,
            "freq": freq,
            "audience": audience_key,
            "audience_share": audience_share,
            "eligible_population": int(round(eligible_population)),
            "population": pop,
            "norm": norm,
            "local_daily_range": list(local_range) if local_range else None,
            "demand_method": demand_method,
        },
        "competitors_in_zone": comp,
        "competitors_modeled": comp_eff,
        "competitors_capped": comp >= CAP,
        "traffic_source": traffic_src,
        "rent_month": rnd(rent),
        "rent_factor": z["rent_factor"],
        "start_cost_mln": [s["start_cost_min"], s["start_cost_max"]],
        "format": fmt_key or "small",
        "format_cost_mln": round(cost_fmt / 1e6, 1),
        "competitors_estimated": int(comp * CAP_UPLIFT) if comp >= CAP else comp,
        "clients_per_day": [round(c_lo, 1), round(c_hi, 1)],
        "monthly_students": [round(c_lo, 1), round(c_hi, 1)] if membership else None,
        "monthly_fee_range": list(membership["fee"]) if membership else None,
        "business_model": "monthly_membership" if membership else "daily_service",
        "calendar_days_per_month": CALENDAR_DAYS,
        "service_capacity_per_day": cap,
        "service_capacity_monthly_students": service_cap if membership else None,
        "avg_check": s["avg_check"],
        "break_even_clients_day": round(break_even_clients_day, 1),
        "fixed_monthly_cost": rnd(fixed_monthly),
        "variable_cost_share": round(1 - contribution, 3),
        "weekly_profile": [
            {"day": WEEKDAY_NAMES[i], "day_ru": WEEKDAY_NAMES_RU[i], "factor": weekly_factors[i]}
            for i in range(7)
        ],
        "staff": staff_f,
        "salary_month": s["salary_month"],
        "payroll_month": rnd(parts_lo["payroll"]),
        "expense_breakdown": displayed_expense_parts,
        "seasonal_cashflow": seasonal_cashflow,
        "monthly_revenue": displayed_revenue,
        "monthly_expenses": displayed_expenses,
        "monthly_profit": displayed_profit,
        "payback_months": payback,
        "warnings": warnings,
    }


def recommend(budget, top=8, m=None, only=None):
    """1-режим: бюджет бойынша ең жақсы салалар (әр сала үшін ең жақсы аймақпен).
    2GIS деректі әлі жиналмаған салалар көрсетілмейді."""
    m = m or Market()
    best = {}
    for cat in m.sectors:
        if only is not None and cat not in only:
            continue
        if m.total_by_cat[cat] == 0:
            continue
        for zn in m.zones:
            r = analyze(m, cat, zn, budget)
            if not r["affordable"]:
                continue
            if r["monthly_profit"][0] <= 0:
                continue  # сақ сценарийде пайдасы жоқ саланы ашуға тікелей ұсынысқа қоспаймыз
            if cat not in best or r["score_percent"] > best[cat]["score_percent"]:
                best[cat] = r
    items = sorted(best.values(), key=lambda r: -r["score_percent"])[:top]
    out = {"mode": 1, "budget": budget, "results": items}
    if not items:
        cheapest = min(m.sectors.values(), key=lambda s: s["start_cost_min"])
        out["message"] = f"{cheapest['name']}: {cheapest['start_cost_min']} млн тг-ден"
    return out


def evaluate(category, zone_name, budget, m=None):
    """2-режим: клиент идеясын бағалайды."""
    m = m or Market()
    r = analyze(m, category, zone_name, budget)
    if not r["affordable"]:
        verdict = "ЖАМАН (бюджет жетпейді)"
    elif r["score_percent"] >= 65:
        verdict = "ЖАҚСЫ"
    elif r["score_percent"] >= 45:
        verdict = "ОРТАША"
    else:
        verdict = "ЖАМАН"

    other_zones = sorted(
        (analyze(m, category, zn, budget) for zn in m.zones if zn != zone_name),
        key=lambda x: -x["score_percent"],
    )
    other_sectors = sorted(
        (
            analyze(m, c, zone_name, budget)
            for c in m.sectors
            if c != category and m.total_by_cat[c] > 0
        ),
        key=lambda x: -x["score_percent"],
    )
    other_sectors = [x for x in other_sectors if x["affordable"]]
    viable_alternatives = [x for x in other_sectors if x["monthly_profit"][0] > 0]
    return {
        "mode": 2,
        "budget": budget,
        "verdict": verdict,
        "result": r,
        "rent_by_zone": {zn: int(round(m.rent(category, zn), -3)) for zn in m.zones},
        "spots": best_spots(m, category, budget),
        "better_zone": other_zones[0] if other_zones and other_zones[0]["score_percent"] > r["score_percent"] else None,
        "better_sector_in_zone": other_sectors[0] if other_sectors and other_sectors[0]["score_percent"] > r["score_percent"] else None,
        "alternative_sector": viable_alternatives[0] if viable_alternatives else None,
    }


def best_spots(m, category, budget, top=5):
    """Картада көрсетілетін ашуға тиімді нүктелер.
    Аймақ балын алып, әр аймақ ішінде торлы нүктелерді жергілікті бәсекелес саны мен
    белсенділік (айналадағы бизнес саны) бойынша бағалайды. Нүкте балы аймақ балынан
    жоғары болмайды (ең көбі 100%, ең азы 70%-ы)."""
    zone_res = {zn: analyze(m, category, zn, budget) for zn in m.zones}
    pts = m.biz_points
    same = [p for p in pts if p["category"] == category]
    cands = []
    for zn, z in m.zones.items():
        if zone_res[zn]["score_percent"] <= 0:
            continue
        lat0 = math.radians(z["lat"])
        rad = z.get("radius") or 1500
        step = 250 if rad <= 800 else SPOT_STEP
        limit = min(SPOT_MAX, rad)
        for i in range(-2, 3):
            for j in range(-2, 3):
                dy, dx = i * step, j * step
                if math.hypot(dx, dy) > limit:
                    continue
                lat = z["lat"] + dy / 111320
                lon = z["lon"] + dx / (111320 * math.cos(lat0))
                comp = sum(1 for p in same if dist_m(lon, lat, p["lon"], p["lat"]) <= SPOT_R)
                act = sum(1 for p in pts if dist_m(lon, lat, p["lon"], p["lat"]) <= SPOT_R)
                cands.append({"zone": zn, "zone_kk": z["name"] or zn, "zone_ru": z["name_ru"] or zn, "lat": lat, "lon": lon,
                              "comp": comp, "act": act, "zone_score": zone_res[zn]["score_percent"]})
    if not cands:
        return []
    max_act = max(c["act"] for c in cands) or 1
    for c in cands:
        local_gap = 1 / (1 + c["comp"])
        local_act = c["act"] / max_act
        c["score"] = round(c["zone_score"] * (0.7 + 0.3 * (0.5 * local_gap + 0.5 * local_act)))
    cands.sort(key=lambda c: -c["score"])
    picked = []
    for c in cands:
        if c["score"] < 45:
            break
        if all(dist_m(c["lon"], c["lat"], q["lon"], q["lat"]) >= SPOT_GAP for q in picked):
            picked.append(c)
        if len(picked) >= top:
            break
    for c in picked:  # белгілі нысан бойынша бағдар (2GIS мекенжайы)
        near = [p for p in pts if p.get("address") and dist_m(c["lon"], c["lat"], p["lon"], p["lat"]) <= 300]
        if near:
            p = min(near, key=lambda p: dist_m(c["lon"], c["lat"], p["lon"], p["lat"]))
            c["landmark"] = f"{p['address']} ({p['name']})" if p.get("name") else p["address"]
        else:
            c["landmark"] = ""
        c["competitors_near"] = c.pop("comp")
        c.pop("act", None)
    return picked


if __name__ == "__main__":
    market = Market()
    print("=== 1-РЕЖИМ: бюджет 5 000 000 тг ===")
    res = recommend(5_000_000, m=market)
    for r in res["results"]:
        print(
            f"{r['sector_kk']} | {r['zone']} | {r['score_percent']}% | жалдау {r['rent_month']:,} | "
            f"пайда {r['monthly_profit'][0]:,}-{r['monthly_profit'][1]:,} тг/ай | өзін ақтау {r['payback_months']} ай"
        )
    print("\n=== 2-РЕЖИМ: компьютер клубы, бірінші орын, бюджет 12 000 000 тг ===")
    first_zone = next(iter(market.zones))
    ev = evaluate("компьютер клубы", first_zone, 12_000_000, m=market)
    print("Үкім:", ev["verdict"], f"({ev['result']['score_percent']}%)")
    print("Жалдау аймақтар бойынша:", ev["rent_by_zone"])
    print("\nТолық JSON:")
    print(json.dumps(ev["result"], ensure_ascii=False, indent=2))
