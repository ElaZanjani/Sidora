"""Sidora sunucusu - v4 (kanıt zinciri + ses analizi + rehber)

Bu sürümde:
- SAHTE (rastgele veriyle eğitilmiş) model YOK.
- Akustik: model dosyası (akustik_rf.joblib) varsa Random Forest, yoksa ses seviyesi (dB) kuralı.
  Hangisinin kullanıldığı cevapta "akustik_yontem" alanında yazar.
- Metin bağlamı: metin_model.py (TF-IDF + Logistic Regression, elle yazılmış küçük veri).
- Whisper isteğe bağlı: kurulu değilse kayıt yine mühürlenir, "ai_hata" alanında nedeni yazar.
- AI hata verirse cevapta saklanmaz, "ai_hata" olarak görünür.
- Whisper sunucuyu kilitlemez (thread içinde çalışır).
Çalıştır:  uvicorn main:app --host 0.0.0.0 --port 8000
"""
import glob
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

import metin_model

KLASOR = Path(os.environ.get("SIDORA_DATA", Path(__file__).resolve().parent))
DB_YOLU = KLASOR / "sidora_kanit.db"
UPLOAD_KLASORU = KLASOR / "uploads"
AKUSTIK_MODEL_YOLU = Path(__file__).resolve().parent / "akustik_rf.joblib"
GENESIS = "GENESIS_BLOCK_SIDORA_00000000000000000000000000000000"
MAX_BOYUT = 25 * 1024 * 1024  # 25 MB
IZINLI_UZANTILAR = {".m4a", ".aac", ".wav", ".mp3", ".ogg", ".opus", ".3gp", ".amr"}
AI_ACIK = os.environ.get("SIDORA_AI", "1") != "0"
SES_ESIK_DB = float(os.environ.get("SIDORA_SES_ESIK_DB", "-18"))  # bu dB üstü = yüksek ses (kalibre et)

_zincir_kilidi = threading.Lock()
_whisper = None
_whisper_hata = None
_whisper_kilidi = threading.Lock()
_rf = None

app = FastAPI(title="Sidora Sunucusu")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ veritabanı
def _baglan():
    return sqlite3.connect(DB_YOLU, timeout=10, isolation_level=None)  # manuel transaction


def init_db():
    UPLOAD_KLASORU.mkdir(parents=True, exist_ok=True)
    conn = _baglan()
    conn.execute(
        """CREATE TABLE IF NOT EXISTS kanitlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dosya_adi TEXT,
            sha256_hash TEXT,
            onceki_hash TEXT,
            zincir_hash TEXT,
            yukleme_tarihi TEXT
        )"""
    )
    # Analiz sonuçları AYRI tabloda: hash zincirinin parçası DEĞİL (tahrif kanıtı kanitlar tablosundadır).
    conn.execute(
        """CREATE TABLE IF NOT EXISTS analizler (
            kanit_id INTEGER PRIMARY KEY,
            sonuc_json TEXT,
            tarih TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS sensor_olaylari (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cihaz TEXT,
            tip TEXT,
            deger REAL,
            ham_json TEXT,
            tarih TEXT
        )"""
    )
    conn.close()


init_db()


# ------------------------------------------------------------------ AI yardımcıları
def _ffmpeg_ayarla():
    """Sistemde 'ffmpeg' yoksa imageio-ffmpeg'in ikilisini 'ffmpeg.exe' adıyla PATH'e ekle."""
    if shutil.which("ffmpeg"):
        return
    try:
        import imageio_ffmpeg
        kaynak = imageio_ffmpeg.get_ffmpeg_exe()
        hedef_klasor = Path(tempfile.gettempdir()) / "sidora_ffmpeg"
        hedef_klasor.mkdir(exist_ok=True)
        hedef = hedef_klasor / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if not hedef.exists():
            shutil.copy(kaynak, hedef)
            hedef.chmod(0o755)
        os.environ["PATH"] = str(hedef_klasor) + os.pathsep + os.environ.get("PATH", "")
    except Exception as e:  # noqa
        print(f"[AI] ffmpeg ayarlanamadı: {e}")


def _whisper_al():
    global _whisper, _whisper_hata
    with _whisper_kilidi:
        if _whisper is None and _whisper_hata is None:
            try:
                import whisper
                _ffmpeg_ayarla()
                _whisper = whisper.load_model("base")
            except Exception as e:  # noqa
                _whisper_hata = f"Whisper yüklenemedi: {e}"
    if _whisper is None:
        raise RuntimeError(_whisper_hata)
    return _whisper


