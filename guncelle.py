#!/usr/bin/env python3
"""EPDK'nın açık servisindeki bütün halka açık şarj istasyonları -> istasyonlar.json

Kaynak: https://apigateway.epdk.gov.tr/sarjIstasyonlari (kimlik istemez).
Duyuru ve kullanım kılavuzu: epdk.gov.tr > Web Servisler Listesi > Enerji Dönüşüm Piyasası.
SINIR (kılavuz): parametresiz sorgu saatte 1, parametreli sorgu dakikada 1. "hizmetSekli: HALKA_ACIK" tek sorguda bütün
ağların halka açık istasyonlarını verir. 31 Aralık 2026'da bu sorgunun ardından birkaç dakika arayla yapılanlar 429 aldı;
bu yüzden yanıt gelmezse bir saatten uzun arayla en çok iki kez daha sorulur. Sınırı aşmaya çalışma; servis yanıt vermezse
eldeki liste kalır.

    python3 guncelle.py                    # EPDK'ya sorar, dosyaları yazar
    python3 guncelle.py --dosya yanit.json # kaydedilmiş bir yanıttan yazar

Yeni bir ağ EPDK listesine girince kendiliğinden eklenir; okunur adı için NAMES'e satır eklenebilir.

Kötü yanıt iyi listeyi bozamaz:
- İstasyon sayısı birden çok azalan ağın eldeki kaydı kalır; azalma üç gece sürerse yeni sayı kabul edilir.
- Toplam sayı eldekinin yüzde 90'ının altına inerse hiçbir dosya yazılmaz.
durum.json: ağ başına istasyon sayısı, son başarılı gün ve üst üste kaç gece az geldiği.
"""
import collections, datetime, json, math, os, re, sys, time, unicodedata, urllib.error, urllib.request

