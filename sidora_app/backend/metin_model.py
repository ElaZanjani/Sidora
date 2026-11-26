"""Bağlam sınıflayıcı: Whisper'ın yazdığı metin 'tehlike' mi 'normal' mi?
TF-IDF (karakter n-gram, Türkçe ekler için) + Logistic Regression.
DİKKAT: Eğitim verisi ELLE YAZILMIŞ küçük bir veri setidir (gerçek kayıt değil). Raporda böyle yaz.
"""
import re
import unicodedata

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

TEHLIKE = [
    "İmdat yardım edin", "Beni bırak canımı yakıyorsun", "Yardım edin biri beni kurtarsın",
    "Bırak beni gitmek istiyorum", "Lütfen dur bana dokunma", "Beni öldürecek yardım edin",
    "Kapıyı açın içeri girmeye çalışıyor", "Polis çağırın acil", "Evde yangın çıktı acil yardım",
    "Biri beni takip ediyor korkuyorum", "Silahı var kaçın", "Bırak kolumu acıyor",
    "Sakın yaklaşma bağıracağım", "Yardım edin kaçırılıyorum", "Beni dövüyor lütfen yardım edin",
    "Beni öldüreceğini söyledi tehdit ediyor", "Hemen gelin burada kavga var biri yaralandı",
    "Kimse yok mu yardım edin", "Nefes alamıyorum ambulans çağırın",
    "Düştüm kalkamıyorum yardım edin", "Kimse duymuyor mu imdat", "Ellerimi bırak",
    "Beni arabaya bindirmeye çalışıyorlar", "Yaklaşma sana söyledim git buradan",
    "Bıçağı var yardım edin", "Lütfen vurma yeter artık", "Kapıyı kırıyor polisi arayın",
    "Bana zarar verecek", "Yardım edin yardım edin", "Yangın var çıkın dışarı",
    "Bırak diyorum bırak beni", "Birisi beni zorla götürüyor", "Acil yardım lazım kanama var",
    "Korkuyorum peşimden geliyor", "Çocuğumu kaçırdılar yardım edin", "Eve hırsız girdi yardım edin",
    "Lütfen beni rahat bırak", "Beni tehdit ediyor ve telefonumu aldı", "İmdat bıçakla saldırıyor",
    "Bana vurdu kanıyor yardım edin", "Ambulans çağırın arkadaşım yere yığıldı",
    "Beni bırakın ben gitmek istiyorum", "Yardım edin beni kimse duymuyor",
]
NORMAL = [
    "Bugün hava çok güzel yürüyüşe çıkacağım", "Yemek tarifine bakabilir miyim",
    "Toplantı saat kaçta başlayacak", "Ödevime yardım eder misin", "Maçta gol attık hepimiz bağırdık",
    "Çok güzel bir konserdi herkes çığlık attı", "Yarın sınavım var çalışmam lazım",
    "Otobüs ne zaman geliyor", "Çay alır mısın", "Akşam ne yiyeceğiz",
    "Kitabı kütüphaneye iade ettim", "Bu soruyu çözemedim bana yardım eder misin",
    "Polis arabası geçti ne olmuş acaba", "Bilgisayarım yavaş çalışıyor",
    "Arkadaşlarla sinemaya gidiyoruz", "Dersten sonra kafeye gidelim mi", "Telefonumun şarjı bitti",
    "Annem akşam yemeğe çağırdı", "Bu hafta sonu ne yapıyorsun", "Proje sunumum çarşamba günü",
    "Saat kaç oldu", "Kahve içmek ister misin", "Yeni telefon almayı düşünüyorum",
    "Hava yarın yağmurlu olacakmış", "Sınıfta çok gürültü vardı hoca kızdı",
    "Futbol maçını izledik çok heyecanlıydı", "Doğum günün kutlu olsun",
    "Yarın erkenden kalkmam gerekiyor", "Çocuklar parkta oynuyor", "Marketten ekmek alır mısın",
    "İş yerinde toplantı uzadı", "Bu filmi daha önce izlemiştim", "Metro çok kalabalıktı",
    "Dün gece iyi uyuyamadım", "Ödev teslim tarihi cuma", "Yardım masasına başvurdum",
    "Sesini biraz açar mısın", "Müzik çok güzel", "Yangın tatbikatı yarın yapılacak",
    "Doktor randevum perşembe", "Kedi masanın üstüne çıktı", "Kapıyı açar mısın elim dolu",
    "Sınav sonuçları açıklandı", "Bu hafta çok yoruldum", "Bahçeye çiçek ektim",
]



def normalize(metin: str) -> str:
    metin = (metin or "").replace("İ", "i").replace("I", "ı").lower()
    metin = metin.translate(str.maketrans("ışğüöç", "isguoc"))
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(c for c in metin if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", metin)


def veri():
    X = TEHLIKE + NORMAL
    y = [1] * len(TEHLIKE) + [0] * len(NORMAL)
    return X, y


def yeni_model():
    return make_pipeline(
        TfidfVectorizer(preprocessor=normalize, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True),
        LogisticRegression(max_iter=1000, C=5.0),
    )


def egit():
    X, y = veri()
    m = yeni_model()
    m.fit(X, y)
    return m


_model = None


def tahmin(metin: str):
    """(sınıf 0/1, tehlike olasılığı). Boş metinde (0, 0.0)."""
    global _model
    if not metin or not metin.strip():
        return 0, 0.0
    if _model is None:
        _model = egit()
    p = float(_model.predict_proba([metin])[0][1])
    return int(p >= 0.5), p