def ses_yukle(yol: str, sr: int = 16000):
    """Sesi 16 kHz mono float32 olarak oku. m4a/aac gibi biçimlerde librosa okuyamazsa ffmpeg ile çevir."""
    import numpy as np
    try:
        import librosa
        y, _ = librosa.load(yol, sr=sr, mono=True)
        return y
    except Exception as ilk_hata:  # noqa
        import subprocess
        _ffmpeg_ayarla()
        cmd = ["ffmpeg", "-nostdin", "-threads", "0", "-i", yol, "-f", "f32le",
               "-ac", "1", "-acodec", "pcm_f32le", "-ar", str(sr), "-"]
        try:
            out = subprocess.run(cmd, capture_output=True, check=True).stdout
        except Exception as e:  # noqa
            raise RuntimeError(f"Ses okunamadı (librosa: {ilk_hata}; ffmpeg: {e})")
        return np.frombuffer(out, dtype=np.float32)


def _rf_al():
    global _rf
    if _rf is None and AKUSTIK_MODEL_YOLU.exists():
        import joblib
        _rf = joblib.load(AKUSTIK_MODEL_YOLU)
    return _rf


def ozellik_cikar(y, sr):
    """MFCC ortalama + standart sapma (40 sayı). train_akustik.py ile AYNI olmalı."""
    import librosa
    import numpy as np
    m = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=20)
    return np.concatenate([m.mean(axis=1), m.std(axis=1)])


