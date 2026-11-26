"""pytest -q  (backend klasöründe). Sunumda 'otomatik test' kanıtı."""
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["SIDORA_DATA"] = tempfile.mkdtemp()
os.environ["SIDORA_AI"] = "0"  # testlerde ağır modeller kapalı

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

c = TestClient(main.app)


def yukle(icerik: bytes, ad="a.m4a"):
    return c.post("/upload", files={"file": (ad, icerik, "audio/mp4")})


def test_zincir_ve_dogrulama():
    for i in range(3):
        assert yukle(f"ses-{i}".encode()).status_code == 200
    v = c.get("/verify").json()
    assert v["gecerli"] is True and v["toplam"] == 3


def test_dosya_tahrifati_yakalanir():
    r = yukle(b"tahrif-edilecek", "x.m4a").json()
    dosya = next(Path(main.UPLOAD_KLASORU).glob(r["dosya_hash"] + ".*"))
    dosya.write_bytes(b"degistirildi")
    v = c.get("/verify").json()
    assert v["gecerli"] is False and r["id"] in v["bozulan_idler"]
    assert v["nedenler"][str(r["id"])] == "dosya değişmiş"
    dosya.write_bytes(b"tahrif-edilecek")  # geri al
    assert c.get("/verify").json()["gecerli"] is True


def test_veritabani_tahrifati_yakalanir():
    import sqlite3
    r = yukle(b"db-tahrif").json()
    conn = sqlite3.connect(main.DB_YOLU)
    conn.execute("UPDATE kanitlar SET sha256_hash='00' WHERE id=?", (r["id"],))
    conn.commit(); conn.close()
    v = c.get("/verify").json()
    assert v["gecerli"] is False and v["bozulan_id"] is not None


def test_eszamanli_yukleme_zinciri_bozmaz():
    import sqlite3
    conn = sqlite3.connect(main.DB_YOLU)
    conn.execute("DELETE FROM kanitlar"); conn.commit(); conn.close()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda i: yukle(f"es-{i}".encode()), range(20)))
    v = c.get("/verify").json()
    assert v["gecerli"] is True and v["toplam"] == 20


def test_bos_ve_buyuk_dosya():
    assert yukle(b"").status_code == 400


def test_rag():
    j = c.post("/ask", json={"soru": "Tedbir kararına kaç gün içinde itiraz edilir?"}).json()
    assert "iki hafta" in j["cevap"] and j["kaynaklar"]
    assert c.post("/ask", json={"soru": "Firari mahkumun adresi?"}).json()["guvenli"] is False
    assert c.post("/ask", json={"soru": "Beni öldürecek, yardım edin"}).json()["acil"] is True


def test_ai_alanlari_ve_hata_gorunur():
    j = yukle(b"ai-testi").json()
    assert "ai_analiz" in j and j["ai_analiz"]["ai_hata"]  # AI kapalıyken nedeni cevapta yazar
    assert j["ai_analiz"]["is_emergency"] is False


def test_karar_mantigi_ve_ses_seviyesi(monkeypatch, tmp_path):
    import numpy as np, soundfile as sf
    # sessiz ve yüksek sinyal -> dB sırası doğru olmalı
    sessiz = (np.random.randn(16000) * 0.01).astype("float32")
    yuksek = (np.random.randn(16000) * 0.5).astype("float32")
    assert main.ses_seviyesi_db(yuksek) > main.ses_seviyesi_db(sessiz) + 20

    monkeypatch.setattr(main, "AI_ACIK", True)
    yol = tmp_path / "t.wav"
    sf.write(str(yol), yuksek, 16000)

    class Sahte:
        def __init__(self, t): self.t = t
        def transcribe(self, *a, **k): return {"text": self.t}

    # yüksek ses + normal söz (maç) -> alarm YOK
    monkeypatch.setattr(main, "_whisper_al", lambda: Sahte("maçta gol attık hepimiz bağırdık"))
    assert main.ai_analiz(str(yol))["is_emergency"] is False
    # yüksek ses + tehlikeli söz -> alarm
    monkeypatch.setattr(main, "_whisper_al", lambda: Sahte("yardım edin bırak beni"))
    assert main.ai_analiz(str(yol))["is_emergency"] is True
    # yüksek ses + hiç söz (çığlık) -> alarm
    monkeypatch.setattr(main, "_whisper_al", lambda: Sahte(""))
    assert main.ai_analiz(str(yol))["is_emergency"] is True
    # sessiz + normal söz -> alarm yok
    sf.write(str(yol), sessiz, 16000)
    monkeypatch.setattr(main, "_whisper_al", lambda: Sahte("bugün hava güzel"))
    assert main.ai_analiz(str(yol))["is_emergency"] is False


def test_m4a_okuma(tmp_path):
    import shutil, subprocess
    import numpy as np, soundfile as sf
    main._ffmpeg_ayarla()
    if not shutil.which("ffmpeg"):
        import pytest; pytest.skip("ffmpeg yok")
    wav = tmp_path / "a.wav"; m4a = tmp_path / "a.m4a"
    sf.write(str(wav), (np.random.randn(16000) * 0.3).astype("float32"), 16000)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), str(m4a)], check=True)
    y = main.ses_yukle(str(m4a))
    assert len(y) > 8000 and main.ses_seviyesi_db(y) > -30


def test_analiz_kaydedilir_ve_events_te_gorunur():
    r = yukle(b"analiz-kaydi-testi").json()
    olay = next(o for o in c.get("/events").json()["olaylar"] if o["id"] == r["id"])
    assert olay["analiz"] is not None and "is_emergency" in olay["analiz"]
    assert c.get("/verify").json()["gecerli"] is True   # analiz tablosu zinciri etkilemez


def test_sensor_olayi_ve_fuzyon(monkeypatch):
    # düşme olayı yokken: sessiz ses => fuzyon_acil False
    monkeypatch.setattr(main, "ai_analiz", lambda yol: {
        "transcription": "", "acoustic_prediction": 1, "text_prediction": 0,
        "is_emergency": False, "ai_hata": []})
    main_oncesi = yukle(b"fuzyon-0").json()["ai_analiz"]
    assert main_oncesi["sensor_dusme"] is False and main_oncesi["fuzyon_acil"] is False
    r = c.post("/sensor", json={"tip": "dusme", "deger": 2.7})
    assert r.status_code == 200
    sonra = yukle(b"fuzyon-1").json()["ai_analiz"]
    assert sonra["sensor_dusme"] is True and sonra["is_emergency"] is True
    assert c.get("/sensor").json()["olaylar"][0]["tip"] == "dusme"
