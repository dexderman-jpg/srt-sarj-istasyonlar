#!/usr/bin/env python3
"""EPDK'nın açık servisindeki halka açık şarj istasyonları -> istasyonlar.json

Kaynak: https://apigateway.epdk.gov.tr/sarjIstasyonlari (kimlik istemez).
Duyuru ve kullanım kılavuzu: epdk.gov.tr > Web Servisler Listesi > Enerji Dönüşüm Piyasası.
SINIR (kılavuz): parametresiz sorgu saatte 1, parametreli sorgu dakikada 1. Ağlar lisans numarasıyla, iki dakika arayla
tek tek sorulur. Sınırı aşmaya çalışma; servis yanıt vermezse eldeki liste kalır.

    python3 guncelle.py                         # bütün ağları sorar (yaklaşık 75 dakika), dosyaları yazar
    python3 guncelle.py --yalniz 11828/00127    # yalnız bu lisansları sorar, ötekilerin eldeki kaydı kalır

Kötü yanıt iyi listeyi bozamaz:
- Yanıt vermeyen ağın eldeki istasyonları kalır.
- İstasyon sayısı birden çok azalan ağın eldeki kaydı kalır; azalma üç gece sürerse yeni sayı kabul edilir.
- Toplam sayı eldekinin yüzde 90'ının altına inerse hiçbir dosya yazılmaz.
durum.json: ağ başına istasyon sayısı, son başarılı gün ve üst üste kaç gece az geldiği.
"""
import collections, datetime, json, math, os, re, sys, time, unicodedata, urllib.error, urllib.request

URL = "https://apigateway.epdk.gov.tr/sarjIstasyonlari/"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "istasyonlar.json")
STATE = os.path.join(HERE, "durum.json")
GAP = 125  # saniye
MIN_TOTAL = 3_000
KEEP_TOTAL = 0.9
LOW_NIGHTS = 3
LICENSES = """11828/00127 Shell Recharge
11009-4/00008 ZES
11009-3/00007 Trugo
12048-2/00139 Voltrun
11032-4/00014 Eşarj
11032-2/00012 WAT
11577-4/00089 Zeplin
11615-2/00097 Otopriz
11032-3/00013 Astor
14712/00225 Astor
11124-1/00026 Beefull
10985-2/00001 En Yakıt
11068-2/00018 Petrol Ofisi e-POwer
11009-5/00006 Otojet
11699-1/00117 Tesla Supercharger
11124-5/00030 Aksa
12126-1/00145 D-Charge
12298-2/00168 Ovolt
10985-5/00003 OnCharge
11554-3/00084 Otowatt
11099-5/00023 Powerşarj
15023/00229 Powerşarj
11373-2/00057 Tunçmatik
11059-1/00015 Neva Şarj
12512-2/00189 Hızzlan
11554-4/00085 Solarşarj
11554-2/00083 efish
11392-6/00063 RST
11392-2/00059 B-Charge
11420-2/00067 Lumicle
11181-1/00035 FastGo
12126-2/00144 CheckPoint
11808-1/00125 ECON
11430/00068 MyCharge
11099-4/00022 Turuncu"""
NAMES = dict(line.split(" ", 1) for line in LICENSES.splitlines())
NETWORKS = {"zes": "ZES", "trugo": "Trugo", "togg": "Trugo", "esarj": "Eşarj", "voltrun": "Voltrun", "sharz": "Sharz.net", "sharznet": "Sharz.net",
            "astor": "Astor", "astorsarj": "Astor", "wat": "WAT", "watmobilite": "WAT", "tesla": "Tesla Supercharger", "enyakit": "En Yakıt",
            "otojet": "Otojet", "otopriz": "Otopriz", "beefull": "Beefull", "nevasarj": "Neva Şarj", "tuncmatik": "Tunçmatik", "lumicle": "Lumicle",
            "zeplin": "Zeplin", "zeplincarrental": "Zeplin", "zeplinenerji": "Zeplin", "powersarj": "Powerşarj", "dcharge": "D-Charge", "ovolt": "Ovolt",
            "hizzlan": "Hızzlan", "solarsarj": "Solarşarj", "oncharge": "OnCharge", "aksasarj": "Aksa", "checkpoint": "CheckPoint", "otowatt": "Otowatt",
            "shellrecharge": "Shell Recharge"}
