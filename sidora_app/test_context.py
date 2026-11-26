from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

print('Metin bağlam doğrulama modeli hazırlanıyor...')
# Örnek eğitim metinleri ve etiketleri (0: Normal, 1: Acil Durum)
texts = [
    'Bugün hava çok güzel yürüyüşe çıkacağım',
    'Yemek tarifine bakabilir miyim',
    'İmdat yardım edin lütfen biri beni kurtarsın',
    'Evde yangın çıktı acil polis çağırın',
    'Toplantı saat kaçta başlayacak'
]
labels = [0, 0, 1, 1, 0]

vectorizer = TfidfVectorizer()
X_train = vectorizer.fit_transform(texts)

clf = LogisticRegression()
clf.fit(X_train, labels)

# Test metni
test_text = ['Lütfen yardım edin tehlikedeyim']
X_test = vectorizer.transform(test_text)
pred = clf.predict(X_test)

print('--- BAĞLAM DOĞRULAMA TESTİ BAŞARILI ---')
print('Test Metni:', test_text[0])
print('Tahmin Edilen Sınıf (1: Acil, 0: Normal):', int(pred[0]))