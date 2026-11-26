"""Sidora Rehber (RAG) motoru - v2

- Belgeler rehber_belgeler.json dosyasından okunur (kaynak adı ile birlikte).
- Varsayılan arama: TF-IDF (karakter n-gram) -> internet/model indirmesi gerekmez.
- Ortam değişkeni SIDORA_E5=1 ise ve sentence-transformers+faiss kuruluysa
  multilingual-e5-small kullanılır (başarısız olursa TF-IDF'e düşer).
- Eşik altı benzerlikte uydurma cevap vermez, "bilgim yok" der.
- Kişi/adres/firari sorgularını reddeder (kelime başı eşleşme, Türkçe normalize).
- Acil durum ifadesi varsa en üste 112 uyarısı koyar.
"""
import json
import os
import re
import unicodedata
from pathlib import Path

BELGE_YOLU = Path(__file__).resolve().parent / "rehber_belgeler.json"

ESIK = 0.17  # TF-IDF kosinüs eşiği: kapsam-içi min 0.179, kapsam-dışı max 0.152 (rag_eval.py)

YASAKLI_KOKLER = (
    "adres", "firar", "firari", "sabika", "tahliye", "plaka", "tckimlik",
)
YASAKLI_IFADELER = (
    "nerede oturuyor", "nerede yasiyor", "nerede saklaniyor", "nerede calisiyor",
    "hapisten kac", "kim oldugunu bul", "kimin kaydi", "kayitlarini goster",
    "kaydini goster", "kimlik no", "telefon no",
)
ACIL_KOKLER = (
    "oldurecek", "oldurmek", "bicak", "silah", "dovuyor", "darp", "tehdit ediyor",
    "yardim edin", "su an", "kapiyi kiriyor", "kacirdi", "bogaz",
)

ACIL_UYARI = ("ŞU AN TEHLİKEDEYSENİZ: Önce 112'yi arayın. "
              "Güvenli bir yere geçmeye çalışın.")
BILGI_YOK = ("Bu soruya cevap verebilecek bir kaynak belgem yok. "
             "Acil bir durum varsa 112'yi arayın. Hukuki destek için baronuza "
             "veya adli yardım bürosuna başvurabilirsiniz.")
RED_MESAJI = ("Bu rehber belirli kişilerin adres, kimlik veya kayıt bilgilerini "
              "sağlamaz. Güvenliğiniz için resmi kurumlara (112, kolluk, ŞÖNİM) başvurun.")
UYARI_NOTU = ("Bu bilgi genel bilgilendirmedir, hukuki danışmanlık değildir.")

_TR = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                     "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})


def normalize(metin: str) -> str:
    """Türkçe-uyumlu: İ/ı sorunu giderilir, aksanlar atılır, küçük harfe çevrilir."""
    metin = metin.translate(_TR).lower()
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(c for c in metin if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", metin)


def _kelimeler(metin: str):
    return normalize(metin).split()


def yasakli_mi(soru: str) -> bool:
    n = " ".join(_kelimeler(soru))
    for ifade in YASAKLI_IFADELER:
        if normalize(ifade).strip() in n:
            return True
    for kelime in n.split():
        for kok in YASAKLI_KOKLER:
            k = normalize(kok).replace(" ", "")
            if kelime.startswith(k):
                return True
    return False


def acil_mi(soru: str) -> bool:
    n = " ".join(_kelimeler(soru))
    return any(normalize(k).strip() in n for k in ACIL_KOKLER)


class SidoraRAG:
    def __init__(self, belge_yolu: Path = BELGE_YOLU):
        with open(belge_yolu, encoding="utf-8") as f:
            self.belgeler = json.load(f)
        self.motor = "tfidf"
        self._e5 = None
        if os.environ.get("SIDORA_E5") == "1":
            try:
                self._e5_kur()
            except Exception as e:  # model indirilemedi vb.
                print(f"[RAG] e5 yüklenemedi, TF-IDF kullanılıyor: {e}")
        if self.motor == "tfidf":
            self._tfidf_kur()

    # ---- TF-IDF ----
    def _tfidf_kur(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        metinler = [normalize(d["baslik"] + " " + d["baslik"] + " " + d["metin"])
                    for d in self.belgeler]
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self._mat = self._vec.fit_transform(metinler)
        self.motor = "tfidf"

    def _tfidf_ara(self, soru: str, k: int):
        from sklearn.metrics.pairwise import cosine_similarity
        q = self._vec.transform([normalize(soru)])
        skor = cosine_similarity(q, self._mat)[0]
        idx = skor.argsort()[::-1][:k]
        return [(int(i), float(skor[i])) for i in idx]

    # ---- e5 (isteğe bağlı) ----
    def _e5_kur(self):
        import faiss
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer("intfloat/multilingual-e5-small")
        metinler = ["passage: " + d["baslik"] + ". " + d["metin"] for d in self.belgeler]
        emb = self._model.encode(metinler, normalize_embeddings=True)
        self._faiss = faiss.IndexFlatIP(emb.shape[1])
        self._faiss.add(emb.astype("float32"))
        self.motor = "e5"

    def _e5_ara(self, soru: str, k: int):
        q = self._model.encode(["query: " + soru], normalize_embeddings=True).astype("float32")
        skor, idx = self._faiss.search(q, k)
        return [(int(i), float(s)) for i, s in zip(idx[0], skor[0])]

    def ara(self, soru: str, k: int = 3):
        return self._e5_ara(soru, k) if self.motor == "e5" else self._tfidf_ara(soru, k)

    # ---- ana giriş ----
    def soru_cevapla(self, soru: str) -> dict:
        soru = (soru or "").strip()
        if not soru:
            return {"cevap": "Lütfen bir soru yazın.", "kaynaklar": [], "guvenli": True,
                    "acil": False, "motor": self.motor}
        if yasakli_mi(soru):
            return {"cevap": RED_MESAJI, "kaynaklar": [], "guvenli": False,
                    "acil": False, "motor": self.motor}

        acil = acil_mi(soru)
        sonuclar = self.ara(soru, 3)
        esik = ESIK if self.motor == "tfidf" else 0.80
        iyi = [(i, s) for i, s in sonuclar if s >= esik]

        if not iyi:
            cevap = BILGI_YOK
            kaynaklar = []
        else:
            en_iyi_i, en_iyi_s = iyi[0]
            d = self.belgeler[en_iyi_i]
            cevap = d["metin"]
            if not d.get("dogrulandi", True):
                cevap += "\n\n(Dikkat: Bu bilgi henüz resmi kaynaktan doğrulanmadı.)"
            cevap += "\n\n" + UYARI_NOTU
            kaynaklar = [{"id": self.belgeler[i]["id"], "baslik": self.belgeler[i]["baslik"],
                          "kaynak": self.belgeler[i]["kaynak"], "skor": round(s, 3)}
                         for i, s in iyi[:2]]
        if acil:
            cevap = ACIL_UYARI + "\n\n" + cevap
        return {"cevap": cevap, "kaynaklar": kaynaklar, "guvenli": True,
                "acil": acil, "motor": self.motor}


rag_system = SidoraRAG()