PLUGS = [("CCS", "CCS"), ("CHADEMO", "CHAdeMO"), ("TYPE2", "Type2"), ("TYPE_2", "Type2"), ("TIP2", "Type2"), ("TİP2", "Type2")]


def key(s):
    s = unicodedata.normalize("NFD", (s or "").replace("ı", "i").replace("İ", "i"))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if not unicodedata.combining(c)).lower())


def lower(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


KEEP = {"AVM", "AC", "DC", "OSB", "BP", "TP", "PO", "TCDD", "ODTÜ", "İTÜ", "YHT", "İBB", "ABB", "OGS", "HGS", "TEM", "KKTC", "II", "III", "IV", "VIP", "SPA", "ZES", "WAT", "MG", "BMW", "TOGG"}


def title(s):
    """BÜYÜK HARFLE yazılmış adları okunur yapar; karışık yazılmışa dokunmaz."""
    s = " ".join((s or "").split()).strip(" -_/.,")
    letters = [c for c in s if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters) < 0.7 * len(letters):
        return s

    def word(m):
        w = m.group(0)
        if w.upper() in KEEP:
            return w
        first = "İ" if w[0] in "iİ" else w[0].upper()
        return first + lower(w[1:])
    return re.sub(r"[^\W\d_]+", word, s)


def number(v):
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def field(d, *names):
    for n in names:
        if d.get(n) not in (None, ""):
            return d[n]
    return ""


def sockets(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    out = {}
    for s in raw or []:
        text = f"{field(s, 'soketTuru', 'tur')} {field(s, 'soketTipi', 'tip')}".upper()
        kind = next((name for word, name in PLUGS if word in text), None)
        if not kind:
            continue
        kw = number(field(s, "soketGucu", "guc")) or 0
        kw = kw / 1000 if kw > 2000 else kw
        n, best = out.get(kind, (0, 0))
        out[kind] = (n + 1, max(best, kw if 2 <= kw <= 1000 else 0))
    return [(k, *out[k]) for k in ("CCS", "CHAdeMO", "Type2") if k in out]


def address(s):
    s = re.sub(r"No:\s*No\s*[:.]?\s*", "No:", title(s), flags=re.I)
    return re.sub(r"\b(\w+)( \1\b)+", r"\1", s)


def convert(d, brands, skipped):
    if "HALKA" not in str(d.get("hizmetSekli") or "HALKA").upper():
        skipped["halka kapalı"] += 1
        return None
    lat, lon = number(d.get("enlem")), number(d.get("boylam"))
    if lat and lon and not 35.5 <= lat <= 42.3 and 35.5 <= lon <= 42.3 and 25.5 <= lat <= 45:
        lat, lon = lon, lat  # enlem ile boylam yer değiştirmiş
    if not lat or not lon or not (35.5 <= lat <= 42.3 and 25.5 <= lon <= 45):
        skipped["konumsuz"] += 1
        return None
    raw = " ".join((d.get("marka") or "").split())
    brand = NAMES.get((d.get("sarjAgiIsletmecisiLisansNo") or "").replace("ŞH/", "").strip()) or NETWORKS.get(key(raw)) or title(raw) or title(d.get("sarjAgiIsletmecisiUnvan"))
    name = title(d.get("sarjIstasyonuAdi"))
    for own, prefix in (("Shell Recharge", r"shell( recharge)?"), ("Petrol Ofisi e-POwer", r"(petrol ofisi|po)( e-?power)?")):
        if brand == own:
            name = re.sub(rf"^{prefix}[\s\-–]+", "", name, flags=re.I)
    if not name:
        name = brand
    elif key(brand) not in key(name):
        name = f"{brand} - {name}"
    no = re.sub(r"\D", "", str(d.get("sarjIstasyonuNo") or ""))
    if not no:
        skipped["numarasız"] += 1
        return None
    plugs = ";".join(f"{k}:{n}:{kw:g}" for k, n, kw in sockets(d.get("soketler")))
    if brand not in brands:
        brands[brand] = len(brands)
    return [int(no), name, brands[brand], round(lat, 5), round(lon, 5), plugs, address(d.get("adres"))]


def misplaced(rows):
    """Kaynakta konumu yanlış yazılmış istasyonlar ("Kartal Şehir Hastanesi" Ankara'da görünüyor); sürücü oraya yollanmasın.
    Ölçü 27 Aralık 2026 listesinden: doğru kayıtlarda ildeki beşinci en yakın istasyon en çok 103 km, yanlışlarda en az 150 km uzakta."""
    def places(r):
        district, city = (r[6].rsplit("/", 1) + [""])[:2]
        return key(city), key((district.split() or [""])[-1])

    def km(a, b):
        return math.hypot(a[3] - b[3], (a[4] - b[4]) * 0.777) * 111.2

    where = [places(r) for r in rows]
    cities = collections.defaultdict(list)
    for i, (city, _) in enumerate(where):
        cities[city].append(i)
    wrong = set()
    for i, (city, district) in enumerate(where):
        others = sorted((km(rows[i], rows[j]), where[j][1] == district) for j in cities[city] if j != i)
        same = [d for d, near in others if near]
        if len(others) >= 5 and others[4][0] > 120:
            wrong.add(i)
        elif len(same) >= 3 and same[0] > 60:
            # İlçe yanlış yazılmış olabilir (Akhisar'daki istasyona "Alaşehir"); çevresi aynı ildeyse konum doğrudur.
            around = sorted((km(rows[i], rows[j]), where[j][0] == city) for j in range(len(rows)) if j != i)[:5]
            if not any(near for _, near in around):
                wrong.add(i)
    return wrong


def ask(no):
    """Bir ağın bütün istasyonları. Boş liste de yanıttır; None: servis yanıt vermedi."""
    for attempt in range(3):
        if attempt:
            time.sleep(GAP)
        try:
            req = urllib.request.Request(URL, data=json.dumps({"lisansNo": "ŞH/" + no}).encode(), method="GET",
                                         headers={"Content-Type": "application/json", "User-Agent": "istasyon-listesi/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                answer = json.load(r)
            if answer.get("statusCode") != 200:
                raise ValueError(answer.get("message"))
            return answer.get("data") or []
        except (OSError, ValueError, AttributeError) as e:
            print(f"{no}: {e}", file=sys.stderr, flush=True)
    return None


def load(file, default):
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def merge(old, new, failed, state, day):
    """old, new: {ağ: {no: satır}}; satırda ağ sırası yerine ağ adı durur. failed: yanıt vermeyen ağlar. Dönüş: birleşik liste ve durum."""
    out, status = {}, {}
    for brand in sorted(set(old) | set(new)):
        before, now = old.get(brand, {}), new.get(brand, {})
        s = dict(state.get(brand) or {"son": "", "az": 0})
        if brand in failed:
            # Aynı adla iki lisans olabilir; gelen kayıtlar yenilenir, gelmeyenler kalır.
            now = {**before, **now}
        elif len(now) < 0.7 * len(before) and len(before) - len(now) >= 5 and s["az"] + 1 < LOW_NIGHTS:
            print(f"::warning::{brand}: {len(before)} istasyondan {len(now)} kaldı, eldeki kayıt korundu ({s['az'] + 1}. gece)")
            now, s["az"] = before, s["az"] + 1
        else:
            s = {"son": day, "az": 0}
        if now:
            out[brand] = now
        if now or s["az"]:
            status[brand] = {"istasyon": len(now), **s}
    return out, status


def read_list(root):
    out = collections.defaultdict(dict)
    for r in root.get("rows", []):
        brand = root["brands"][r[2]]
        out[brand][r[0]] = r[:2] + [brand] + r[3:]
    return dict(out)


def write_list(networks, day):
    brands = sorted(networks)
    rows = sorted(([*r[:2], brands.index(r[2]), *r[3:]] for n in networks.values() for r in n.values()), key=lambda r: r[0])
    # Her satır ayrı: günlük fark küçük kalır ve okunur.
    def dump(v):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    text = f'{{"date":{dump(day)},"brands":{dump(brands)},"rows":[\n' + ",\n".join(map(dump, rows)) + "\n]}\n"
    json.loads(text)
    with open(OUT + ".yeni", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(OUT + ".yeni", OUT)


def main():
    numbers = list(NAMES)
    if "--yalniz" in sys.argv:
        numbers = sys.argv[sys.argv.index("--yalniz") + 1:]
    day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).date().isoformat()
    data, failed = [], {NAMES[n] for n in NAMES if n not in numbers}
    errors = []
    for i, no in enumerate(numbers):
        if i:
            time.sleep(GAP)
        answer = ask(no)
        print(f"{i + 1}/{len(numbers)} {NAMES[no]} ({no}): {'yanıt yok' if answer is None else len(answer)}", flush=True)
        if answer is None:
            failed.add(NAMES[no])
            errors.append(no)
            if len(errors) >= 5 and len(errors) == i + 1:
                sys.exit("::error::EPDK ilk beş sorguya da yanıt vermedi, dosyalar değiştirilmedi.")
        else:
            data += answer
    if len(errors) > len(numbers) / 2:
        sys.exit("::error::Lisansların yarısından çoğu yanıt vermedi, dosyalar değiştirilmedi.")
    brands, skipped = {}, collections.Counter()
    rows = [r for r in (convert(d, brands, skipped) for d in data) if r]
    new = read_list({"brands": list(brands), "rows": rows})
    before_file = load(OUT, {})
    old = read_list(before_file)
    # Konum denetimi çevredeki istasyonlara bakar; yanıt vermeyen ağların eldeki kayıtları da çevreye katılır.
    fresh = [r for rows in new.values() for r in rows.values()]
    around = [r for b in failed for no, r in old.get(b, {}).items() if no not in new.get(b, {})]
    wrong = [fresh[i] for i in sorted(misplaced(fresh + around)) if i < len(fresh)]
    for r in wrong:
        print("konumu adresiyle uyuşmuyor, alınmadı:", r[1], "|", r[6], r[3:5])
        del new[r[2]][r[0]]
    skipped["konumu yanlış"] = len(wrong)
    networks, status = merge(old, new, failed, load(STATE, {}), day)
    before, total = sum(map(len, old.values())), sum(map(len, networks.values()))
    print(f"{len(data)} kayıt geldi, atlanan: {dict(skipped)}. Liste: {before} -> {total} istasyon, {len(networks)} ağ, yanıt vermeyen lisans: {len(errors)}")
    if total < max(MIN_TOTAL, KEEP_TOTAL * before):
        sys.exit("::error::Liste beklenenden çok küçük, dosyalar değiştirilmedi.")
    # Birkaç ağ sorulduysa listenin günü değişmez; o gün bütün liste içindir.
    write_list(networks, before_file.get("date", day) if len(numbers) < len(NAMES) else day)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=1)
        f.write("\n")
    for b, s in sorted(status.items(), key=lambda x: -x[1]["istasyon"]):
        print(f"{b:24} {s['istasyon']:6} son {s['son'] or '-'} az {s['az']}")


if __name__ == "__main__":
    main()
