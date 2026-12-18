#!/usr/bin/env python3
"""
Pembaruan otomatis data ekonomi Maluku Utara untuk website KPw BI Maluku Utara.

Skrip ini mengambil indikator strategis terbaru dari WebAPI BPS (pertumbuhan
ekonomi, inflasi tahunan, inflasi/deflasi bulanan) dan daftar rilis BPS
Provinsi Maluku Utara, lalu memperbarui file data-ekonomi.json yang dibaca
halaman web. Hanya memakai pustaka bawaan Python 3.8+.

Cara pakai:
    BPS_API_KEY=kunci_anda python3 perbarui-ekonomi.py
    python3 perbarui-ekonomi.py --kunci kunci_anda
    python3 perbarui-ekonomi.py --uji contoh-respons.json   (uji tanpa internet)

File hanya ditulis ulang jika ada angka yang berubah. Jika BPS tidak bisa
dihubungi, file lama dibiarkan apa adanya (website tetap menampilkan data lama).
"""
import argparse, datetime, json, os, re, sys, urllib.request, urllib.error

# ------------------------------------------------------------------ pengaturan
DOMAIN_MALUT = "8200"          # kode wilayah BPS Provinsi Maluku Utara
DOMAIN_NASIONAL = "0000"       # untuk pembanding nasional
BASE = os.environ.get("BPS_API_BASE", "https://webapi.bps.go.id/v1")
FILE_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data-ekonomi.json")
MAKS_TRIWULAN = 8              # jumlah batang pertumbuhan yang ditampilkan
MAKS_BULAN = 12                # jumlah titik inflasi tahunan yang ditampilkan
MAKS_BULANAN = 6               # jumlah baris inflasi/deflasi bulanan
WIT = datetime.timezone(datetime.timedelta(hours=9))

# Kata kunci untuk mengenali indikator strategis BPS (huruf kecil).
KUNCI = {
    "pertumbuhan": {"wajib": ["pertumbuhan ekonomi"], "hindari": ["penduduk", "q-to-q", "c-to-c", "kumulatif"]},
    "inflasi_tahunan": {"wajib": ["inflasi"], "hindari": ["m-to-m", "bulanan", "y-to-d", "kalender", "inti"]},
    "inflasi_bulanan": {"wajib": ["inflasi"], "salah_satu": ["m-to-m", "bulanan", "mtm"], "hindari": ["inti"]},
}

BULAN = ["januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus",
         "september", "oktober", "november", "desember"]
BULAN_EN = ["january", "february", "march", "april", "may", "june", "july", "august",
            "september", "october", "november", "december"]
SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
ROMAWI = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
NAMA_TW = {1: "I", 2: "II", 3: "III", 4: "IV"}


