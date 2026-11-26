"""Sentetik (TTS) ses üretimi + augmentation.  SADECE EĞİTİM verisi içindir.

KURAL: Test/değerlendirme seti gerçek insan kayıtlarından oluşur (arkadaş/aile WhatsApp sesleri,
Common Voice TR). Sentetik ses teste ASLA girmez; raporda "sentetik veri kullanıldı" yazılır.

Kurulum:  pip install edge-tts librosa soundfile numpy
Kullanım: python sentetik_ses.py            -> data/sentetik/ altına yazar
(edge-tts internet ister; resmi olmayan bir Microsoft istemcisidir, servis değişirse bozulabilir.)
"""
import asyncio
import random
from pathlib import Path

CIKTI = Path("data/sentetik")
SESLER = ["tr-TR-AhmetNeural", "tr-TR-EmelNeural"]
HIZLAR = ["-15%", "+0%", "+15%"]
PERDELER = ["-4Hz", "+0Hz", "+4Hz"]

# sinif -> cümleler (kısa, SOS/tehdit/normal). Kendi cümlelerinle genişlet.
CUMLELER = {
    "yardim": ["Yardım edin!", "Beni bırak!", "İmdat, biri yardım etsin!", "Lütfen dur, canımı yakıyorsun!",
               "Bırak beni, gitmek istiyorum!", "Kimse yok mu, yardım edin!"],
    "tehdit": ["Seni öldüreceğim!", "Sakın kimseye söyleme!", "Bunun bedelini ödeyeceksin!",
               "Çık dışarı yoksa kapıyı kırarım!"],
    "normal": ["Bugün hava çok güzel.", "Akşam yemeğe ne yapıyoruz?", "Yarın sınavım var, çalışmam lazım.",
               "Otobüs ne zaman geliyor?", "Toplantı saat üçte başlayacak.", "Çay alır mısın?"],
}


async def uret():
    import edge_tts
    n = 0
    for sinif, cumleler in CUMLELER.items():
        klasor = CIKTI / sinif
        klasor.mkdir(parents=True, exist_ok=True)
        for i, c in enumerate(cumleler):
            for ses in SESLER:
                for hiz in HIZLAR:
                    for perde in PERDELER:
                        yol = klasor / f"{sinif}_{i:02d}_{ses[6:-6]}_{hiz}_{perde}.mp3".replace("%", "p")
                        if yol.exists():
                            continue
                        await edge_tts.Communicate(c, ses, rate=hiz, pitch=perde).save(str(yol))
                        n += 1
    print(f"{n} TTS dosyası üretildi")


def augment(girdi: Path, cikti_klasoru: Path, kopya=3):
    """Gürültü + perde + hız kaydırma. 16 kHz mono wav yazar."""
    import librosa
    import numpy as np
    import soundfile as sf
    y, sr = librosa.load(str(girdi), sr=16000, mono=True)
    cikti_klasoru.mkdir(parents=True, exist_ok=True)
    for k in range(kopya):
        z = librosa.effects.pitch_shift(y, sr=sr, n_steps=random.uniform(-2, 2))
        z = librosa.effects.time_stretch(z, rate=random.uniform(0.9, 1.1))
        gurultu = np.random.randn(len(z)) * random.uniform(0.002, 0.02)
        z = np.clip(z + gurultu, -1, 1)
        sf.write(str(cikti_klasoru / f"{girdi.stem}_aug{k}.wav"), z, sr)


if __name__ == "__main__":
    asyncio.run(uret())
    for dosya in CIKTI.rglob("*.mp3"):
        augment(dosya, dosya.parent / "aug")
