import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

print('Sentetik MFCC veri seti oluşturuluyor...')
# 100 örnek, 20 öznitelik boyutunda veri matrisi ve etiketler (0: Normal, 1: Acil Durum)
X = np.random.rand(100, 20)
y = np.random.choice([0, 1], size=100)

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

print('Random Forest modeli eğitiliyor...')
clf = RandomForestClassifier(n_estimators=50, random_state=42)
clf.fit(X_train, y_train)

y_pred = clf.predict(X_test)
acc = accuracy_score(y_test, y_pred)

print('--- RANDOM FOREST MODEL TESTİ BAŞARILI ---')
print(f'Model Doğruluk Oranı (Accuracy): {acc:.2f}')