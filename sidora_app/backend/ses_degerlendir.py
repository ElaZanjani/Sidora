"""Sidora - gönüllü ses kaydı değerlendirmesi.

Klasör düzeni:
    gonullu/G01/G01_yardim_yuksek.wav  (.m4a/.mp3 de olur)
    gonullu/G01/G01_yardim_alcak.wav
    gonullu/G01/G01_birak_yuksek.wav
    gonullu/G01/G01_birak_alcak.wav
    gonullu/G01/G01_normal.wav
    gonullu/G02/...

Her kayıt 4 sn'lik parçalara bölünür (kolyenin gerçek kayıt süresi). Sessiz parçalar atlanır.
Her parça sunucudakiyle AYNI analiz fonksiyonundan (main.ai_analiz) geçer.
Beklenen: dosya adında "normal" veya "ortam" varsa alarm YOK, yoksa alarm VAR.

Çalıştır (backend klasöründe, venv açıkken):
    python ses_degerlendir.py D:\\sidora\\gonullu
Çıktı: D:\\sidora\\gonullu\\sonuc.csv ve sonuc_ozet.md
"""
import argparse
import csv
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

# Gerçek veritabanına DOKUNMA: geçici veri klasörü
os.environ["SIDORA_DATA"] = tempfile.mkdtemp(prefix="sidora_deger_")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import main as sunucu  # noqa: E402

SR = 16000
UZANTILAR = {".wav", ".m4a", ".mp3", ".ogg", ".aac", ".opus", ".3gp"}


def parcala(y, saniye):
    n = int(saniye * SR)
    return [y[i:i + n] for i in range(0, len(y) - n // 2, n)]  # son parça yarıdan kısaysa atılır


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor", help="gonullu klasörü")
    ap.add_argument("--parca", type=float, default=4.0, help="parça süresi (sn)")
    ap.add_argument("--sessiz", type=float, default=-45.0, help="bu dB altı parça 'sessiz' sayılır ve atlanır")
    a = ap.parse_args()

    kok = Path(a.klasor)
    dosyalar = sorted(p for p in kok.rglob("*") if p.suffix.lower() in UZANTILAR)
    if not dosyalar:
        sys.exit(f"Ses dosyası bulunamadı: {kok}")

    satirlar, hatalar = [], set()
    gecici = Path(tempfile.mkdtemp(prefix="sidora_parca_"))
    for d in dosyalar:
        ad = d.stem
        konusmaci = ad.split("_")[0].upper()
        durum = "_".join(ad.split("_")[1:]) or "bilinmiyor"
        beklenen = 0 if ("normal" in ad.lower() or "ortam" in ad.lower()) else 1
        try:
            y = sunucu.ses_yukle(str(d), SR)
        except Exception as e:  # noqa
            print(f"[HATA] {d.name}: {e}")
            continue
        parcalar = parcala(y, a.parca)
        print(f"{d.name}: {len(parcalar)} parça")
        for i, p in enumerate(parcalar, 1):
            db = sunucu.ses_seviyesi_db(p)
            if db < a.sessiz:
                continue
            yol = gecici / f"{ad}_{i}.wav"
            sf.write(yol, p.astype(np.float32), SR)
            r = sunucu.ai_analiz(str(yol))
            for h in r.get("ai_hata", []):
                hatalar.add(h)
            satirlar.append({
                "konusmaci": konusmaci, "durum": durum, "dosya": d.name, "parca": i,
                "db": r["ses_seviyesi_db"], "beklenen_alarm": beklenen,
                "alarm": int(bool(r["is_emergency"])),
                "sadece_ses_siddeti": r["acoustic_prediction"],
                "sadece_metin": r["text_prediction"],
                "metin": r["transcription"],
            })

    if not satirlar:
        sys.exit("Hiç konuşmalı parça bulunamadı (hepsi sessiz mi?).")

    with open(kok / "sonuc.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0].keys()))
        w.writeheader()
        w.writerows(satirlar)

    def oran(liste, anahtar):
        return 100.0 * sum(x[anahtar] for x in liste) / len(liste)

    gruplar = defaultdict(list)
    for s in satirlar:
        gruplar[(s["konusmaci"], s["durum"])].append(s)

    md = ["# Gönüllü ses testi özeti", "",
          f"Parça süresi {a.parca:g} sn; {a.sessiz:g} dB altı sessiz parçalar atlandı.",
          "Alarm oranı = parçaların yüzde kaçında sistem alarm verdi. Yardım/bırak kayıtlarında YÜKSEK olması, normal kayıtta DÜŞÜK olması beklenir.", "",
          "| Konuşmacı | Kayıt | Parça | Ort. dB | Alarm % | Sadece ses şiddeti % | Sadece metin % |",
          "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for (k, d), l in sorted(gruplar.items()):
        md.append(f"| {k} | {d} | {len(l)} | {np.mean([x['db'] for x in l]):.1f} | "
                  f"{oran(l, 'alarm'):.0f} | {oran(l, 'sadece_ses_siddeti'):.0f} | {oran(l, 'sadece_metin'):.0f} |")

    md += ["", "## Genel (tüm konuşmacılar)", "",
           "| Kayıt türü | Parça | Alarm % | Sadece ses şiddeti % | Sadece metin % |", "| --- | ---: | ---: | ---: | ---: |"]
    turler = defaultdict(list)
    for s in satirlar:
        turler[s["durum"]].append(s)
    for d, l in sorted(turler.items()):
        md.append(f"| {d} | {len(l)} | {oran(l, 'alarm'):.0f} | {oran(l, 'sadece_ses_siddeti'):.0f} | {oran(l, 'sadece_metin'):.0f} |")

    acil = [s for s in satirlar if s["beklenen_alarm"] == 1]
    norm = [s for s in satirlar if s["beklenen_alarm"] == 0]
    md += ["", "## Özet ölçütler", ""]
    if acil:
        md.append(f"- Tehlike kayıtlarında yakalama oranı (recall): %{oran(acil, 'alarm'):.0f} ({len(acil)} parça)")
    if norm:
        md.append(f"- Normal konuşmada yanlış alarm oranı: %{oran(norm, 'alarm'):.0f} ({len(norm)} parça)")
    md.append(f"- Konuşmacı sayısı: {len({s['konusmaci'] for s in satirlar})}")
    if hatalar:
        md += ["", "## Dikkat: analiz hataları", ""] + [f"- {h}" for h in sorted(hatalar)]
    (kok / "sonuc_ozet.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\nYazıldı: {kok / 'sonuc.csv'}  ve  {kok / 'sonuc_ozet.md'}")


if __name__ == "__main__":
    main()
