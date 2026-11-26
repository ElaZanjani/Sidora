"""Sanal kolye: donanım gelmeden önce sunucu hattını bilgisayardan test eder.
Gerçek kolye de AYNI uç noktaları kullanacak: POST /sensor (olay) ve POST /upload (ses).

Kullanım (sunucu açıkken):
  python kolye_simulator.py ses  kayit.wav            -> sesi kolye gibi yükler
  python kolye_simulator.py dusme                      -> düşme olayı gönderir (ivme 2.7 g)
  python kolye_simulator.py nabiz 128                  -> nabız olayı gönderir
  python kolye_simulator.py senaryo kayit.wav          -> düşme + 3 sn sonra ses (füzyon testi)
Sunucu adresi: SIDORA_URL ortam değişkeni (varsayılan http://127.0.0.1:8000)
"""
import json
import os
import sys
import time

import httpx

URL = os.environ.get("SIDORA_URL", "http://127.0.0.1:8000").rstrip("/")


def sensor(tip, deger=None, ham=None):
    r = httpx.post(f"{URL}/sensor", json={"cihaz": "kolye-sim", "tip": tip, "deger": deger, "ham": ham}, timeout=10)
    r.raise_for_status()
    print("sensör:", tip, deger, "->", r.json())


def ses(yol):
    with open(yol, "rb") as f:
        r = httpx.post(f"{URL}/upload", files={"file": (os.path.basename(yol), f, "audio/wav")}, timeout=120)
    r.raise_for_status()
    j = r.json()
    a = j.get("ai_analiz", {})
    print(f"yüklendi #{j['id']}  hash={j['dosya_hash'][:16]}...")
    print("  metin      :", repr(a.get("transcription")))
    print("  acil       :", a.get("is_emergency"), "| fuzyon:", a.get("fuzyon_acil"), "| düşme sensörü:", a.get("sensor_dusme"))
    print("  akustik    :", a.get("akustik_yontem"), "| ses dB:", a.get("ses_seviyesi_db"))
    if a.get("ai_hata"):
        print("  AI HATA    :", a["ai_hata"])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    komut = sys.argv[1]
    if komut == "ses" and len(sys.argv) > 2:
        ses(sys.argv[2])
    elif komut == "dusme":
        sensor("dusme", 2.7, {"ax": 0.4, "ay": 0.1, "az": 2.6})
    elif komut == "nabiz":
        sensor("nabiz", float(sys.argv[2]) if len(sys.argv) > 2 else 120.0)
    elif komut == "senaryo" and len(sys.argv) > 2:
        sensor("dusme", 2.7)
        time.sleep(3)
        ses(sys.argv[2])
    else:
        sys.exit(__doc__)
