"""
Файлдардың менікімен бірдей екенін тексереді.
Іске қосу (файлдар тұрған папкада):   py check_files.py
"""
import hashlib
import os

EXPECTED = {
    "app.py": "a0385bdee10493ecf868dd59290618601f2f485447204007aba4224d828dc65f",
    "engine.py": "4dcc0738751509900eae05034fcaa31dd8e017bfc8da3188c3f0afde305b8604",
    "catalog.py": "c04fb38f4d398b6554aae4a3f3dd0b84b980d8815b2687fa38672ea85fb467b9",
    "create_db.py": "4ed661a76a6fea040f9303e3f7cf7c268a1b1007d3565cdccabe288a9473fe1c",
    "collect_2gis.py": "49c9c6bf31cb949b5403deaf8ed83d49e9f6787ebc1ba285e22444d4317bf952",
    "find_places.py": "1500c04e10d49bf48f729a071020330db16391a7c348515c62d42cef9bb04a93",
    "norms.py": "dedda1af56c9dc23c36ef6f931b4c1de8fad65cbcd4ec9ab29e1b8cfa46645f1",
}

# Скриншоттарда көрінген қате жазулар (менің файлымда жоқ)
BAD_WORDS = ["кеңешші", "миндетти", "кепилдик", "Өнимің", "эскеру", "лерсту"]
# Дұрыс жазулар (болуы керек)
GOOD_WORDS = {
    "app.py": ["кеңесші", "міндетті", "кепілдік", "Өнімің"],
    "catalog.py": ["Фотостудия", "Компьютер клубы"],
}

print("Консоль кириллицаны былай көрсетіп тұр:", "Қызылорда, кеңесші, міндетті, өнім")
print()
bad = False
for name, want in EXPECTED.items():
    if not os.path.exists(name):
        print(f"{name}: ТАБЫЛМАДЫ")
        bad = True
        continue
    raw = open(name, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        print(f"{name}: UTF-8 емес (кодтау бұзылған). Файлды қайта жүктеңіз.")
        bad = True
        continue
    same = hashlib.sha256(raw).hexdigest() == want
    found_bad = [w for w in BAD_WORDS if w in text]
    missing_good = [w for w in GOOD_WORDS.get(name, []) if w not in text]
    if same:
        print(f"{name}: дұрыс")
    elif not found_bad and not missing_good:
        print(f"{name}: байттары басқа (мүмкін жол соңы), бірақ мәтін дұрыс көрінеді")
    else:
        bad = True
        print(f"{name}: ӨЗГЕРГЕН")
        if found_bad:
            print("   қате жазулар табылды:", ", ".join(found_bad))
        if missing_good:
            print("   дұрыс жазулар жоқ:", ", ".join(missing_good))
print()
print("Бәрі дұрыс" if not bad else "Өзгерген файлдарды чаттан қайта жүктеп, ескілерінің үстіне сал.")