URL = "https://apigateway.epdk.gov.tr/sarjIstasyonlari/"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "istasyonlar.json")
STATE = os.path.join(HERE, "durum.json")
TRIES = 3
GAP = 3_700  # saniye
MIN_TOTAL = 3_000
KEEP_TOTAL = 0.9
LOW_NIGHTS = 3
# Lisans numarası -> sürücünün tanıdığı ad. Shell gibi bazı ağların marka alanı boş ya da uzun tescil metnidir.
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
11099-4/00022 Turuncu
11504-1/00074 5 Şarj
11780-1/00124 K-Şarj
11590-2/00091 AOS Technology
12007-2/00136 MKS Şarj
11590-6/00095 Toger
11009-1/00009 CV Charging Vehicles
12273-1/00160 Asplus
11577-3/00088 Miggo
11541-4/00081 Voltgo
12273-2/00161 Varr
11059-2/00016 Green Science
13622-1/00212 Solinved
11333-1/00053 Pirim
11541-2/00079 İ-Şarj
12007-3/00134 ŞarjMatik
11032-1/00011 Şarjon
11615-1/00096 Adze
12244-1/00155 Acropol
11206-2/00039 ŞarjStop
13092-3/00204 Sepaş
12613/00194 Biogreen
11615-3/00098 onLife
11630-1/00102 Önizşarj
11699-3/00119 TÜVTÜRK
11124-4/00029 Tora
13192-1/00207 Wattarya
11301-4/00051 Getacharge
11206-1/00037 Voltup
12434-1/00184 Evroad
12023/00137 Fixcharge
11301-2/00049 Epsis
12048-1/00140 Gotedygo
13514/00211 Eka Enerji
11239-1/00040 Gioev
11504-2/00075 Volti
11686-1/00114 Ekos
11365/00055 360 Enerji
12326-4/00172 Şarjtak
12298-3/00169 Plug&Drive
13001/00200 Autovolt
11938/00131 Electrise
11392-1/00058 Aarcona
11672-3/00113 Solargize
11116-2/00025 Elaris
11301-3/00050 Monokon
13092-1/00203 QuikŞarj
14868/00226 Greenwatt
11099-2/00020 Greenwatt
11541-3/00080 Tripy
11124-2/00027 Q Charge
12723-1/00197 CTG Elektrik
11615-5/00101 GSM Charge
11448-1/00069 Ecobox
11893/00130 Gel Dol
11672-1/00111 Türkşarj
11504-4/00077 E4 Şarj
12342-5/00180 Sky World Solar
12220-1/00152 KES
14183-2/00220 CNS Şarj
11277-3/00046 ERC Sistem
10985-4/00004 Enertürk
11653-1/00106 Doğuş Dijital Enerji
11124-3/00028 Vizyoneks
10985-3/00002 Ecoconnect
12825-1/00198 Akmcharge
11255/00043 Multi Force
11133-1/00031 Mithra Pod
12326-2/00171 Royal
11448-3/00071 Şarjplus
12464-1/00186 Evbee
12326-1/00174 MyPower
12580-1/00193 Mehmetçik Enerji
13923/00215 PowerPay
11672-2/00112 Power Elektronik
12126-3/00143 Greendrive
11719-3/00122 Minus Energy
11474-2/00073 Bölgem Mobilite
11653-4/00109 Oğultürk
14221/00222 Teknus
11133-2/00032 Pleco
11206-3/00038 EVC Charge
13067-1/00201 Tamşarj
11653-2/00107 Energy Enerjik
14672/00224 Interenergy
11615-6/00100 Magic Line
11630-4/00105 Vale
12204-1/00150 U-Şarj
12244-2/00156 Pluginn
12342-4/00179 Orbit Enerji
13263/00209 Çelikler Enerji
14040-2/00218 Şarjlan
11333-2/00054 ENH Şarj
11474-1/00072 Bladeco
11577-2/00087 Karbon Nötr Konya
12342-2/00182 Avrupa Şarj
11163-2/00034 Verdepunto
13325-1/00210 Gerilim Enerji
13954/00216 Autoll
11577-1/00086 Arsima
11099-1/00019 Swapp
11181-2/00036 Carbonage
11686-2/00115 MEIS Charge
12533/00191 Şarjen
12565-1/00192 Şarjstart
12273-3/00163 GezCar
12185-2/00146 Ekoşarj
13138-1/00205 Qopuz Energy
14040-1/00217 Windmark
13138-2/00206 Şarjed
11504-3/00076 Promaster
11392-4/00061 G-Charge
11719-2/00121 Incharge
12273-4/00162 Wattreise
11630-3/00104 Köfteci Yusuf
12034/00138 Obişarj
12229-1/00154 Myzco
12273-5/00164 Mercury
11653-5/00110 Rönesans Charger
12298-4/00170 Telligrup
12326-3/00173 Sunlight
11277-2/00045 Pilstop
11277-1/00044 Vilampo
12342-3/00183 Acrobat
12194-1/00148 3A
11116-1/00024 EVSolt
12639-1/00195 Spectrum
11392-3/00060 FZY Energy
12496-1/00188 Aktif Şarj
11808-2/00126 E-Mod
11864/00128 Cavalier
12675-1/00196 KRN Enerji
14955/00228 Orkoşarj
11590-4/00093 Fortis Enerji
12342-6/00181 Ekojet
12298-1/00165 B-Force
13092-2/00202 Şarjpark
13622-2/00213 Odeon Şarj
14939-1/00227 Euroline"""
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
    for own, prefix in (("Shell Recharge", r"shell( recharge)?"), ("Petrol Ofisi e-POwer", r"(petrol ofisi|po)( e-?power)?"),
                        ("MyPower", r"\(?my ?power\)?")):
        if brand == own:
            name = re.sub(rf"^{prefix}([\s\-–]+|$)", "", name, flags=re.I)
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


def ask():
    """Bütün halka açık istasyonlar; None: servis yanıt vermedi."""
    for attempt in range(TRIES):
        if attempt:
            time.sleep(GAP)
        try:
            req = urllib.request.Request(URL, data=json.dumps({"hizmetSekli": "HALKA_ACIK"}).encode(), method="GET",
                                         headers={"Content-Type": "application/json", "User-Agent": "istasyon-listesi/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                answer = json.load(r)
            if answer.get("statusCode") != 200 or not answer.get("data"):
                raise ValueError(answer.get("message") or "boş yanıt")
            return answer["data"]
        except (OSError, ValueError, AttributeError) as e:
            print(f"{attempt + 1}. deneme: {e}", file=sys.stderr, flush=True)
    return None


def load(file, default):
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def merge(old, new, state, day):
    """old, new: {ağ: {no: satır}}; satırda ağ sırası yerine ağ adı durur. Dönüş: birleşik liste ve durum."""
    out, status = {}, {}
    for brand in sorted(set(old) | set(new)):
        before, now = old.get(brand, {}), new.get(brand, {})
        s = dict(state.get(brand) or {"son": "", "az": 0})
        if len(now) < 0.7 * len(before) and len(before) - len(now) >= 5 and s["az"] + 1 < LOW_NIGHTS:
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
    day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).date().isoformat()
    if "--dosya" in sys.argv:
        data = load(sys.argv[sys.argv.index("--dosya") + 1], {}).get("data") or []
    else:
        data = ask()
    if not data:
        sys.exit("::error::EPDK yanıt vermedi, dosyalar değiştirilmedi.")
    brands, skipped = {}, collections.Counter()
    rows = [r for r in (convert(d, brands, skipped) for d in data) if r]
    new = read_list({"brands": list(brands), "rows": rows})
    old = read_list(load(OUT, {}))
    fresh = [r for rows in new.values() for r in rows.values()]
    wrong = [fresh[i] for i in sorted(misplaced(fresh))]
    for r in wrong:
        print("konumu adresiyle uyuşmuyor, alınmadı:", r[1], "|", r[6], r[3:5])
        del new[r[2]][r[0]]
    skipped["konumu yanlış"] = len(wrong)
    networks, status = merge(old, new, load(STATE, {}), day)
    before, total = sum(map(len, old.values())), sum(map(len, networks.values()))
    print(f"{len(data)} kayıt geldi, atlanan: {dict(skipped)}. Liste: {before} -> {total} istasyon, {len(networks)} ağ")
    if total < max(MIN_TOTAL, KEEP_TOTAL * before):
        sys.exit("::error::Liste beklenenden çok küçük, dosyalar değiştirilmedi.")
    write_list(networks, day)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=1)
        f.write("\n")
    for b, s in sorted(status.items(), key=lambda x: -x[1]["istasyon"]):
        print(f"{b:24} {s['istasyon']:6} son {s['son'] or '-'} az {s['az']}")


if __name__ == "__main__":
    main()