# ------------------------------------------------------------------ utilitas
def ambil_json(url, uji=None, kunci_uji=None):
    if uji is not None:
        return uji.get(kunci_uji)
    req = urllib.request.Request(url, headers={"User-Agent": "kpwbi-malut-website/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def daftar(resp):
    """Respons list BPS: {"status":"OK","data":[{meta},[item,...]]}."""
    if not resp or resp.get("status") != "OK":
        raise RuntimeError("Respons BPS tidak OK: %s" % (resp or {}).get("message", resp))
    data = resp.get("data")
    if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
        return data[1]
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    return []


def teks(item):
    return " ".join(str(item.get(k, "")) for k in ("title", "name", "judul")).lower()


def cari(items, aturan):
    cocok = []
    for it in items:
        t = teks(it)
        if not all(w in t for w in aturan.get("wajib", [])):
            continue
        if any(w in t for w in aturan.get("hindari", [])):
            continue
        if aturan.get("salah_satu") and not any(w in t for w in aturan["salah_satu"]):
            continue
        cocok.append(it)
    # utamakan yang menyebut y-on-y / tahunan untuk inflasi tahunan
    cocok.sort(key=lambda it: 0 if re.search(r"y-on-y|yoy|tahunan", teks(it)) else 1)
    return cocok[0] if cocok else None


def angka(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("%", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    return float(s)


def periode(p):
    """Ubah teks periode BPS menjadi (label, kunci_urut, jenis)."""
    s = str(p or "").lower()
    th = re.search(r"(20\d\d)", s)
    if not th:
        return None
    th = int(th.group(1))
    for i, nama in enumerate(BULAN):
        if nama in s or BULAN_EN[i] in s:
            return ("%s %d" % (SINGKAT[i], th), th * 100 + i + 1, "bulan")
    for i, ab in enumerate(SINGKAT):
        pilihan = {ab.lower(), BULAN_EN[i][:3]}
        if any(re.search(r"\b%s\b" % x, s) for x in pilihan):
            return ("%s %d" % (SINGKAT[i], th), th * 100 + i + 1, "bulan")
    m = re.search(r"(?:triwulan|tw|quarter|q)[\s\-\.]*([ivx]+|[1-4])\b", s)
    if m:
        g = m.group(1)
        q = ROMAWI.get(g) if g in ROMAWI else int(g) if g.isdigit() else None
        if q:
            return ("Tw %s %d" % (NAMA_TW[q], th), th * 10 + q, "triwulan")
    return ("%d" % th, th * 100, "tahun")


def kunci_label(label):
    """Kunci urut dari label yang sudah tersimpan, mis. 'Nov 2026' atau 'Tw III 2026'."""
    r = periode(label.replace("Tw ", "triwulan "))
    return r[1] if r else 0


def fmt(v, desimal=2):
    return ("%." + str(desimal) + "f") % v


def koma(v, desimal=2):
    return fmt(v, desimal).replace(".", ",")


def tanggal_id(d):
    return "%d %s %d" % (d.day, BULAN[d.month - 1].capitalize(), d.year)


def masukkan(seri, label, nilai, maks, kunci="periode"):
    """Tambah atau perbarui satu titik dalam deret, urut menurut waktu."""
    seri = [dict(x) for x in (seri or [])]
    ada = [x for x in seri if x.get(kunci) == label]
    if ada:
        ada[0]["nilai"] = nilai
    else:
        seri.append({kunci: label, "nilai": nilai})
    seri.sort(key=lambda x: kunci_label(x.get(kunci, "")))
    return seri[-maks:]


def set_sorotan(E, kata, nilai, per, ket=None):
    for s in E.get("sorotan", []):
        if kata in s.get("label", "").lower():
            s["nilai"], s["periode"] = nilai, per
            if ket:
                s["ket"] = ket
            return
    E.setdefault("sorotan", []).append({"label": kata.capitalize(), "nilai": nilai, "periode": per, "ket": ket or ""})


# ------------------------------------------------------------------ inti
def perbarui(E, kunci_api, uji=None):
    url_ind = lambda dom: "%s/api/list/model/indicators/lang/ind/domain/%s/perpage/100/key/%s/" % (BASE, dom, kunci_api)
    malut = daftar(ambil_json(url_ind(DOMAIN_MALUT), uji, "indicators_8200"))
    try:
        nas = daftar(ambil_json(url_ind(DOMAIN_NASIONAL), uji, "indicators_0000"))
    except Exception as e:  # pembanding nasional tidak wajib
        print("  (pembanding nasional dilewati: %s)" % e)
        nas = []
    catatan = []

    g = cari(malut, KUNCI["pertumbuhan"])
    if g:
        per = periode(g.get("period"))
        v = angka(g.get("value"))
        if per:
            lbl = per[0] if per[2] == "triwulan" else per[0]
            E["pertumbuhan"] = masukkan(E.get("pertumbuhan"), lbl, round(v, 2), MAKS_TRIWULAN)
            gn = cari(nas, KUNCI["pertumbuhan"])
            ket = "Sumber: BPS Provinsi Maluku Utara"
            if gn and periode(gn.get("period")) and periode(gn.get("period"))[0] == per[0]:
                ket = "Nasional %s%%" % koma(angka(gn.get("value")))
            set_sorotan(E, "pertumbuhan", koma(v) + "%", lbl + " (yoy)", ket)
            catatan.append("pertumbuhan %s = %s%%" % (lbl, koma(v)))
    else:
        catatan.append("indikator pertumbuhan tidak ditemukan")

    im = cari(malut, KUNCI["inflasi_bulanan"])
    it = cari(malut, KUNCI["inflasi_tahunan"])
    if it:
        per = periode(it.get("period"))
        v = angka(it.get("value"))
        if per:
            E["inflasi"] = masukkan(E.get("inflasi"), per[0], round(v, 2), MAKS_BULAN)
            ket = "Sumber: BPS Provinsi Maluku Utara"
            if im and periode(im.get("period")) and periode(im.get("period"))[0] == per[0]:
                vm = angka(im.get("value"))
                ket = ("Bulanan: deflasi %s%% (mtm)" if vm < 0 else "Bulanan: inflasi %s%% (mtm)") % koma(abs(vm))
            set_sorotan(E, "inflasi", koma(v) + "%", per[0] + " (yoy)", ket)
            catatan.append("inflasi tahunan %s = %s%%" % (per[0], koma(v)))
    else:
        catatan.append("indikator inflasi tahunan tidak ditemukan")

    if im:
        per = periode(im.get("period"))
        v = angka(im.get("value"))
        if per:
            ket = ("Deflasi — harga rata-rata turun dari bulan sebelumnya" if v < 0
                   else "Harga stabil" if v == 0 else "Inflasi — harga rata-rata naik dari bulan sebelumnya")
            seri = masukkan(E.get("bulanan"), per[0], round(v, 2), MAKS_BULANAN)
            for x in seri:
                if x["periode"] == per[0] and not x.get("ket"):
                    x["ket"] = ket
            E["bulanan"] = seri
            catatan.append("inflasi bulanan %s = %s%%" % (per[0], koma(v)))

    # Rilis BPS Maluku Utara terbaru
    try:
        url_brs = "%s/api/list/model/pressrelease/lang/ind/domain/%s/page/1/key/%s/" % (BASE, DOMAIN_MALUT, kunci_api)
        brs = daftar(ambil_json(url_brs, uji, "pressrelease_8200"))
        brs.sort(key=lambda b: str(b.get("rl_date", "")), reverse=True)
        out = []
        for b in brs[:4]:
            tgl = str(b.get("rl_date", ""))[:10]
            try:
                d = datetime.date.fromisoformat(tgl)
                tgl = tanggal_id(d)
            except ValueError:
                pass
            out.append({"judul": str(b.get("title", "")).strip(), "tanggal": tgl,
                        "link": b.get("pdf") or "https://malut.bps.go.id/id/pressrelease"})
        if out:
            E["rilisTerbaru"] = out
    except Exception as e:
        catatan.append("rilis BPS dilewati (%s)" % e)
    return catatan


def main():
    ap = argparse.ArgumentParser(description="Perbarui data-ekonomi.json dari WebAPI BPS")
    ap.add_argument("--kunci", default=os.environ.get("BPS_API_KEY", ""), help="API key WebAPI BPS")
    ap.add_argument("--file", default=FILE_DATA)
    ap.add_argument("--uji", help="file JSON berisi respons contoh (tanpa internet)")
    a = ap.parse_args()

    uji = None
    if a.uji:
        with open(a.uji, encoding="utf-8") as f:
            uji = json.load(f)
    elif not a.kunci:
        sys.exit("API key belum diisi. Daftar gratis di https://webapi.bps.go.id/developer/ "
                 "lalu jalankan: BPS_API_KEY=kunci python3 perbarui-ekonomi.py")

    with open(a.file, encoding="utf-8") as f:
        doc = json.load(f)
    E = doc.get("ekonomi", doc)
    lama = json.dumps(E, sort_keys=True, ensure_ascii=False)

    try:
        catatan = perbarui(E, a.kunci, uji)
    except (urllib.error.URLError, RuntimeError, ValueError, KeyError) as e:
        sys.exit("Gagal mengambil data BPS, file tidak diubah: %s" % e)
    for c in catatan:
        print("  -", c)

    baru = json.dumps(E, sort_keys=True, ensure_ascii=False)
    if baru == lama:
        print("Tidak ada data baru. File tidak diubah.")
        return
    sekarang = datetime.datetime.now(WIT)
    E["pembaruan"] = tanggal_id(sekarang.date())
    doc["ekonomi"] = E
    doc["_meta"] = {"diperbarui": sekarang.isoformat(timespec="minutes"), "oleh": "perbarui-ekonomi.py",
                    "sumber": "WebAPI BPS (webapi.bps.go.id)"}
    tmp = a.file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, a.file)
    print("data-ekonomi.json diperbarui (%s)." % E["pembaruan"])


if __name__ == "__main__":
    main()
