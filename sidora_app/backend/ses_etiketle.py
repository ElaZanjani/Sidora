"""Sidora - ses dosyalarını otomatik etiketleme yardımcısı.

Adı bozuk (ör. AUD-20261127-WA0018.m4a) ses dosyalarını dinlemeden sınıflamaya yardım eder.

ADIM 1 (önerileri çıkar):
    python ses_etiketle.py D:\\sidora\\gonullu_ham
  -> klasörde etiket.csv oluşur. Her dosya için: süre, ses seviyesi, Whisper'ın duyduğu ilk sözler,
     önerilen tür (yardim / imdat / normal / belirsiz) ve seviye (yuksek / alcak).
  -> etiket.csv'yi aç (VS Code veya Excel), 'kisi' sütununa kişi kodunu yaz (G04, G05 ...).
     tur / seviye önerisi yanlışsa aynı sütunlarda düzelt. 'kisi' boş bırakılan satır atlanır.

ADIM 2 (kopyala):
    python ses_etiketle.py D:\\sidora\\gonullu_ham --uygula
  -> dosyalar D:\\sidora\\gonullu\\G04\\G04_yardim_yuksek.m4a gibi kopyalanır. Orijinallere dokunulmaz.

Not: kişiyi (kim konuşuyor) ses analiziyle BULAMAZ; onu sen yazarsın. WhatsApp adındaki numara (WA0018)
gönderim sırasıdır: art arda numaralar çoğunlukla aynı kişinin mesajlarıdır, ipucu olarak sütunda gösterilir.
Seviye önerisi sadece bir tahmindir: 'guven' sütunu 'dusuk' ise o dosyayı birkaç saniye dinle.
"""
import argparse
import csv
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path

os.environ["SIDORA_DATA"] = tempfile.mkdtemp(prefix="sidora_etiket_")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import main as sunucu  # noqa: E402

SR = 16000
UZANTILAR = {".wav", ".m4a", ".mp3", ".ogg", ".aac", ".opus", ".3gp"}
SUTUNLAR = ["dosya", "wa_no", "sure_sn", "p90_db", "metin", "tur", "seviye", "guven", "kisi"]
SEVIYE_ESIK_DB = -15.0   # p90 bu değerin üstündeyse 'yuksek' önerilir (tahmin; telefon ve mesafeye göre değişir)
SEVIYE_BELIRSIZ = 4.0    # eşiğe bu kadar yakınsa güven 'dusuk'


def ad_sadelestir(ad):
    n = unicodedata.normalize("NFD", ad)
    n = "".join(c for c in n if unicodedata.category(c) != "Mn").replace("\u0131", "i").lower()
    return re.sub(r"[ \-]+", "_", n)


def p90_db(y):
    pencere = SR // 2
    dbler = []
    for i in range(0, max(len(y) - pencere, 1), pencere):
        rms = float(np.sqrt(np.mean(y[i:i + pencere] ** 2)))
        db = 20 * np.log10(rms + 1e-9)
        if db > -50:                     # sessiz boşlukları sayma
            dbler.append(db)
    return float(np.percentile(dbler, 90)) if dbler else -120.0


def tur_tahmin(metin):
    m = ad_sadelestir(metin)
    n_yardim = m.count("yardim")
    n_imdat = m.count("imdat")
    if n_yardim + n_imdat >= 3:
        return "yardim" if n_yardim >= n_imdat else "imdat"
    if len(m.split("_")) >= 12 and n_yardim + n_imdat == 0:
        return "normal"
    if m.strip("_") == "":
        return "belirsiz"
    return "yardim" if n_yardim > n_imdat else ("imdat" if n_imdat > n_yardim else "belirsiz")


def csv_yaz(yol, satirlar):
    with open(yol, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=SUTUNLAR)
        w.writeheader()
        w.writerows(satirlar)


