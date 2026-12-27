"""Original deterministic school exercises; no downloaded text or third-party examples."""
import collections
import hashlib
import json
from pathlib import Path
import sys

root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=False)
files={k:(root/(k+".tsv")).open("x",encoding="utf-8") for k in ("train","validation","test")}
counts=collections.Counter()
topics=collections.Counter()
seen=set()
def add(group,topic,q,a):
    assert q and a and not any(c in q+a for c in "\t\r\n")
    if q in seen:
        raise ValueError("Duplicate question")
    seen.add(q)
    n=int(hashlib.sha256(group.encode()).hexdigest()[:16],16)%100
    split="train" if n<96 else "validation" if n<98 else "test"
    files[split].write(q+"\t"+a+"\n")
    counts[split]+=1;topics[topic]+=1

for a in range(1,81):
    for b in range(1,81):
        # Keep commutative variants in the same split.
        group=f"arith:{min(a,b)}:{max(a,b)}"
        add(group,"arithmetic",f"Сколько будет {a} + {b}?",f"{a+b}.")
        add(group,"arithmetic",f"Вычисли {a*b} : {b}.",f"{a}.")
        if a>=b:
            add(group,"arithmetic",f"Вычти {b} из {a}.",f"{a-b}.")
for v in range(1,41):
    for t in range(1,41):
        group=f"physics:{v}:{t}"
        add(group,"physics",f"Тело движется равномерно со скоростью {v} м/с в течение {t} с. Чему равен путь?",f"{v*t} м. Путь равен произведению скорости на время.")
        add(f"geometry:{min(v,t)}:{max(v,t)}","geometry",f"Прямоугольник имеет стороны {v} см и {t} см. Чему равна площадь?",f"{v*t} см².")
for m in range(1,31):
    for acceleration in range(1,31):
        add(f"force:{m}:{acceleration}","physics",f"На тело массой {m} кг действует сила, сообщающая ускорение {acceleration} м/с². Найди силу.",f"{m*acceleration} Н по формуле F = ma.")
nouns=[("кот","кота"),("дом","дома"),("стол","стола"),("лес","леса"),("сад","сада"),("мяч","мяча"),("книга","книги"),("лампа","лампы"),("река","реки"),("окно","окна"),("море","моря"),("село","села"),("яблоко","яблока"),("поле","поля"),("ручей","ручья"),("ученик","ученика"),("карандаш","карандаша"),("тетрадь","тетради"),("дверь","двери"),("ночь","ночи")]
for nominative,genitive in nouns:
    add(f"noun:{nominative}","russian",f"Какова форма родительного падежа единственного числа слова «{nominative}»?",genitive+".")
    add(f"noun:{nominative}","russian",f"Вставь слово «{nominative}» в нужной форме: нет ...",genitive+".")
for person in ["Маша","Петя","Оля","Иван","Анна","Саша","Лена","Коля","Вера","Дима"]:
    verb="положила" if person in {"Маша","Оля","Анна","Лена","Вера"} else "положил"
    for item in ["карандаш","мяч","букет","фонарь","альбом"]:
        for color in ["красный","синий","зелёный","жёлтый","белый"]:
            group=f"reading:{person}:{item}:{color}"
            add(group,"reading",f"{person} {verb} {color} {item} на стол. Какого цвета {item}?",color+".")
            add(group,"reading",f"{person} {verb} {color} {item} на стол. Куда положили {item}?","На стол.")
for f in files.values(): f.close()
assert all(counts[k]>0 for k in files)
hashes={}
for p in root.glob("*.tsv"):
    with p.open("rb") as f: hashes[p.name]=hashlib.file_digest(f,"sha256").hexdigest()
(root/"manifest.json").write_text(json.dumps({"origin":"JARVIS original programmatic school exercises","training_approved":True,"counts":dict(counts),"topics":dict(topics),"sha256":hashes,"limitations":"Synthetic templates, not human-authored textbooks; narrow grammar and reading coverage."},ensure_ascii=False,indent=2))
print("SCHOOL_COUNTS",json.dumps(dict(counts)),"TOPICS",json.dumps(dict(topics)))