def ses_seviyesi_db(y):
    """En yüksek 0,5 sn'lik pencerenin RMS değeri (dBFS)."""
    import numpy as np
    pencere = 8000
    if len(y) == 0:
        return -120.0
    rmsler = [float(np.sqrt(np.mean(y[i:i + pencere] ** 2))) for i in range(0, max(len(y) - pencere, 1), pencere // 2)]
    rms = max(rmsler + [float(np.sqrt(np.mean(y ** 2)))])
    return 20.0 * float(np.log10(rms + 1e-9))


def ai_analiz(yol: str) -> dict:
    sonuc = {
        "transcription": "", "acoustic_prediction": 0, "text_prediction": 0,
        "is_emergency": False, "ses_seviyesi_db": None, "akustik_yontem": None,
        "tehlike_olasiligi_metin": 0.0, "ai_hata": [],
    }
    if not AI_ACIK:
        sonuc["ai_hata"].append("AI kapalı (SIDORA_AI=0)")
        return sonuc

    # 1) Akustik
    y = sr = None
    try:
        y, sr = ses_yukle(yol), 16000
        db = ses_seviyesi_db(y)
        sonuc["ses_seviyesi_db"] = round(db, 1)
        rf = _rf_al()
        if rf is not None:
            sonuc["acoustic_prediction"] = int(rf.predict(ozellik_cikar(y, sr).reshape(1, -1))[0])
            sonuc["akustik_yontem"] = "random_forest"
        else:
            sonuc["acoustic_prediction"] = int(db >= SES_ESIK_DB)
            sonuc["akustik_yontem"] = f"ses_seviyesi_kurali(esik={SES_ESIK_DB} dB)"
    except Exception as e:  # noqa
        sonuc["ai_hata"].append(f"Akustik analiz: {e}")

    # 2) Whisper (Türkçe)
    metin = None
    try:
        r = _whisper_al().transcribe(yol, language="tr")
        metin = r["text"].strip()
        sonuc["transcription"] = metin
    except Exception as e:  # noqa
        sonuc["ai_hata"].append(f"Whisper: {e}")

    # 3) Metin bağlamı
    if metin is not None:
        sinif, p = metin_model.tahmin(metin)
        sonuc["text_prediction"] = sinif
        sonuc["tehlike_olasiligi_metin"] = round(p, 3)

    # 4) Karar: tehlikeli sözcük => alarm; yüksek ses + HİÇ söz yok (çığlık) => alarm;
    #    yüksek ses + normal söz (maç, konser) => alarm DEĞİL (bağlam yanlış alarmı azaltır).
    yuksek = sonuc["acoustic_prediction"] == 1
    if metin is None:  # Whisper yok: sadece akustik
        sonuc["is_emergency"] = yuksek
    else:
        sonuc["is_emergency"] = bool(sonuc["text_prediction"] == 1 or (yuksek and metin == ""))
    return sonuc


# ------------------------------------------------------------------ uç noktalar
@app.get("/health")
def health_check():
    return {"status": "ok", "servis": "Sidora Sunucusu", "surum": 4, "ai_acik": AI_ACIK}


@app.post("/upload")
async def upload_audio(file: UploadFile = File(...)):
    content = await file.read(MAX_BOYUT + 1)
    if len(content) > MAX_BOYUT:
        raise HTTPException(413, "Dosya çok büyük (en fazla 25 MB).")
    if not content:
        raise HTTPException(400, "Boş dosya.")

    dosya_hash = hashlib.sha256(content).hexdigest()
    uzanti = os.path.splitext(os.path.basename(file.filename or ""))[1].lower()
    if uzanti not in IZINLI_UZANTILAR:
        uzanti = ".m4a"

    UPLOAD_KLASORU.mkdir(parents=True, exist_ok=True)
    hedef = UPLOAD_KLASORU / (dosya_hash + uzanti)
    if not hedef.exists():
        hedef.write_bytes(content)

    zaman = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _zincir_kilidi:
        conn = _baglan()
        try:
            conn.execute("BEGIN IMMEDIATE")
            son = conn.execute("SELECT zincir_hash FROM kanitlar ORDER BY id DESC LIMIT 1").fetchone()
            onceki = son[0] if son else GENESIS
            zincir = hashlib.sha256(f"{onceki}{dosya_hash}".encode("utf-8")).hexdigest()
            cur = conn.execute(
                "INSERT INTO kanitlar (dosya_adi, sha256_hash, onceki_hash, zincir_hash, yukleme_tarihi)"
                " VALUES (?, ?, ?, ?, ?)",
                (file.filename, dosya_hash, onceki, zincir, zaman),
            )
            conn.execute("COMMIT")
            kayit_id = cur.lastrowid
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # Kanıt kaydı tamam. AI analizi ayrı thread'de; hata olsa bile kayıt bozulmaz.
    try:
        analiz = await run_in_threadpool(ai_analiz, str(hedef))
    except Exception as e:  # noqa
        analiz = {"transcription": "", "acoustic_prediction": 0, "text_prediction": 0,
                  "is_emergency": False, "ai_hata": [f"Beklenmeyen: {e}"]}

    # Sensör füzyonu (kural tabanlı): son FUZYON_PENCERE_SN içinde 'dusme' olayı VE yüksek ses => acil.
    try:
        analiz["sensor_dusme"] = _yakin_sensor_var("dusme")
        analiz["fuzyon_acil"] = bool(analiz.get("is_emergency")) or (
            analiz["sensor_dusme"] and analiz.get("acoustic_prediction") == 1)
        if analiz["fuzyon_acil"] and not analiz.get("is_emergency"):
            analiz["is_emergency"] = True
            analiz["fuzyon_nedeni"] = "düşme sensörü + yüksek ses"
    except Exception as e:  # noqa
        analiz.setdefault("ai_hata", []).append(f"Füzyon: {e}")

    try:
        conn = _baglan()
        conn.execute("INSERT OR REPLACE INTO analizler (kanit_id, sonuc_json, tarih) VALUES (?, ?, ?)",
                     (kayit_id, json.dumps(analiz, ensure_ascii=False), zaman))
        conn.close()
    except Exception as e:  # noqa  (analiz kaydı başarısız olsa da kanıt zaten mühürlü)
        analiz.setdefault("ai_hata", []).append(f"Analiz kaydedilemedi: {e}")

    return {
        "status": "success",
        "id": kayit_id,
        "dosya_adi": file.filename,
        "dosya_hash": dosya_hash,
        "zincir_hash": zincir,
        "tarih": zaman,
        "saat_dilimi": "UTC",
        "ai_analiz": analiz,
    }


FUZYON_PENCERE_SN = int(os.environ.get("SIDORA_FUZYON_SN", "60"))


def _yakin_sensor_var(tip: str) -> bool:
    conn = _baglan()
    try:
        r = conn.execute(
            "SELECT 1 FROM sensor_olaylari WHERE tip=? AND "
            "strftime('%s','now') - strftime('%s', tarih) <= ? LIMIT 1",
            (tip, FUZYON_PENCERE_SN),
        ).fetchone()
    finally:
        conn.close()
    return r is not None


class SensorOlayi(BaseModel):
    cihaz: str = "kolye-1"
    tip: str                      # "dusme" | "nabiz" | "ivme" | ...
    deger: float | None = None    # örn. ivme büyüklüğü (g) ya da nabız (atım/dk)
    ham: dict | None = None


@app.post("/sensor")
def sensor_olayi(o: SensorOlayi):
    """Kolyeden (ya da simülatörden) gelen sensör olayı. Hash zincirine GİRMEZ; füzyon için kullanılır."""
    zaman = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn = _baglan()
    try:
        cur = conn.execute(
            "INSERT INTO sensor_olaylari (cihaz, tip, deger, ham_json, tarih) VALUES (?,?,?,?,?)",
            (o.cihaz[:40], o.tip[:40], o.deger, json.dumps(o.ham, ensure_ascii=False) if o.ham else None, zaman),
        )
        yeni = cur.lastrowid
    finally:
        conn.close()
    return {"status": "success", "id": yeni, "tarih": zaman}


@app.get("/sensor")
def sensor_listele(limit: int = 50):
    conn = _baglan()
    rows = conn.execute(
        "SELECT id, cihaz, tip, deger, tarih FROM sensor_olaylari ORDER BY id DESC LIMIT ?",
        (max(1, min(limit, 500)),),
    ).fetchall()
    conn.close()
    return {"olaylar": [{"id": r[0], "cihaz": r[1], "tip": r[2], "deger": r[3], "tarih": r[4]} for r in rows]}


@app.get("/events")
def get_events():
    conn = _baglan()
    rows = conn.execute(
        "SELECT k.id, k.dosya_adi, k.sha256_hash, k.zincir_hash, k.yukleme_tarihi, a.sonuc_json "
        "FROM kanitlar k LEFT JOIN analizler a ON a.kanit_id = k.id ORDER BY k.id DESC"
    ).fetchall()
    conn.close()
    olaylar = [
        {"id": r[0], "dosya_adi": r[1], "sha256": r[2], "zincir_hash": r[3], "tarih": r[4],
         "analiz": json.loads(r[5]) if r[5] else None}
        for r in rows
    ]
    return {"toplam_olay": len(olaylar), "olaylar": olaylar}


@app.get("/verify")
def verify_chain():
    """Zincir + dosya varlığı + dosya içeriği. İlk sorun eski alanlarda, tümü bozulan_idler'de."""
    conn = _baglan()
    rows = conn.execute(
        "SELECT id, sha256_hash, onceki_hash, zincir_hash FROM kanitlar ORDER BY id ASC"
    ).fetchall()
    conn.close()

    onceki = GENESIS
    bozuklar = {}
    zincir_koptu = False
    for id_, dosya_hash, kayitli_onceki, kayitli_zincir in rows:
        beklenen = hashlib.sha256(f"{onceki}{dosya_hash}".encode("utf-8")).hexdigest()
        if kayitli_onceki != onceki or kayitli_zincir != beklenen:
            bozuklar.setdefault(id_, "zincir")
            zincir_koptu = True
        dosyalar = glob.glob(str(UPLOAD_KLASORU / (dosya_hash + ".*")))
        if not dosyalar:
            bozuklar.setdefault(id_, "dosya yok")
        else:
            with open(dosyalar[0], "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != dosya_hash:
                    bozuklar.setdefault(id_, "dosya değişmiş")
        onceki = kayitli_zincir

    if not bozuklar:
        return {"gecerli": True, "toplam": len(rows), "bozulan_idler": []}
    ilk = min(bozuklar)
    return {
        "gecerli": False, "toplam": len(rows), "bozulan_id": ilk, "neden": bozuklar[ilk],
        "bozulan_idler": sorted(bozuklar), "nedenler": {str(k): v for k, v in bozuklar.items()},
        "zincir_koptu": zincir_koptu,
    }


# ------------------------------------------------------------------ Sidora Rehber (RAG)
class SoruIstegi(BaseModel):
    soru: str


_rag = None
_rag_hata = None


def _rag_al():
    global _rag, _rag_hata
    if _rag is None and _rag_hata is None:
        try:
            from rag_engine import rag_system
            _rag = rag_system
        except Exception as e:  # noqa
            _rag_hata = str(e)
    if _rag is None:
        raise HTTPException(503, f"Rehber şu an kullanılamıyor: {_rag_hata}")
    return _rag


@app.post("/ask")
def ask_rag(istek: SoruIstegi):
    return _rag_al().soru_cevapla(istek.soru)