def adim1(kok):
    dosyalar = sorted(p for p in kok.rglob("*") if p.suffix.lower() in UZANTILAR)
    if not dosyalar:
        sys.exit(f"Ses dosyası bulunamadı: {kok}")
    yol = kok / "etiket.csv"
    satirlar = []
    if yol.exists():                       # bilgisayar kapandıysa kaldığı yerden devam et
        with open(yol, newline="", encoding="utf-8-sig") as f:
            satirlar = list(csv.DictReader(f))
    yapilan = {s["dosya"] for s in satirlar}
    for d in dosyalar:
        if str(d.relative_to(kok)) in yapilan:
            print(f"atlandı (zaten yapıldı): {d.name}")
            continue
        print(f"işleniyor: {d.name}")
        sade = ad_sadelestir(d.stem)
        sade = re.sub(r"^g0_", "g01_", sade)          # 'G0-imdat_alçak' gibi bozuk ad -> G01
        sade = re.sub(r"^g(\d)_", r"g0\1_", sade)      # 'G7_normal' -> 'g07_normal'
        m = re.match(r"^(g\d{2})_(?:yardim_et|yardim|imdat|normal\d*|ortam)(?:_(yuksek|alcak))?", sade)
        wa = re.search(r"wa(\d{4})", sade)
        try:
            y = sunucu.ses_yukle(str(d), SR)
        except Exception as e:  # noqa
            print(f"  [HATA] {e}")
            continue
        metin = ""
        try:
            metin = sunucu._whisper_al().transcribe(y[: SR * 20].astype("float32"), language="tr")["text"].strip()
        except Exception as e:  # noqa
            print(f"  [Whisper hatası] {e}")
        p90 = p90_db(y)
        tur = tur_tahmin(metin)
        seviye = "yuksek" if p90 >= SEVIYE_ESIK_DB else "alcak"
        guven = "dusuk" if abs(p90 - SEVIYE_ESIK_DB) < SEVIYE_BELIRSIZ else "orta"
        kisi = ""
        if "ortam" in sade and not m:      # D1_ortam, D2_ortam gibi arka plan kayıtları
            kisi, tur = "ORTAM", "ortam"
        if m:                              # ad zaten düzgünse oradan al
            kisi = m.group(1).upper()
            kalan = sade[len(m.group(1)) + 1:]
            if kalan.startswith("yardim"):
                tur = "yardim"
            elif kalan.startswith("imdat"):
                tur = "imdat"
            elif kalan.startswith("ortam"):
                tur = "ortam"
            elif kalan.startswith("normal"):
                tur = "normal"
            if m.group(2):
                seviye, guven = m.group(2), "yuksek"
        satirlar.append({
            "dosya": str(d.relative_to(kok)), "wa_no": wa.group(1) if wa else "",
            "sure_sn": round(len(y) / SR, 1), "p90_db": round(p90, 1),
            "metin": metin[:70].replace("\n", " "), "tur": tur, "seviye": seviye, "guven": guven, "kisi": kisi,
        })
        csv_yaz(yol, satirlar)             # her dosyadan sonra kaydet
    csv_yaz(yol, satirlar)
    print(f"\nYazıldı: {yol}\n'kisi' sütununu doldur, sonra:  python ses_etiketle.py {kok} --uygula")


def adim2(kok, hedef_kok):
    yol = kok / "etiket.csv"
    if not yol.exists():
        sys.exit("etiket.csv yok. Önce adım 1'i çalıştır.")
    sayac = {}
    with open(yol, newline="", encoding="utf-8-sig") as f:
        for s in csv.DictReader(f):
            kisi = (s["kisi"] or "").strip().upper()
            if not kisi:
                continue
            tur, seviye = s["tur"].strip().lower(), s["seviye"].strip().lower()
            if tur == "ortam" and kisi == "ORTAM":
                ad = f"ORTAM_{ad_sadelestir(Path(s['dosya']).stem)}"
            elif tur in ("normal", "ortam", "belirsiz"):
                ad = f"{kisi}_{tur}"
            else:
                ad = f"{kisi}_{tur}_{seviye}"
            sayac[ad] = sayac.get(ad, 0) + 1
            adlandir = ad if sayac[ad] == 1 else ad + str(sayac[ad])
            kaynak = kok / s["dosya"]
            hedef = hedef_kok / kisi
            hedef.mkdir(parents=True, exist_ok=True)
            shutil.copy2(kaynak, hedef / (adlandir + kaynak.suffix.lower()))
            print(f"{s['dosya']}  ->  {kisi}\\{adlandir}{kaynak.suffix.lower()}")
    print("\nTamam. Şimdi ses_degerlendir.py'yi çalıştırabilirsin.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--uygula", action="store_true")
    ap.add_argument("--hedef", default=r"D:\sidora\gonullu")
    a = ap.parse_args()
    k = Path(a.klasor)
    if a.uygula:
        adim2(k, Path(a.hedef))
    else:
        adim1(k)
