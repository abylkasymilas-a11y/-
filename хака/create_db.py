"""
kyzylorda.db дерекқорын жасайды. Аймақтар мен салалар catalog.py файлынан оқылады.
Бизнес деректі businesses.csv файлынан жүктеледі (collect_2gis.py жасайды).

Іске қосу:  py create_db.py     (қайта іске қосса, дерекқор нөлден жасалады)
"""
import csv
import os
import sqlite3

from catalog import SECTORS, ZONES

DB = "kyzylorda.db"
if os.path.exists(DB):
    os.remove(DB)

con = sqlite3.connect(DB)
cur = con.cursor()
cur.executescript(
    """
CREATE TABLE zones (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_ru TEXT,
    population INTEGER, lon REAL, lat REAL, rent_factor REAL DEFAULT 1.0,
    traffic REAL, radius INTEGER
);
CREATE TABLE sectors (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_ru TEXT,
    category TEXT, query_ru TEXT,
    start_cost_min REAL, start_cost_max REAL,
    rent_month INTEGER, salary_month INTEGER, staff INTEGER, avg_check INTEGER,
    clients_min REAL, clients_max REAL, var_share REAL,
    verified INTEGER DEFAULT 0
);
CREATE TABLE businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zone TEXT, category TEXT, ext_id TEXT, name TEXT, address TEXT, lon REAL, lat REAL
);
CREATE TABLE poi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT, name TEXT, lon REAL, lat REAL
);
"""
)

zcols = ["name", "name_ru", "population", "lon", "lat", "rent_factor", "traffic", "radius"]
cur.executemany(
    f"INSERT INTO zones ({','.join(zcols)}) VALUES ({','.join('?' * len(zcols))})",
    [tuple(z.get(c) for c in zcols) for z in ZONES],
)
scols = [
    "name", "name_ru", "category", "query_ru", "start_cost_min", "start_cost_max",
    "rent_month", "salary_month", "staff", "avg_check", "clients_min", "clients_max",
    "var_share", "verified",
]
cur.executemany(
    f"INSERT INTO sectors ({','.join(scols)}) VALUES ({','.join('?' * len(scols))})",
    [tuple(s[c] for c in scols) for s in SECTORS],
)

if os.path.exists("businesses.csv"):
    with open("businesses.csv", encoding="utf-8-sig") as f:
        rows = [
            (r["zone"], r["category"], r["id"], r["name"], r["address"], r["lon"] or None, r["lat"] or None)
            for r in csv.DictReader(f)
        ]
    cur.executemany(
        "INSERT INTO businesses (zone, category, ext_id, name, address, lon, lat) VALUES (?,?,?,?,?,?,?)",
        rows,
    )
    print(f"businesses.csv жүктелді: {len(rows)} жол")
else:
    print("businesses.csv табылмады, businesses кестесі бос.")
con.commit()

print("\nСалалар:", len(SECTORS), "| Аймақтар:", len(ZONES))
have = {r[0] for r in cur.execute("SELECT DISTINCT category FROM businesses")}
missing = [s["name"] for s in SECTORS if s["category"] not in have]
if missing:
    print(f"\n2GIS деректі әлі жоқ {len(missing)} сала (py collect_2gis.py іске қос):")
    for m in missing:
        print("  -", m)
print("\nАймақ × сала бойынша бизнес саны:")
for z, c, n in cur.execute("SELECT zone, category, COUNT(*) FROM businesses GROUP BY zone, category"):
    print(f"  {z} | {c}: {n}")
con.close()
print("\nДайын: kyzylorda.db")
