"""NLP'li ve NLP'siz karar karşılaştırması (belge Bölüm 14: 'NLP katkısı').
Çalıştır:  python nlp_karsilastir.py

Senaryolar ELLE yazılmıştır; her satır: (Whisper'ın yazacağı metin, ortam yüksek sesli mi, gerçek durum tehlike mi).
Cümleler metin_model.py eğitim cümlelerinden FARKLIDIR (kopya kontrolü aşağıda yapılır).
DİKKAT: ses şiddeti ('yuksek') senaryoda elle verilir, gerçek kayıttan ölçülmez. Gerçek kayıtlarla
tekrarlamak için senaryo listesine kendi kayıtlarının Whisper çıktısını ekle. Raporda bunu yaz.
"""
import json
import metin_model as mm

# (metin, yuksek_ses, tehlike)   metin "" = kimse konuşmuyor (çığlık / gürültü)
SENARYOLAR = [
    # --- gerçek tehlike ---
    ("İmdat biri yardım etsin", True, 1),
    ("Beni bırakın lütfen canım yanıyor", True, 1),
    ("Yardım edin peşimden geliyor", False, 1),
    ("Polisi arayın kapıyı zorluyor", True, 1),
    ("Bırak beni dokunma bana", True, 1),
    ("Biri beni takip ediyor yardım", False, 1),
    ("Ambulans çağırın nefes alamıyor", False, 1),
    ("Kaçırılıyorum kimse yok mu", True, 1),
    ("", True, 1),   # çığlık, kelime yok
    ("", True, 1),
    ("Bana vurma yalvarırım", False, 1),
    ("Yangın var herkes dışarı çıksın", True, 1),
    # --- tehlike değil, ses yüksek (NLP'nin asıl işi) ---
    ("Gol gol gol harika bir maç", True, 0),
    ("Konser başladı herkes alkışlıyor", True, 0),
    ("Arkadaşlar doğum günü sürprizi", True, 0),
    ("Televizyonun sesini kısar mısın", True, 0),
    ("Şu müziği biraz aç bakalım", True, 0),
    ("Bu hafta sonu halı saha maçı var", True, 0),
    ("Sınavdan yüz aldım çok mutluyum", True, 0),
    ("Tren geliyor kenara çekilin", True, 0),
    ("Yarın toplantıya geç kalmayalım", True, 0),
    ("Çocuklar yemek hazır gelin", True, 0),
    ("Hadi bakalım koşun yarışıyoruz", True, 0),
    # --- tehlike değil, ses normal ---
    ("Sabah kahvaltı yaptın mı", False, 0),
    ("Ödevi akşam bitiririm", False, 0),
    ("Otobüs durağı nerede acaba", False, 0),
    ("Bu kitabı çok sevdim", False, 0),
    ("Yarın hava nasıl olacak", False, 0),
    ("Bana su verir misin", False, 0),
    ("Yardım masası kaçta açılıyor", False, 0),   # 'yardım' geçiyor ama tehlike değil (zor örnek)
    ("Polis memuru yol tarif etti", False, 0),     # 'polis' geçiyor (zor örnek)
]


def karar_akustik(metin, yuksek):
    return int(yuksek)


def karar_nlp(metin, yuksek):
    sinif, _ = mm.tahmin(metin)
    return int(sinif == 1 or (yuksek and metin == ""))   # main.py ile AYNI kural


def olc(karar):
    tp = fp = fn = tn = 0
    for metin, yuksek, gercek in SENARYOLAR:
        t = karar(metin, yuksek)
        if t and gercek: tp += 1
        elif t and not gercek: fp += 1
        elif not t and gercek: fn += 1
        else: tn += 1
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return dict(TP=tp, FP=fp, FN=fn, TN=tn, precision=round(p, 3), recall=round(r, 3), f1=round(f1, 3),
                yanlis_alarm_orani=round(fp / (fp + tn), 3) if fp + tn else 0.0)


if __name__ == "__main__":
    egitim = {mm.normalize(c) for c in mm.TEHLIKE + mm.NORMAL}
    kopya = [m for m, _, _ in SENARYOLAR if m and mm.normalize(m) in egitim]
    assert not kopya, f"Test cümlesi eğitimde var: {kopya}"
    n1 = sum(g for *_, g in SENARYOLAR)
    print(f"Senaryo: {len(SENARYOLAR)} (tehlike={n1}, tehlike değil={len(SENARYOLAR)-n1})\n")
    sonuc = {"sadece_akustik": olc(karar_akustik), "akustik_ve_nlp": olc(karar_nlp)}
    for ad, s in sonuc.items():
        print(ad, s)
    print("\nHatalı kararlar (akustik+NLP):")
    for metin, yuksek, gercek in SENARYOLAR:
        t = karar_nlp(metin, yuksek)
        if t != gercek:
            print(f"  metin={metin!r} yuksek={yuksek} gercek={gercek} karar={t} p={mm.tahmin(metin)[1]:.2f}")
    json.dump(sonuc, open("nlp_karsilastirma_sonuc.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\nNOT: senaryolar elle yazıldı, ses şiddeti elle verildi; gerçek dünya başarısı değildir.")