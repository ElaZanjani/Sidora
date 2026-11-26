"""Metin sınıflayıcı değerlendirmesi (5 katlı çapraz doğrulama). Çalıştır: python metin_degerlendir.py"""
from sklearn.metrics import classification_report
from sklearn.model_selection import StratifiedKFold, cross_val_predict

import metin_model as mm

X, y = mm.veri()
tahmin = cross_val_predict(mm.yeni_model(), X, y, cv=StratifiedKFold(5, shuffle=True, random_state=0))
print(f"Örnek sayısı: {len(X)} (tehlike={sum(y)}, normal={len(y)-sum(y)})")
print(classification_report(y, tahmin, target_names=["normal", "tehlike"], digits=3))
print("NOT: veri elle yazılmış ve küçük. Bu sayı gerçek dünyadaki başarıyı göstermez.")
