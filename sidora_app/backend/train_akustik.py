"""Akustik model eğitimi (isteğe bağlı). Gerçek veri olmadan ÇALIŞTIRMA.

Klasör yapısı (backend içinde):
  data/normal/   -> normal konuşma kayıtları   (wav/mp3/m4a/ogg)
  data/bagirma/  -> bağırma/çığlık kayıtları
Dosya adı konuşmacıyı belirtmeli:  k01_001.wav, k01_002.wav, k02_001.wav ...  (k01 = konuşmacı kodu)
Çalıştır:  python train_akustik.py
Çıktı: konuşmacıya göre ayrılmış (GroupKFold) doğruluk + akustik_rf.joblib (main.py bunu otomatik yükler).
"""
import sys
from pathlib import Path

import joblib
import librosa
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_predict

from main import ozellik_cikar

KLASOR = Path(__file__).resolve().parent / "data"
UZANTILAR = {".wav", ".mp3", ".m4a", ".ogg", ".flac"}

X, y, gruplar = [], [], []
for sinif, ad in enumerate(["normal", "bagirma"]):
    for f in sorted((KLASOR / ad).glob("*")):
        if f.suffix.lower() not in UZANTILAR:
            continue
        try:
            sinyal, sr = librosa.load(str(f), sr=16000, mono=True)
            X.append(ozellik_cikar(sinyal, sr))
            y.append(sinif)
            gruplar.append(f.stem.split("_")[0])
        except Exception as e:  # noqa
            print("atlandı:", f.name, e)

if len(set(y)) < 2 or len(y) < 10:
    sys.exit("Yeterli veri yok: her iki klasörde de örnek olmalı (en az ~10 toplam).")

X, y, gruplar = np.array(X), np.array(y), np.array(gruplar)
rf = RandomForestClassifier(n_estimators=200, random_state=0)
if len(set(gruplar)) >= 3:
    cv = GroupKFold(n_splits=min(5, len(set(gruplar))))
    tahmin = cross_val_predict(rf, X, y, cv=cv, groups=gruplar)
    yontem = "konuşmacıya göre ayrılmış (GroupKFold)"
else:
    tahmin = cross_val_predict(rf, X, y, cv=StratifiedKFold(5, shuffle=True, random_state=0))
    yontem = "rastgele ayrım (UYARI: aynı konuşmacı hem eğitimde hem testte olabilir, sonuç iyimser)"
print(f"Örnek: {len(y)}  Konuşmacı: {len(set(gruplar))}  Yöntem: {yontem}")
print(f"Doğruluk: {(tahmin == y).mean():.3f}")
print("Karışıklık matrisi [satır=gerçek, sütun=tahmin] (0 normal, 1 bağırma):")
print(confusion_matrix(y, tahmin))
rf.fit(X, y)
joblib.dump(rf, Path(__file__).resolve().parent / "akustik_rf.joblib")
print("Kaydedildi: akustik_rf.joblib")
